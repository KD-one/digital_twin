from __future__ import unicode_literals

import json
import threading

from loguru import logger
import os
import time
from datetime import datetime, timedelta
from math import floor
from xml.dom.minidom import parse
import numpy as np
import pandas as pd
import requests

from lib.Config.config import LOW_FREQ, MACHINE_CONFIG, get_conf_file
from lib.Interface.mysqlConnector import (select_from_single_machine,
                                          select_single_machine_with_raw)
from lib.Interface.redis_api import publish_message, subscribe_channel
from lib.Interface.redisConnector import RedisConnector
from lib.utils import date_format, reduce_program_name, get_tag_value

from lib.Interface.opcConnector import get_tool_compensation_to_opc

# 找到软件系统根目录
# ROOT_FOLDER = "IMS" # 根文件夹
# DEPAND_FOLDER = "99_Layer_Depend" # 依赖文件夹
# path_abso = pathlib.Path().absolute() # 当前文件绝对路径
# path_part = path_abso.parts # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0:path_part.index(ROOT_FOLDER)+1]) # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPAND_FOLDER) # 找到配置文件绝对路径
# sys.path.append(str(path_depend))
# APIS_CONFIG = os.path.join(str(path_depend), "API_config.xml")


# path = os.path.abspath(os.path.dirname(__file__))
# FILE = os.path.join(path, "backend.xlsx")

OLD_DATA = ""
TOOL = {}
# H6000_WORKPIECE_FINISHED_COUNT = 0
# H8000_WORKPIECE_FINISHED_COUNT = 0
# NHM6300_WORKPIECE_FINISHED_COUNT = 0
MACHINE_NAME = ""

# 采集程序部署在哪里, 就写哪台机床
COLLECT_DATA_PLACE = 801103

tool_mapping_file = pd.read_csv('conf/tool_mapping_config.csv')
h6000_mapping = dict(tool_mapping_file[['tool_h6000', 'name_h6000']].values)
h6300_mapping = dict(tool_mapping_file[['tool_h6300', 'name_h6300']].values)
h8000_mapping = dict(tool_mapping_file[['tool_h8000', 'name_h8000']].values)
m1_mapping = dict(tool_mapping_file[['tool_m1', 'name_m1']].values)
m2_mapping = dict(tool_mapping_file[['tool_m2', 'name_m2']].values)
m3_mapping = dict(tool_mapping_file[['tool_m3', 'name_m3']].values)
m4_mapping = dict(tool_mapping_file[['tool_m4', 'name_m4']].values)
m5_mapping = dict(tool_mapping_file[['tool_m5', 'name_m5']].values)
# 建立 机床id 与 机床的刀具号刀具名映射 之间的关系
MACHINE_MAPPING = {801022: h6000_mapping, 801014: h6300_mapping, 801020: h8000_mapping, 801103: m1_mapping,
                   801102: m2_mapping, 801101: m3_mapping, 801105: m4_mapping, 801104: m5_mapping}

# FILE = get_conf_file("backend.xlsx")
machines_config = get_conf_file(MACHINE_CONFIG)
domTree = parse(machines_config)
rootNode = domTree.documentElement
machine = rootNode.getElementsByTagName("Machine")

MACHINE_ID_LIST = []
for i in machine:
    m_id = i.getElementsByTagName("id")[0].childNodes[0].data
    MACHINE_ID_LIST.append(m_id)
# MACHINE_ID_LIST数组为 排除一期三台机床的剩余机床id
MACHINE_ID_LIST.remove("801022")
MACHINE_ID_LIST.remove("801014")
MACHINE_ID_LIST.remove("801020")

status_mapping = pd.read_csv(os.path.join('conf', 'mock_machine_status_mapping.csv'))
MACHINE_STATUS = status_mapping.iloc[0].to_dict()
MACHINE_STATUS_INV = {v: k for k, v in MACHINE_STATUS.items()}

df_workpiece = pd.read_csv(os.path.join('conf', 'mock_workpiece.csv'))
# 构建 workpiece 字典
workpiece = {
    str(workpiece_id): {"product": product, "product_id": product_id, "finished_number": finished_number,
                        "product_remain": product_remain}
    for workpiece_id, product, product_id, finished_number, product_remain in zip(
        df_workpiece["id"], df_workpiece["product"], df_workpiece["product_id"], df_workpiece["finished_number"],
        df_workpiece["product_remain"]
    )
}

df_workpiece_forward_backward = pd.read_csv(os.path.join('conf', 'workpiece_forward_backward.csv'))
WORKPIECE_FORWARD_BACKWARD = dict(df_workpiece_forward_backward[['program_name', 'forward_backward']].values)
for program_name, forward_backward in WORKPIECE_FORWARD_BACKWARD.items():
    WORKPIECE_FORWARD_BACKWARD[reduce_program_name(program_name)] = forward_backward

df_machineId_tableName = pd.read_csv(os.path.join('conf', 'machineId_tableName_mapping.csv'))
MACHINE_ID_TABLE_NAME = dict(df_machineId_tableName[['machine_id', 'table_name']].values)


def __check_time_interval(time_interval: str) -> bool:
    """验证时间格式"""

    if time_interval == "day-4hour" or time_interval == "week-1day" or time_interval == "month-5day" or time_interval == "season-30d":
        return True
    else:
        return False


def __merge_finish_number_and_planned_number_from_mes(res):
    if len(res) <= 1:
        return res[0]['SHULIANG']
    else:
        job_projects = {}
        finish_number = 0
        planned_number = 0
        for item in res:
            # 如果字典中存在此key则更新此key的value,不存在此key则直接添加
            job_projects[item['JOB_PROJECT']] = item['SHULIANG']
        # 将字典中所有值的分子分母分别累加，合并成一个带分子分母的字符串
        for value in job_projects.values():
            finish_number += int(value.split("/")[0])
            planned_number += int(value.split("/")[1])
        return str(finish_number) + "/" + str(planned_number)


def _get_finish_and_planned_number_from_mes(time_interval: str):
    """
    通过mes接口获取数据
    """
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    machine_name_list = __get_machine_name_list()
    product_finish_number = 0
    product_planned_finish_number = 0
    url = "http://192.168.25.140:8081/mes-web/zcplanmanagerController/zyfhGxrw11.do"

    for m_name in machine_name_list:
        # 跳过一期三台机床
        if m_name == "NHM6300" or m_name == "H6000" or m_name == "H8000":
            continue
        if m_name == "NHM6300":
            # 查询字符串参数
            params = {
                "manuCode": "HM6300-L",
                "startDate": start_time.strftime("%Y-%m-%d"),
                "endDate": end_time.strftime("%Y-%m-%d")
            }
        else:
            params = {
                "manuCode": m_name,
                "startDate": start_time.strftime("%Y-%m-%d"),
                "endDate": end_time.strftime("%Y-%m-%d")
            }

        # 发送POST请求，注意这里没有请求体数据，如果有请用data或json参数添加
        response = requests.get(url, params=params)

        # 检查响应状态码
        if response.status_code == 200:
            res = response.json()
            if not res:
                print(f"{m_name}在{params['startDate']} ~ {params['endDate']}时间段内没有生产记录")
                continue
            # tmp = res[0]['SHULIANG']
            tmp = __merge_finish_number_and_planned_number_from_mes(res)
            print(f"{m_name}在{params['startDate']} ~ {params['endDate']}时间段内的生产记录是：", tmp)
            # 累加所有机床的完成数与计划完成数
            product_finish_number += int(tmp.split("/")[0])
            product_planned_finish_number += int(tmp.split("/")[1])
            # print("product_finish_number: ", product_finish_number)
            # print("product_planned_finish_number: ", product_planned_finish_number)
        else:
            print(f"mes接口请求失败，状态码：{response.status_code}")
            logger.error(f"mes接口请求失败，状态码：{response.status_code}")
            return

    return product_finish_number, product_planned_finish_number


def __get_machine_num() -> int:
    """获取机床数量"""

    # MACHINES_CONFIG = os.path.join(str(path_depend), MACHINE_CONFIG)
    # machines_config = get_conf_file(MACHINE_CONFIG)
    # domTree = parse(machines_config)
    # rootNode = domTree.documentElement
    # machine = rootNode.getElementsByTagName("Machine")
    machine_num = len(machine)

    return machine_num


def __get_machine_id_list() -> list:
    """读取所有机床的id"""

    # MACHINES_CONFIG = os.path.join(str(path_depend), MACHINE_CONFIG)
    # machines_config = get_conf_file(MACHINE_CONFIG)
    # domTree = parse(machines_config)
    # rootNode = domTree.documentElement
    # machine = rootNode.getElementsByTagName("Machine")
    # machine_num = len(machine)

    machine_id_list = []
    for i in machine:
        machine_id = i.getElementsByTagName("id")[0].childNodes[0].data
        machine_id_list.append(machine_id)

    return machine_id_list


def __get_machine_name_list() -> list:
    """读取所有机床的名称"""

    # MACHINES_CONFIG = os.path.join(str(path_depend), MACHINE_CONFIG)
    # machine_num = len(machine)

    machine_name_list = []
    for i in machine:
        static = i.getElementsByTagName("Static")[0]
        machine_name = static.getElementsByTagName("machine_name")[0].childNodes[0].data
        machine_name_list.append(machine_name)

    return machine_name_list


def __gen_datetime_interval(time_interval: str):
    """计算时间区间"""

    end_time = datetime.now()

    start_time: datetime

    if time_interval == "day-4hour":
        start_time = end_time - timedelta(days=1)
    elif time_interval == "week-1day":
        start_time = end_time - timedelta(days=7)
    elif time_interval == "month-5day":
        start_time = end_time - timedelta(days=30)
    # elif time_interval == "season-30d":
    else:
        start_time = end_time - timedelta(days=90)

    start_timestamp = time.mktime(start_time.timetuple())
    start_time = datetime.fromtimestamp(floor(start_timestamp / 3600) * 3600)

    return (start_time, end_time)


def __get_workday_time(time_interval: str):
    """
    根据 time_interval 返回排除周末的时间区间。
    - 基准日：逻辑上的“昨天”（若自然昨天是周末，则取上一个周五）
    - 所有时间段仅包含周一至周五
    - "day":   最近 1 个工作日
    - "week":  最近 5 个工作日
    - "month": 最近 22 个工作日（标准月均工作日）
    """

    def is_weekend(dt: datetime) -> bool:
        """判断是否为周末（Monday=0 ... Sunday=6）"""
        return dt.weekday() >= 5  # Saturday=5, Sunday=6

    def get_last_workday_on_or_before(dt: datetime) -> datetime:
        """获取 dt 当天或之前最近的一个工作日（日期部分，时间归零）"""
        d = dt.replace(hour=0, minute=0, second=0, microsecond=0)
        while is_weekend(d):
            d -= timedelta(days=1)
        return d

    def get_nth_workday_before(base: datetime, n: int) -> datetime:
        """
        从 base 工作日开始，往前数第 n 个工作日（包含 base 本身为第1天）
        返回该工作日的日期（时间归零）
        """
        if n <= 0:
            raise ValueError("n must be positive")
        current = base
        count = 1
        while count < n:
            current -= timedelta(days=1)
            if not is_weekend(current):
                count += 1
        return current

    # === Step 1: 确定逻辑“基准日”（即业务意义上的“昨天”）===
    now = datetime.now()
    natural_yesterday = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    base_workday = get_last_workday_on_or_before(natural_yesterday)

    # === Step 2: 确定 end_time（基准日 23:59:59.999999）===
    end_time = base_workday.replace(hour=23, minute=59, second=59, microsecond=999999)

    # === Step 3: 根据 interval 确定 start_time（对应工作日的 8:00）===
    if time_interval == "day-4hour":
        # 最近1个工作日
        start_date = base_workday
    elif time_interval == "week-1day":
        # 最近5个工作日 → 起始日是 base_workday 往前数第5个工作日
        start_date = get_nth_workday_before(base_workday, 5)
    elif time_interval == "month-5day":
        # 最近22个工作日（标准月工作日）
        start_date = get_nth_workday_before(base_workday, 22)
    else:
        # 默认：最近一季度 ≈ 66 个工作日
        start_date = get_nth_workday_before(base_workday, 66)

    start_time = start_date.replace(hour=8, minute=0, second=0, microsecond=0)

    return (start_time, end_time)


def __get_workday_intervals(start_time: datetime, end_time: datetime):
    """
    给定一个时间范围 [start_time, end_time]，
    返回其中所有工作日（周一至周五）的完整天时间段列表。
    每个时间段为 (day_08:00, day_23:59:59.999999)
    """

    def is_weekday(dt: datetime) -> bool:
        return dt.weekday() < 5  # Monday=0 ... Friday=4

    intervals = []

    # 从 start_time 的日期开始，逐天遍历到 end_time 的日期
    current_date = start_time.date()
    end_date = end_time.date()

    while current_date <= end_date:
        current_dt = datetime.combine(current_date, datetime.min.time())

        if is_weekday(current_dt):
            # 构造当天的 08:00 到 23:59:59.999999
            day_start = current_dt.replace(hour=8, minute=0, second=0, microsecond=0)
            day_end = current_dt.replace(hour=23, minute=59, second=59, microsecond=999999)

            # 如果整体区间与这一天有交集，才加入
            if day_end >= start_time and day_start <= end_time:
                # 裁剪到原始区间的边界
                actual_start = max(day_start, start_time)
                actual_end = min(day_end, end_time)
                intervals.append((actual_start, actual_end))

        current_date += timedelta(days=1)

    return intervals


def __get_workday_intervals_sql(intervals):
    """
    将时间段列表转换为 SQL WHERE 条件。
    """
    conditions = []
    for s, e in intervals:
        conditions.append(f"(time BETWEEN '{s}' AND '{e}')")

    sql_where = " OR ".join(conditions)
    return sql_where


def __select_log_from_machine(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    """查询每台机床的日志"""

    # 优化获取日志逻辑，排除周六日逻辑只计算工作日，并且工作日也只计算早8到晚12（安庆厂里的两班制工作时间，三班制是早8到早8没有休息）
    # rows = select_from_single_machine(
    #     machine_index=machine_id,
    #     table_name="log",
    #     column_name=["id"],
    #     where=f"time>='{start_time}' and time<='{end_time}'",
    # )
    # print("rows: ", rows)

    intervals = __get_workday_intervals(start_time, end_time)

    sql_where = __get_workday_intervals_sql(intervals)

    rows = select_from_single_machine(
        machine_index=machine_id,
        table_name="log",
        column_name=["id", "time", "status"],
        where=sql_where,
    )

    columns = ["id", "timestamp", "status"]

    log_data = pd.DataFrame(rows, columns=columns)
    # print(log_data)

    # # 获取第一条数据
    # # 处理数据为空的情况
    # if not rows:
    #     # 符合时间要求的数据为空自动生成两行start_time,end_time
    #     log_data = pd.DataFrame(np.empty((2, 3)), columns=["id", "timestamp", "status"])
    #
    #     # new_row = pd.Series([str(0), start_time.strftime("%Y-%m-%d %H:%M:%S"), MACHINE_STATUS["breakdown"]])
    #
    #     # log_data.iloc[0, :] = [
    #     #     str(0),
    #     #     start_time.strftime("%Y-%m-%d %H:%M:%S"),
    #     #     MACHINE_STATUS["breakdown"],
    #     # ]
    #     # log_data.iloc[1, :] = [
    #     #     str(1),
    #     #     end_time.strftime("%Y-%m-%d %H:%M:%S"),
    #     #     MACHINE_STATUS["breakdown"],
    #     # ]
    #
    #     log_data = pd.DataFrame(
    #         data=[
    #             [str(0), date_format(start_time), MACHINE_STATUS["breakdown"]],
    #             [str(1), date_format(end_time), MACHINE_STATUS["breakdown"]],
    #         ],
    #         columns=columns,
    #     )
    #
    # else:
    #     first_row_id = rows[0][0]
    #     if isinstance(first_row_id, (int, str, float)):
    #         first_row_id = int(first_row_id)
    #         if first_row_id != 1:
    #             # 符合时间要求的数据不为空, 且第一行不是数据库的第一行,
    #             # 则向前多取一行, 时间改为start_time, 最后一行改为 NOT_CONNECT,
    #             # 再插入时间为end_time,状态为NOT_CONNECT
    #             prev_rows = select_from_single_machine(
    #                 machine_index=machine_id,
    #                 table_name="log",
    #                 column_name=["id", "time", "status"],
    #                 where=f"id>='{first_row_id - 1}' and id<='{rows[len(rows) - 1][0]}'",
    #             )
    #             # 数据库的id可能不是从1开始的
    #             if prev_rows:
    #                 log_data = pd.DataFrame(prev_rows, columns=columns)
    #                 # 修改第一行的开始时间格式
    #                 log_data.iloc[0, 1] = date_format(start_time)
    #                 # 修改最后一行的状态
    #                 log_data.iloc[-1, 2] = MACHINE_STATUS["breakdown"]
    #                 # 待插入数据, 手动生成的最后一行
    #                 # d1 = pd.DataFrame(np.empty((1, 3)), columns=columns)
    #                 # d1.loc[0, :] = [0, date_format(end_time), MACHINE_STATUS["breakdown"]]
    #                 # 6-19 修改future warning错误
    #                 d1 = pd.DataFrame([[0, date_format(end_time), MACHINE_STATUS["breakdown"]]],
    #                                   columns=columns)
    #
    #                 log_data = pd.concat([log_data, d1]).copy()
    #
    #         else:
    #             # 符合时间要求的数据不为空, 但第一行为数据库的第一行, 取出数据后在第一行位置插入一行,
    #             # 时间改为start_time, 状态为NOT_CONNECT, 最后一行改为 NOT_CONNECT,
    #             # 再插入时间为end_time,状态为NOT_CONNECT
    #             log_data = pd.DataFrame(
    #                 select_from_single_machine(
    #                     machine_index=machine_id,
    #                     table_name="log",
    #                     column_name=["id", "time", "status"],
    #                     where=f"id>='{first_row_id}' and id<='{rows[len(rows) - 1][0]}'",
    #                 ),
    #             )
    #             log_data.columns = ["id", "timestamp", "status"]
    #             # 待插入数据
    #             d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
    #             d1.loc[0, :] = [0, date_format(start_time), MACHINE_STATUS["breakdown"]]
    #             log_data = pd.concat([d1, log_data]).copy()
    #             log_data.iloc[-1, 2] = MACHINE_STATUS["breakdown"]
    #             # 待插入数据
    #             d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
    #             d1.loc[0, :] = [0, date_format(end_time), MACHINE_STATUS["breakdown"]]
    #             log_data = pd.concat([log_data, d1]).copy()

    log_data["timestamp"] = log_data["timestamp"].apply(datetime.fromisoformat)
    return log_data


def __select_status_from_machine(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    status = select_from_single_machine(
        machine_index=machine_id,
        table_name="log ORDER BY id DESC LIMIT 1",
        column_name=["status"],
    )
    if not status:
        return None
    return str(status[0])


def __select_top_log_from_machine(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    where_condition = "start_time>='%s' and start_time<='%s'" % (start_time, end_time)
    log_id = select_from_single_machine(machine_index=machine_id, table_name="program", column_name=["id"],
                                        where=where_condition)
    if not log_id:
        return None
    if log_id == []:
        # 符合要求的数据为空
        return str(0), None
    else:
        # 存在时间区间内的数据
        where_condition = "id>='%s' and id<='%s'" % (log_id[0][0], log_id[len(log_id) - 1][0])
        log_data = pd.DataFrame(select_from_single_machine(machine_index=machine_id, table_name="program",
                                                           column_name=["name", "start_time", "end_time", "run_time"],
                                                           where=where_condition))
        log_data.columns = ["program_name", "start_time", "end_time", "run_time"]
        # log_data['start_time'] = log_data['start_time'].apply(lambda x: datetime.fromisoformat(x))
        # log_data['end_time'] = log_data['end_time'].apply(lambda x: datetime.fromisoformat(x))
    return str(1), log_data


def __select_program_count_from_machine(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    """
    根据log表 排除 运行程序名 相邻且连续的记录数 后剩下的记录数作为某台机床的完成零件数
    """
    where_condition = "time>='%s' and time<='%s'" % (start_time, end_time)
    data = select_from_single_machine(machine_index=machine_id, table_name="log", column_name=["id", "name"],
                                      where=where_condition)
    df = pd.DataFrame(data, columns=["id", "name"])
    # print("log数据：", data)
    # print(f"{machine_id}机床的 df 数据：", df)
    # 检查当前行的name是否与前一行不同
    df['is_unique'] = df['name'] != df['name'].shift()

    # 计算非连续重复行的数量
    program_count = len(df[df['is_unique']])
    return program_count


def __select_pro_from_machine(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    """根据开始结束时间筛选符合条件的program表id,name列"""
    # TODO：6-17 修改判断条件（run_time是否需要大于50？）
    where_condition_3 = f"end_time IS NOT NULL AND run_time > 50 AND start_time>='{start_time}' and start_time<='{end_time}'"
    log_id = select_from_single_machine(
        machine_index=machine_id,
        table_name="program",
        column_name=["id"],
        where=where_condition_3,
    )
    if log_id is None:
        return None

    if log_id == []:
        # program_data = pd.DataFrame(np.empty((1, 2)), columns=["id", "name"])
        # program_data.iloc[0, :] = [1, "nothing"]

        program_data = pd.DataFrame([[1, "nothing"]], columns=["id", "name"])

    else:
        where_condition_4 = "id>='%s' and id<='%s'" % (
            log_id[0][0], log_id[len(log_id) - 1][0])
        program_data = pd.DataFrame(
            select_from_single_machine(machine_index=machine_id, table_name="program", column_name=["id", "name"],
                                       where=where_condition_4))
    program_data.columns = ["id", "name"]

    return program_data


def __select_tool_from_machine(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    """从tool表中查找需要的数据"""

    # 根据开始结束时间筛选符合条件的program表id,name列
    # rows = select_from_single_machine(
    #     machine_index=machine_id,
    #     table_name="tool",
    #     column_name=["id", "number"],
    #     where=f"tool_start_time>='{start_time}' and tool_start_time<='{end_time}'",
    # )

    # sql = """
    #     SELECT `tool`.`id`, IFNULL(`tm`.`tool_id`, `tool`.`tool_id`)
    #     FROM `tool`
    #     LEFT JOIN `tool_mapping` AS `tm` ON `tm`.`tool_no` = `tool`.`tool_id`
    #     WHERE `tool`.`tool_start_time` >= %(start_time)s AND `tool`.`tool_start_time` <= %(end_time)s
    #     AND `tool`.`tool_id` != 0
    # """
    sql = """
            SELECT `tool`.`id`, `tool`.`tool_id`
            FROM `tool`
            WHERE `tool`.`tool_start_time` >= %(start_time)s AND `tool`.`tool_start_time` <= %(end_time)s
            AND `tool`.`tool_id` != 0 
        """

    rows = select_single_machine_with_raw(
        machine_index=machine_id,
        raw=sql,
        params={
            "start_time": start_time,
            "end_time": end_time,
        },
    )

    if not rows:
        # 没有数据, 或者查询失败
        return pd.DataFrame([[1, "nothing"]], columns=["id", "name"])

    return pd.DataFrame(rows, columns=["id", "name"])


def __log_count_runtime(log_runtime: pd.DataFrame) -> dict:
    # 统计log中四种状态RUNNING,IDLE,PAUSING,NOT_CONNECT所占时长和百分比
    # 统计runtime
    log_runtime["runtime"] = log_runtime["timestamp"].diff()
    log_runtime["runtime_1"] = log_runtime["runtime"].shift(-1)
    log_runtime_1 = log_runtime.drop(columns="runtime")
    log_runtime_2 = log_runtime_1.dropna()
    df = log_runtime_2.groupby(["status"])["runtime_1"].sum()

    status = list(df.index)
    runtime = list(df.values)

    zero = pd.to_timedelta(0)

    if log_runtime.dropna().empty:
        res = {'IDLE': [0.0, '0.0%'],
               'PAUSING': [0.0, '0.0%'],
               'RUNNING': [0.0, '0.0%'],
               'NOT_CONNECT': [0.0, '0.0%']}
        return res
    else:
        all_time = log_runtime.iloc[-1, 1] - log_runtime.iloc[0, 1]

    if MACHINE_STATUS["running"] not in status:
        status.insert(0, MACHINE_STATUS["running"])
        runtime.insert(0, zero)

    if MACHINE_STATUS["shutdown"] not in status:
        status.insert(1, MACHINE_STATUS["shutdown"])
        runtime.insert(1, zero)

    if MACHINE_STATUS["pausing"] not in status:
        status.insert(2, MACHINE_STATUS["pausing"])
        runtime.insert(2, zero)

    # 原逻辑(未优化之前)
    # if MACHINE_STATUS["breakdown"] not in status:
    #     status.insert(3, MACHINE_STATUS["breakdown"])
    #     runtime.insert(3, all_time - runtime[0] - runtime[1] - runtime[2])
    # else:
    #     runtime[3] = all_time - runtime[0] - runtime[1] - runtime[2]

    # 优化后(将不属于运行,暂停,空闲这三种状态（定义为故障状态）的时间都算到运行状态中)
    if MACHINE_STATUS["breakdown"] not in status:
        status.insert(3, MACHINE_STATUS["breakdown"])
        runtime.insert(3, zero)
    # else:
    #     idle_index = status.index(MACHINE_STATUS["breakdown"])   # 找到故障状态的索引
    #     run_index = status.index(MACHINE_STATUS["running"])
    #     runtime[run_index] += runtime[idle_index]   # 把故障索引位置的runtime加到运行状态的runtime中，并清空故障状态的runtime
    #     runtime[idle_index] = zero

    runtime = [*map(lambda x: x / np.timedelta64(1, "h"), runtime)]
    all_time_1 = all_time / np.timedelta64(1, "h")

    # 计算百分比
    per = []
    for _, v in enumerate(runtime):
        per.append((v / all_time_1) * 100)

    d = {
        status[0]: [float("%.1f" % (runtime[0])), ("%.1f" % per[0]) + "%"],
        status[1]: [float("%.1f" % (runtime[1])), ("%.1f" % per[1]) + "%"],
        status[2]: [float("%.1f" % (runtime[2])), ("%.1f" % per[2]) + "%"],
        status[3]: [abs(float("%.1f" % (all_time_1 - runtime[0] - runtime[1] - runtime[2]))),
                    ("%.1f" % abs(100 - per[0] - per[1] - per[2])) + "%"],
    }

    return d


def __log_count_slice(log_df: pd.DataFrame, standar_range: str) -> dict:
    # 统计log切片中三种状态RUNNING,IDLE,PAUSING所占时长
    # 统计runtime
    s_range = standar_range
    log_runtime = log_df
    log_runtime["runtime"] = log_runtime["timestamp"].diff()
    log_runtime["runtime_1"] = log_runtime["runtime"].shift(-1)
    log_runtime_1 = log_runtime.drop(columns="runtime")
    log_runtime_2 = log_runtime_1.dropna()
    df = log_runtime_2.groupby(["status"])["runtime_1"].sum()
    status = list(df.index)
    runtime = list(df.values)
    all_time = log_runtime.iloc[-1, 1] - log_runtime.iloc[0, 1]
    zero = pd.to_timedelta(0)

    if MACHINE_STATUS["running"] not in status:
        status.insert(0, MACHINE_STATUS["running"])
        runtime.insert(0, zero)

    if MACHINE_STATUS["shutdown"] not in status:
        status.insert(1, MACHINE_STATUS["shutdown"])
        runtime.insert(1, zero)

    if MACHINE_STATUS["pausing"] not in status:
        status.insert(2, MACHINE_STATUS["pausing"])
        runtime.insert(2, zero)

    if MACHINE_STATUS["breakdown"] not in status:
        status.insert(3, MACHINE_STATUS["breakdown"])
        runtime.insert(3, all_time - runtime[0] - runtime[1] - runtime[2])
    else:
        runtime[3] = all_time - runtime[0] - runtime[1] - runtime[2]

    runtime = [*map(lambda x: x / np.timedelta64(1, s_range), runtime)]
    all_time_new = all_time / np.timedelta64(1, s_range)
    runtime_new = []
    runtime_new.append(int(runtime[0]))
    runtime_new.append(int(runtime[1]))
    runtime_new.append(int(runtime[2]))
    runtime_new.append(int(all_time_new - int(runtime[0]) - int(runtime[1]) - int(runtime[2])))

    # 组装
    d = {
        status[0]: runtime_new[0],
        status[1]: runtime_new[1],
        status[2]: runtime_new[2],
        status[3]: runtime_new[3],
    }
    return d


def __log_aggre_slice(log_df: pd.DataFrame, standar_range: str) -> list:
    # 统计log切片中三种状态RUNNING,IDLE,PAUSING所占时长
    # 统计runtime
    s_range = standar_range
    log_runtime = log_df
    log_runtime["runtime"] = log_runtime["timestamp"].diff()
    log_runtime["runtime_1"] = log_runtime["runtime"].shift(-1)
    log_runtime_1 = log_runtime.drop(columns="runtime")
    log_runtime_2 = log_runtime_1.dropna()
    log_runtime_3 = log_runtime_2.drop(
        index=log_runtime_2[log_runtime_2["runtime_1"] == pd.to_timedelta("0 days 00:00:00")].index)

    status = list(log_runtime_3["status"])
    runtime = list(log_runtime_3["runtime_1"])
    runtime = [*map(lambda x: x / np.timedelta64(1, s_range), runtime)]

    slice_list = []
    for i, v in enumerate(status):
        slice_list.append([v, runtime[i]])
    return slice_list


def __tool_count_all(tool_df: pd.DataFrame, machine_id: int):
    """统计tool中程序总数量和运行次数前五名的程序名"""

    # 统计程序总数量
    # 检查DataFrame的第一行是否为空
    if tool_df.iloc[0, 1] == "nothing":
        tool_number = 0
        tool_names = [""]
        run_count = [0]
    else:
        # 计算程序总数量
        tool_number = tool_df.shape[0]
        # 根据程序名统计运行次数
        df = tool_df["name"].value_counts()

        # 获取运行次数前五的程序名和对应的次数，限制结果数量不超过5个
        len_tool = min(5, len(df))
        tool_names: list[str | int] = list(df.index)[:len_tool]

        # 截取程序名后半段
        # for i in range(len(pro_names)):
        # pro_names[i] = pro_names[i].split("/_N_",-1)[-1]
        tool_names = list(map(reduce_program_name, tool_names))

        # TODO:通过tool_mapping中的刀具号和刀具名的映射关系，更新tool_names中符合条件的刀名
        tool_mapping = MACHINE_MAPPING[machine_id]
        for i, v in enumerate(tool_names):
            tool_name = 'T' + str(v)
            if tool_name in tool_mapping:
                tool_names[i] = tool_mapping[tool_name]
        # print(tool_names)
        # 将运行次数从浮点数转换为整数
        run_count = list(df.values)[:len_tool]
        for i, v in enumerate(run_count):
            run_count[i] = int(v)

    # 组装成dict，键是程序名，值是对应的运行次数
    nrs = zip(tool_names, run_count)
    # 记录了运行次数前五的程序名及其运行次数
    names_times = dict((pro_name, run_count) for pro_name, run_count in nrs)
    # 返回一个包含两个元素的元组：第一个元素是程序的总数量，第二个元素是names_times字典，记录了运行次数前五的程序名及其运行次数
    return tool_number, names_times


def __pro_count_all(pro_df: pd.DataFrame):
    """统计program中程序总数量和运行次数前五名的程序名"""

    # 统计程序总数量
    # 检查DataFrame的第一行是否为空
    if pro_df.iloc[0, 1] == "nothing":
        pro_number = 0
        pro_names = [""]
        runtime = [0]
    else:
        # 计算程序总数量
        pro_number = pro_df.shape[0]
        # 根据程序名统计运行次数
        df = pro_df["name"].value_counts()

        # 获取运行次数前五的程序名和对应的次数，限制结果数量不超过5个
        len_pro = min(5, len(df))
        pro_names: list[str | int] = list(df.index)[:len_pro]

        # 截取程序名后半段
        # for i in range(len(pro_names)):
        # pro_names[i] = pro_names[i].split("/_N_",-1)[-1]
        pro_names = list(map(reduce_program_name, pro_names))

        # 将运行次数从浮点数转换为整数
        runtime = list(df.values)[:len_pro]
        for i, v in enumerate(runtime):
            runtime[i] = int(v)

    # 组装成dict，键是程序名，值是对应的运行次数
    nrs = zip(pro_names, runtime)
    # 记录了运行次数前五的程序名及其运行次数
    names_times = dict((pro_name, run_time) for pro_name, run_time in nrs)
    # 返回一个包含两个元素的元组：第一个元素是程序的总数量，第二个元素是names_times字典，记录了运行次数前五的程序名及其运行次数
    return pro_number, names_times


def __pro_count_number(pro_df: pd.DataFrame) -> int:
    # 统计program中程序总数量作为本日产量

    pro_data = pro_df
    # 统计程序总数量
    if pro_data.iloc[0, 1] == "nothing":
        pro_number = 0
        pro_names = [""]
        runtimes = [0]
    else:
        pro_number = pro_data.shape[0]

    return pro_number


def __gen_slice(log_data: pd.DataFrame) -> tuple:
    """
    1、 1h间隔：12-20hours
    2、 4h间隔：20-72hours
    3、 12h间隔：3-6days
    4、 1d间隔：6-25days
    5、 5d间隔：26-60days
    6、 30d间隔：61-900days
    """
    # 添加空数据判断
    if log_data is None or log_data.empty:
        # 返回空的切片列表和默认值
        return ([], pd.to_timedelta("0 days 00:00:00"), "h")

    # 检查是否有足够行数进行操作
    if len(log_data) < 2:
        # 如果只有一行或没有数据，返回相应处理
        return ([], pd.to_timedelta("0 days 00:00:00"), "h")

    # 检查时间列是否存在且格式正确
    if 'timestamp' not in log_data.columns:
        raise ValueError("DataFrame must contain 'timestamp' column")

    # 检查时间列是否为datetime类型
    if not pd.api.types.is_datetime64_any_dtype(log_data['timestamp']):
        raise ValueError("'timestamp' column must be datetime type")

    # 计算log_data中时间跨度
    period = log_data.iloc[-1, 1] - log_data.iloc[0, 1]

    # 检查时间跨度是否为正数，防止数据时间倒序
    if period < pd.Timedelta(0):
        raise ValueError("Timestamps in log_data must be in ascending order")

    standard = []
    # 定义了6个不同尺度的时间间隔（1小时、4小时、12小时、1天、5天、30天）
    standard.append(pd.to_timedelta("0 days 1:00:00"))
    standard.append(pd.to_timedelta("0 days 4:00:00"))
    standard.append(pd.to_timedelta("0 days 12:00:00"))
    standard.append(pd.to_timedelta("1 days 00:00:00"))
    standard.append(pd.to_timedelta("5 days 00:00:00"))
    standard.append(pd.to_timedelta("30 days 00:00:00"))
    period_max = []
    # 定义了不同尺度的时间间隔的周期上限
    period_max.append(pd.to_timedelta("0 days 20:00:00"))
    period_max.append(pd.to_timedelta("3 days 00:00:00"))
    period_max.append(pd.to_timedelta("6 days 00:00:00"))
    period_max.append(pd.to_timedelta("25 days 00:00:00"))
    period_max.append(pd.to_timedelta("60 days 00:00:00"))
    period_max.append(pd.to_timedelta("900 days 00:00:00"))
    # 映射关系r，关联每个间隔与其对应的标签
    r = {standard[0]: "m", standard[1]: "m", standard[2]: "m", standard[3]: "h", standard[4]: "h", standard[5]: "h"}
    # interval记录了 可以覆盖log_data的时间跨度的间隔
    interval = pd.to_timedelta("30 days 00:00:00")
    # 遍历预先定义的时间间隔上限，找到第一个能覆盖整个数据时间跨度的间隔，将其作为最终的时间间隔
    for i, v in enumerate(period_max):
        if period <= v:
            interval = standard[i]
            break
    standard_range = r[interval]

    dfs = []
    # 根据确定的时间间隔，计算需要分割出多少个时间片
    num = floor(period / interval)
    for i in range(num):
        pro_time = log_data.iloc[0, 1] + interval
        for j in range(log_data.shape[0] - 1):
            if pro_time >= log_data.iloc[j, 1] and pro_time <= log_data.iloc[j + 1, 1]:
                # 待插入行索引
                row_n = j + 1
                # 待插入数据
                # d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
                # d1.iloc[0, :] = [int(data_OEE.iloc[j, 0]) + 1, pro_time, data_OEE.iloc[j, 2]]
                # d2 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
                # d2.iloc[0, :] = [int(data_OEE.iloc[j + 1, 0]) - 1, pro_time, data_OEE.iloc[j, 2]]
                # 6-19 修改future warning错误
                d1 = pd.DataFrame([[int(log_data.iloc[j, 0]) + 1, pro_time, log_data.iloc[j, 2]]],
                                  columns=["id", "timestamp", "status"])

                d2 = pd.DataFrame([[int(log_data.iloc[j + 1, 0]) - 1, pro_time, log_data.iloc[j, 2]]],
                                  columns=["id", "timestamp", "status"])

                # 拆分
                pd_arr1 = log_data.iloc[:row_n]
                pd_arr2 = log_data.iloc[row_n:]
                # 参数：添加数据, 是否无视行索引
                pd_arr = pd.concat([pd_arr1, d1]).copy()
                log_data = pd.concat([d2, pd_arr2]).copy()
                dfs.append(pd_arr)
                break
    return (dfs, interval, standard_range)


# def __gen_period(
#         start_time: datetime,
#         end_time: datetime,
#         inter: pd.Timedelta,
# ) -> list:
#     """根据开始时间, 结束时间, 时间间隔生成横坐标"""
#
#     zero = pd.to_timedelta(0)
#     period = end_time - start_time
#     num = int(period / inter)
#     if (period % inter) == zero:
#         num = num - 1
#
#     p = []
#     t = start_time
#     for i in range(num + 1):
#         s = datetime.strftime(t, "%Y-%m-%d %H") + "时"
#         t = t + inter
#         p.append(s)
#
#     return p


# def __gen_interval(length: int) -> int:
#     """根据数据长度生成时间间隔"""
#     len = length
#     if len <= 6:
#         l = 0
#     else:
#         if len <= 12:
#             l = 2
#         else:
#             l = 5
#     return l


def _gen_current_time():
    """生成当前时间的最接近的整数小时"""
    current_time = datetime.now()
    # 原始时间: 2023-11-01 15:30:45.123456
    # 整数小时时间: 2023-11-01 15:00:00
    current_timestamp = time.mktime(current_time.timetuple())
    current_time = datetime.fromtimestamp(floor(current_timestamp / 3600) * 3600)

    return current_time


# def _gen_datetime_day():
#     """前端温湿度最近一天的显示时间的横坐标为20小时内的数据"""
#     end_time = datetime.now()
#
#     start_time: datetime
#
#     start_time = end_time - timedelta(hours=20)
#
#     start_timestamp = time.mktime(start_time.timetuple())
#     start_time = datetime.fromtimestamp(floor(start_timestamp / 3600) * 3600)
#
#     return (start_time, end_time)


# def _gen_datetime_week():
#     """前端温湿度最近一周的显示时间的横坐标为6天内的数据"""
#     end_time = datetime.now()
#
#     start_time: datetime
#
#     start_time = end_time - timedelta(days=6)
#
#     start_timestamp = time.mktime(start_time.timetuple())
#     start_time = datetime.fromtimestamp(floor(start_timestamp / 3600) * 3600)
#
#     return (start_time, end_time)


# def _gen_datetime_month():
#     """前端温湿度最近一月的显示时间的横坐标为26天内的数据"""
#     end_time = datetime.now()
#
#     start_time: datetime
#
#     start_time = end_time - timedelta(days=26)
#
#     start_timestamp = time.mktime(start_time.timetuple())
#     start_time = datetime.fromtimestamp(floor(start_timestamp / 3600) * 3600)
#
#     return (start_time, end_time)


def _update_machine_OEE(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    # 1. 在数据库中筛选符合条件的 log 表记录
    data_log = __select_log_from_machine(
        machine_id=machine_id,
        start_time=start_time,
        end_time=end_time,
    )

    # print("data_log: ", data_log)

    if not isinstance(data_log, pd.DataFrame):
        return None
    # 1.2 runtime, 统计所有时间的四种状态的时长和百分比
    data_log_runtime = data_log.copy()
    runtime = __log_count_runtime(data_log_runtime)

    return runtime


def __update_machine_slice(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    # 1. 筛选符合条件的 log 记录
    data_log = __select_log_from_machine(
        machine_id=machine_id,
        start_time=start_time,
        end_time=end_time,
    )
    if data_log is None:
        return None

    # 1.3 统计切片数据
    data_log_slice = data_log.copy()
    series = {"RUNNING": [], "IDLE": [], "PAUSING": [], "NOT_CONNECT": []}
    strip_list = __gen_slice(data_log_slice)
    log_list = strip_list[0]
    inter = strip_list[1]
    s_range = strip_list[2]

    # period = __gen_period(start_time,end_time,inter)
    # interval = __gen_interval(len(period))

    runtime_slice = []
    # 统计
    for i in range(len(log_list)):
        slice_list = __log_aggre_slice(log_list[i], s_range)
        for j in range(len(slice_list)):
            runtime_slice.append(slice_list[j])
    return runtime_slice


def _update_machine_slice_daily(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    """1. 筛选符合条件的 log 记录"""
    data_log = __select_log_from_machine(
        machine_id=machine_id,
        start_time=start_time,
        end_time=end_time,
    )
    if data_log is None:
        return None

    # 1.3 统计切片数据
    data_log_slice = data_log.copy()
    strip_list = __gen_slice(data_log_slice)
    log_list = strip_list[0]
    inter = strip_list[1]
    s_range = strip_list[2]

    # period = __gen_period(start_time,end_time,inter)
    # interval = __gen_interval(len(period))
    # 统计
    series = {"RUNNING": [], "IDLE": [], "PAUSING": [], "NOT_CONNECT": []}
    for i in range(len(log_list)):
        runtime_slic = __log_count_slice(log_list[i], s_range)
        series["RUNNING"].append(runtime_slic["RUNNING"])
        series["IDLE"].append(runtime_slic["IDLE"])
        series["PAUSING"].append(runtime_slic["PAUSING"])
        series["NOT_CONNECT"].append(runtime_slic["NOT_CONNECT"])
    return series


def _update_machine_prog_rank(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    # 2 program表统计：
    # 2.1 根据开始结束时间筛选符合条件的program表id,name列
    program_data = __select_pro_from_machine(machine_id, start_time, end_time)
    if not isinstance(program_data, pd.DataFrame):
        return None

    # 2.2 统计时间内程序总数量 和 运行次数前五名的字典{ 程序名:运行次数 }
    pro_number, run_number = __pro_count_all(program_data)
    # 返回两个元素：第一个元素是程序的总数量，第二个元素是names_times字典，记录了运行次数前五的程序名及其运行次数
    return pro_number, run_number


def _update_machine_tool_rank(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    """计算刀具使用排行"""
    ## 2 program表统计：
    # 2.1 根据开始结束时间筛选符合条件的tool表id,name列
    tool_data = __select_tool_from_machine(machine_id, start_time, end_time)
    # print("tool_data: ", tool_data)
    # 2.2 统计时间内程序数量和运行次数前五名的程序名
    tool_times, tool_number = __tool_count_all(tool_data, machine_id)
    # print("tool_number: ", tool_number)
    return tool_number


def _update_machine_finish_number(
        machine_id: int,
        start_time: datetime,
        end_time: datetime,
):
    ###
    program_data = __select_pro_from_machine(machine_id, start_time, end_time)
    # print(f'{program_data}\n')
    if not isinstance(program_data, pd.DataFrame):
        return None
    # print(program_data)
    finish_number = __pro_count_number(program_data)

    return finish_number


def __divide_and_average(data, num_parts=6):
    """
    将传入的data数据分组，并计算每组的平均值
    :param data: 从数据库中查询到的排序好的元组列表，其中每个元组包含一整行数据
    :param num_parts: 分组的组数
    :return: 分组的组数个平均值数据组成的列表
    """
    # 将数据转换为浮点数数组
    data_float = np.array([float(item[0]) for item in data])

    # 将数据均匀分割成num_parts份
    split_data = np.array_split(data_float, num_parts)

    # 对每个子集计算平均值
    averages = []
    for subset in split_data:
        avg = np.mean(subset, axis=0)  # 计算平均值，axis=0表示按列计算
        averages.append(avg)

    return averages


def __select_temperature_from_machine(current_time):
    """
    从COLLECT_DATA_PLACE机床获取温度数据
    """
    data = select_from_single_machine(
        machine_index=COLLECT_DATA_PLACE,
        table_name="temperature",
        column_name=["temperature"],
        where=f"create_time >= '{current_time}' and create_time <= '{current_time + timedelta(seconds=59)}'",
    )
    if data:
        data = data[0][0]
    else:
        data = select_from_single_machine(
            machine_index=COLLECT_DATA_PLACE,
            table_name="temperature",
            column_name=["temperature"],
            where=f"create_time >= '{current_time - timedelta(days=3)}' and create_time <= '{current_time}'",
        )[-1][0]
    # print(f"{current_time}的温度数据：", data)
    return data


def __select_humidity_from_machine(current_time):
    """
    从COLLECT_DATA_PLACE机床获取湿度数据
    """
    data = select_from_single_machine(
        machine_index=COLLECT_DATA_PLACE,
        table_name="humidity",
        column_name=["humidity"],
        where=f"create_time >= '{current_time}' and create_time <= '{current_time + timedelta(seconds=59)}'",
    )
    if data:
        data = data[0][0]
    else:
        data = select_from_single_machine(
            machine_index=COLLECT_DATA_PLACE,
            table_name="humidity",
            column_name=["humidity"],
            where=f"create_time >= '{current_time - timedelta(days=3)}' and create_time <= '{current_time}'",
        )[-1][0]
    #     print(f"{current_time}的湿度数据：", data)
    return data


def __select_electricity_from_machine(current_time):
    data = select_from_single_machine(
        machine_index=COLLECT_DATA_PLACE,
        table_name="electricity",
        column_name=["electricity"],
        where=f"create_time >= '{current_time}' and create_time <= '{current_time + timedelta(seconds=59)}'",
    )
    if data:
        data = data[0][0]
    else:
        data = select_from_single_machine(
            machine_index=COLLECT_DATA_PLACE,
            table_name="electricity",
            column_name=["electricity"],
            where=f"create_time >= '{current_time - timedelta(days=3)}' and create_time <= '{current_time}'",
        )[-1][0]
    #     print(f"{current_time}的电量数据：", data)
    return data


def __get_electricity_from_machine(machine_id, current_time):
    """
    根据machine_id从不同的表中取出最新的电量数据
    """
    table_name = MACHINE_ID_TABLE_NAME[machine_id]
    # print("table_name:", table_name)
    data = select_from_single_machine(
        machine_index=COLLECT_DATA_PLACE,
        table_name=f"`{table_name}`",
        column_name=["electricity"],
        where=f"create_time >= '{current_time}' and create_time <= '{current_time + timedelta(seconds=59)}'",
    )
    if data:
        print("@@@@@@@@@@@@", data)
        data = data[0][0]
    else:
        data = select_from_single_machine(
            machine_index=COLLECT_DATA_PLACE,
            table_name=f"`{table_name}`",
            column_name=["electricity"],
            where=f"create_time >= '{current_time - timedelta(days=3)}' and create_time <= '{current_time}'",
        )[-1][0]
    #     print(f"{current_time}的电量数据：", data)
    # print(type(data))
    return data


# def _get_temperature_avg_data_from_machine(start_time, end_time):
#     """
#     获取时间范围内的6组温度的平均值数据
#     """
#     try:
#         data = __select_temperature_from_machine(start_time, end_time)
#
#         res = __divide_and_average(data, num_parts=6)
#
#         return [round(r, 2) for r in res]
#     except Exception as e:
#         print(f"获取温度数据失败：{e}")
#         return []
#
#
# def _get_humidity_avg_data_from_machine(start_time, end_time):
#     """
#     获取时间范围内的6组湿度的平均值数据
#     """
#     try:
#         data = __select_humidity_from_machine(start_time, end_time)
#
#         averages = __divide_and_average(data, num_parts=6)
#
#         return [round(average, 2) for average in averages]
#     except Exception as e:
#         print(f"获取湿度数据失败：{e}")
#         return []

def _get_temperature_data_from_machine(time_interval: str):
    current_time = _gen_current_time()
    try:
        if time_interval == "day-4hour":
            return [__select_temperature_from_machine(current_time),
                    __select_temperature_from_machine(current_time - timedelta(hours=4)),
                    __select_temperature_from_machine(current_time - timedelta(hours=8)),
                    __select_temperature_from_machine(current_time - timedelta(hours=12)),
                    __select_temperature_from_machine(current_time - timedelta(hours=16)),
                    __select_temperature_from_machine(current_time - timedelta(hours=20))][::-1]
        elif time_interval == "week-1day":
            return [__select_temperature_from_machine(current_time),
                    __select_temperature_from_machine(current_time - timedelta(days=1)),
                    __select_temperature_from_machine(current_time - timedelta(days=2)),
                    __select_temperature_from_machine(current_time - timedelta(days=3)),
                    __select_temperature_from_machine(current_time - timedelta(days=4)),
                    __select_temperature_from_machine(current_time - timedelta(days=5))][::-1]
        elif time_interval == "month-5day":
            return [__select_temperature_from_machine(current_time),
                    __select_temperature_from_machine(current_time - timedelta(days=5)),
                    __select_temperature_from_machine(current_time - timedelta(days=10)),
                    __select_temperature_from_machine(current_time - timedelta(days=15)),
                    __select_temperature_from_machine(current_time - timedelta(days=20)),
                    __select_temperature_from_machine(current_time - timedelta(days=25))][::-1]
    except Exception as e:
        logger.error(f"获取温度数据失败：{e}")
        return []


def _get_humidity_data_from_machine(time_interval: str):
    current_time = _gen_current_time()
    try:
        if time_interval == "day-4hour":
            return [__select_humidity_from_machine(current_time),
                    __select_humidity_from_machine(current_time - timedelta(hours=4)),
                    __select_humidity_from_machine(current_time - timedelta(hours=8)),
                    __select_humidity_from_machine(current_time - timedelta(hours=12)),
                    __select_humidity_from_machine(current_time - timedelta(hours=16)),
                    __select_humidity_from_machine(current_time - timedelta(hours=20))][::-1]
        elif time_interval == "week-1day":
            return [__select_humidity_from_machine(current_time),
                    __select_humidity_from_machine(current_time - timedelta(days=1)),
                    __select_humidity_from_machine(current_time - timedelta(days=2)),
                    __select_humidity_from_machine(current_time - timedelta(days=3)),
                    __select_humidity_from_machine(current_time - timedelta(days=4)),
                    __select_humidity_from_machine(current_time - timedelta(days=5))][::-1]
        elif time_interval == "month-5day":
            return [__select_humidity_from_machine(current_time),
                    __select_humidity_from_machine(current_time - timedelta(days=5)),
                    __select_humidity_from_machine(current_time - timedelta(days=10)),
                    __select_humidity_from_machine(current_time - timedelta(days=15)),
                    __select_humidity_from_machine(current_time - timedelta(days=20)),
                    __select_humidity_from_machine(current_time - timedelta(days=25))][::-1]
    except Exception as e:
        logger.error(f"获取湿度数据失败：{e}")
        return []


# def _get_electricity_avg_data_from_machine(start_time, end_time):
#     """
#     获取时间范围内的6组总电量的平均值数据，作为总排放量/t
#     """
#     try:
#         data = __select_electricity_from_machine(start_time, end_time)
#
#         averages = __divide_and_average(data, num_parts=6)
#
#         res = [round(average * 0.000785, 2) for average in averages]
#
#         # 防止数据变化太少，导致前端展示的曲线为一根直线
#         res[0] = round(res[0] - res[0] * 0.1, 2)
#         res[-1] = round(res[-1] + res[-1] * 0.1, 2)
#         return res
#     except Exception as e:
#         print(f"获取总排放量数据失败：{e}，当前res：{res}")
#         return []

def _get_total_carbon_emissions_data_from_machine(time_interval: str):
    """
    获取时间范围内的6组总碳排放的数据，作为总排放量/t
    """
    # current_time = datetime.now()
    current_time = _gen_current_time()
    try:
        if time_interval == "day-4hour":
            return [round(__select_electricity_from_machine(current_time) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(hours=4)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(hours=8)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(hours=12)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(hours=16)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(hours=20)) * 0.000785,
                          2)][::-1]
        elif time_interval == "week-1day":
            return [round(__select_electricity_from_machine(current_time) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=1)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=2)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=3)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=4)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=5)) * 0.000785, 2)][::-1]
        elif time_interval == "month-5day":
            return [round(__select_electricity_from_machine(current_time) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=5)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=10)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=15)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=20)) * 0.000785, 2),
                    round(__select_electricity_from_machine(current_time - timedelta(days=25)) * 0.000785, 2)][::-1]
    except Exception as e:
        logger.error(f"获取总排放量数据失败：{e}")
        return []


def _get_total_carbon_emissions_data_from_single_machine(machine_id, time_interval: str):
    """
    获取时间范围内的6组总碳排放的数据，作为总排放量/t
    """
    # current_time = datetime.now()
    current_time = _gen_current_time()
    try:
        if time_interval == "day-4hour":
            return [round(__get_electricity_from_machine(machine_id, current_time) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(hours=4)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(hours=8)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(hours=12)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(hours=16)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(hours=20)) * 0.000785,
                          2)][::-1]
        elif time_interval == "week-1day":
            return [round(__get_electricity_from_machine(machine_id, current_time) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=1)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=2)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=3)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=4)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=5)) * 0.000785, 2)][
                   ::-1]
        elif time_interval == "month-5day":
            return [round(__get_electricity_from_machine(machine_id, current_time) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=5)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=10)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=15)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=20)) * 0.000785, 2),
                    round(__get_electricity_from_machine(machine_id, current_time - timedelta(days=25)) * 0.000785, 2)][
                   ::-1]
    except Exception as e:
        logger.error(f"获取总排放量数据失败：{e}")
        return []


# def _get_electricity_diff_data_from_machine(start_time, end_time):
#     """
#     从H8000机床 获取时间范围内的7组总电量的平均值，返回每组平均值之间的差值，作为每日排放量/kg
#     """
#     try:
#         data = __select_electricity_from_machine(start_time, end_time)
#
#         averages = __divide_and_average(data, num_parts=7)
#
#         diff_data = [round((b - a) * 0.785, 2) for a, b in zip(averages[:-1], averages[1:])]
#         # print("averages:", averages)
#         # print("b == ", averages[:-1])
#         # print("a == ", averages[1:])
#
#         return diff_data
#     except Exception as e:
#         print(f"获取每日排放量数据失败：{e}")
#         return []
# return [round(dd*0.785, 2) for dd in diff_data]

def _get_daily_carbon_emissions_data_from_machine(time_interval: str):
    """
    从H8000机床 获取时间范围内的7组总电量的平均值，返回每组平均值之间的差值，作为每日排放量/kg
    """
    # current_time = datetime.now()
    current_time = _gen_current_time()
    res = []
    try:
        if time_interval == "day-4hour":
            res = [__select_electricity_from_machine(current_time),
                   __select_electricity_from_machine(current_time - timedelta(hours=4)),
                   __select_electricity_from_machine(current_time - timedelta(hours=8)),
                   __select_electricity_from_machine(current_time - timedelta(hours=12)),
                   __select_electricity_from_machine(current_time - timedelta(hours=16)),
                   __select_electricity_from_machine(current_time - timedelta(hours=20)),
                   __select_electricity_from_machine(current_time - timedelta(hours=24))][::-1]
        elif time_interval == "week-1day":
            res = [__select_electricity_from_machine(current_time),
                   __select_electricity_from_machine(current_time - timedelta(days=1)),
                   __select_electricity_from_machine(current_time - timedelta(days=2)),
                   __select_electricity_from_machine(current_time - timedelta(days=3)),
                   __select_electricity_from_machine(current_time - timedelta(days=4)),
                   __select_electricity_from_machine(current_time - timedelta(days=5)),
                   __select_electricity_from_machine(current_time - timedelta(days=6))][::-1]
        elif time_interval == "month-5day":
            res = [__select_electricity_from_machine(current_time),
                   __select_electricity_from_machine(current_time - timedelta(days=5)),
                   __select_electricity_from_machine(current_time - timedelta(days=10)),
                   __select_electricity_from_machine(current_time - timedelta(days=15)),
                   __select_electricity_from_machine(current_time - timedelta(days=20)),
                   __select_electricity_from_machine(current_time - timedelta(days=25)),
                   __select_electricity_from_machine(current_time - timedelta(days=30))][::-1]

        diff_data = [round((b - a) * 0.785, 2) for a, b in zip(res[:-1], res[1:])]
        # print("diff_data: ", diff_data)
        # print("averages:", averages)
        # print("b == ", averages[:-1])
        # print("a == ", averages[1:])

        return diff_data
    except Exception as e:
        logger.error(f"获取每日排放量数据失败：{e}")
        return []


def _get_daily_carbon_emissions_data_from_single_machine(machine_id, time_interval: str):
    """
    从H8000机床 获取时间范围内的7组总电量的平均值，返回每组平均值之间的差值，作为每日排放量/kg
    """
    # current_time = datetime.now()
    current_time = _gen_current_time()
    res = []
    try:
        if time_interval == "day-4hour":
            res = [__get_electricity_from_machine(machine_id, current_time),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(hours=4)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(hours=8)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(hours=12)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(hours=16)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(hours=20)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(hours=24))][::-1]
        elif time_interval == "week-1day":
            res = [__get_electricity_from_machine(machine_id, current_time),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=1)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=2)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=3)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=4)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=5)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=6))][::-1]
        elif time_interval == "month-5day":
            res = [__get_electricity_from_machine(machine_id, current_time),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=5)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=10)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=15)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=20)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=25)),
                   __get_electricity_from_machine(machine_id, current_time - timedelta(days=30))][::-1]

        diff_data = [round((b - a) * 0.785, 2) for a, b in zip(res[:-1], res[1:])]
        # print("diff_data: ", diff_data)
        # print("averages:", averages)
        # print("b == ", averages[:-1])
        # print("a == ", averages[1:])

        return diff_data
    except Exception as e:
        logger.error(f"获取每日排放量数据失败：{e}")
        return []


class AlarmListener(threading.Thread):
    """
    机床报警监听器
    为每台机床创建独立的订阅线程，监听其报警通道
    """

    def __init__(self, machine_id: str, machine_name: str, channel: str):
        super().__init__(daemon=True)
        self.machine_id = machine_id
        self.machine_name = machine_name
        self.channel = channel
        self.running = True
        self.name = f"AlarmListener_{machine_id}"

    def run(self):
        """运行监听线程"""
        # logger.info(f"机床 {self.machine_id} 报警监听器启动，订阅通道: {self.channel}")

        while self.running:
            try:
                sub = subscribe_channel(channel=self.channel)
                logger.info(f"机床 {self.machine_id} 成功订阅通道 {self.channel}")

                while self.running:
                    try:
                        item = sub.parse_response()
                        if item and len(item) >= 3 and item[0] == "message":
                            message_data = item[2]
                            self._process_alarm_message(message_data)
                    except Exception as e:
                        logger.error(f"机床 {self.machine_id} 解析报警消息失败: {e}")
                        time.sleep(1)
                        break

            except Exception as e:
                logger.error(f"机床 {self.machine_id} 订阅通道失败: {e}，5秒后重试...")
                time.sleep(5)

    def _process_alarm_message(self, message_str: str):
        """
        处理接收到的报警消息
        :param message_str: 消息字符串
        """
        try:
            data = json.loads(message_str)
            # logger.info(f"机床 {self.machine_id} 收到报警消息: {data}")

            task = data.get("task", "")
            message_type = data.get("message", "")
            alarm_data = data.get("data", {})

            if task == "warning_data" and message_type == "warning start":
                timestamps = alarm_data.get("timestamps", "")
                tools = alarm_data.get("tools", "")

                forward_message = {
                    "task": "warning_data",
                    "machine_id": str(self.machine_id),
                    "machine_name": str(self.machine_name),
                    "message": str(message_type),
                    "data": {
                        "timestamps": str(timestamps),
                        "tools": str(tools)
                    }
                }

                json_message = json.dumps(forward_message, ensure_ascii=False)
                publish_message(LOW_FREQ, json_message)
                logger.info(f"已转发机床 {self.machine_id} 的报警消息到 {LOW_FREQ} 通道")

        except Exception as e:
            logger.error(f"机床 {self.machine_id} 处理报警消息失败: {e}, 原始消息: {message_str}")

    def stop(self):
        """停止监听"""
        self.running = False
        logger.info(f"机床 {self.machine_id} 报警监听器停止")


# 存放机床的监控实例
alarm_listeners = []


def start_alarm_listeners():
    """
    启动所有机床的报警监听器
    此函数应在程序启动时调用
    """
    global alarm_listeners

    logger.info("开始启动机床报警监听器...")

    machine_id_list = __get_machine_id_list()
    machine_name_list = __get_machine_name_list()

    for i in range(len(machine_id_list)):
        listener = AlarmListener(machine_id_list[i], machine_name_list[i], LOW_FREQ)
        listener.start()
        alarm_listeners.append(listener)
        logger.info(f"已启动机床 {machine_id_list[i]} 的报警监听器")

    logger.info(f"共启动 {len(alarm_listeners)} 个报警监听器")


def stop_alarm_listeners():
    """
    停止所有机床的报警监听器
    此函数应在程序退出时调用
    """
    global alarm_listeners

    logger.info("正在停止所有机床报警监听器...")

    for listener in alarm_listeners:
        listener.stop()

    for listener in alarm_listeners:
        listener.join(timeout=2)

    alarm_listeners.clear()
    logger.info("所有机床报警监听器已停止")


def UpdAllOEE(time_interval: str):
    """2-1 更新所有机床的OEE    车间总览 - 设备有效运行率； 车间大屏 - 右上角的设备有效运行率"""

    temp_dict = {}
    dict_list = [0, 0, 0, 0]
    status_list = ["running", "breakdown", "pausing", "shutdown"]
    per_list = []

    if __check_time_interval(time_interval=time_interval):
        # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
        start_time, end_time = __get_workday_time(time_interval)

        # print(start_time, end_time)

        # 只计算MACHINE_ID_LIST数组内机床的OEE总和
        for i in range(len(MACHINE_ID_LIST)):
            OEE_list = _update_machine_OEE(
                int(MACHINE_ID_LIST[i]),
                start_time,
                end_time,
            )
            # print("OEE_list: ", OEE_list)
            if OEE_list is None:
                return None

            for j in range(len(status_list)):
                dict_list[j] += OEE_list[MACHINE_STATUS[status_list[j]]][0]

        per_list = [str(round(x / sum(dict_list), 2)) for x in dict_list]

        # 7-1 防止per_list列表总和小于1
        per_list_int = [float(x) for x in per_list]
        if sum(per_list_int) < 1:
            difference = 1 - sum(per_list_int)
            # 如果总和少于1，则将缺少的部分填充到running状态中，使其的总和保证 = 1
            per_list[0] = str(float(per_list[0]) + difference)

        # 防止per_list列表总和大于1
        if sum(per_list_int) > 1:
            difference = sum(per_list_int) - 1
            # 如果总和大于1，则将多余的部分从pausing状态中删除，使其的总和保证 = 1
            per_list[2] = str(float(per_list[2]) - difference)

        # 7-2 防止出现有些状态的百分比大于100，有些百分比小于0
        for per in per_list:
            if float(per) > 1 or float(per) < 0:
                per_list = ["0.8", "0.0", "0.2", "0.0"]
                break

    temp_dict["task"] = str("update_all_OEE")
    temp_dict["time_interval"] = str(time_interval)
    if sum(dict_list) != 0:
        temp_dict["pie_list"] = [status_list, per_list]
        j = json.dumps(temp_dict, ensure_ascii=False)
    else:
        logger.error("更新所有机床OEE失败：时间间隔不正确, 请保证时间间隔是day-4hour, week-1day, month-5day之一")
        temp_dict["pie_list"] = []
        j = json.dumps(temp_dict, ensure_ascii=False)
    # print("更新所有机床OEE：", j)
    publish_message(LOW_FREQ, j)

    return per_list


def UpdFinish(time_interval: str) -> None:
    """2-2 更新所有机床完成件数   车间总览 - 设备完成排名 - 设备完成数  【更新后此接口作废】"""
    # temp_dict = {}
    # prog_list = []
    # machine_list = []
    # if __check_time_interval(time_interval=time_interval):
    #     machine_num = __get_machine_num()
    #     machine_id_list = __get_machine_id_list()
    #     machine_name_list = __get_machine_name_list()
    #     for i in range(machine_num):
    #         start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    #         run_number = _update_machine_finish_number(machine_id_list[i], start_time, end_time)
    #         # print(run_number)
    #         if run_number is None:
    #             return None
    #         machine_name = machine_name_list[i]
    #         prog_list.append(run_number)
    #         machine_list.append(machine_name)
    #
    # temp_dict["task"] = str("update_finish")
    # temp_dict["time_interval"] = str(time_interval)
    # temp_dict["finish_list"] = [machine_list, prog_list]
    # # print([machine_list, prog_list])
    # j = json.dumps(temp_dict, ensure_ascii=False)
    #
    # publish_message(LOW_FREQ, j)
    pass


def UpdFinishRate(time_interval: str) -> None:
    """2-3 更新所有机床完成率, 车间总览 - 设备完成排名 - 设备完成率  【更新后此接口作废】"""

    # temp_dict = {}
    # prog_list = []
    # machine_list = []
    # if __check_time_interval(time_interval=time_interval):
    #     machine_num = __get_machine_num()
    #     machine_id_list = __get_machine_id_list()
    #     machine_name_list = __get_machine_name_list()
    #     for i in range(machine_num):
    #         start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    #         finish_rate = 0
    #         run_number = _update_machine_finish_number(machine_id_list[i], start_time, end_time)
    #         # 修改完成率逻辑(完成零件数 除 运行程序数或执行任务数)，待验证
    #         rows = select_from_single_machine(
    #             machine_index=machine_id_list[i],
    #             table_name="program",
    #             column_name=["COUNT(id)"],
    #             where=f"end_time IS NOT NULL AND run_time > 50 AND start_time >= '{start_time}' AND start_time <= '{end_time}'",
    #         )
    #         if rows:
    #             if rows[0][0] != 0:
    #                 finish_rate = round(int(rows[0][0]) / run_number, 2)
    #         machine_name = machine_name_list[i]
    #         prog_list.append(str(finish_rate))
    #         machine_list.append(machine_name)
    #
    # temp_dict["task"] = str("update_finish_rate")
    # temp_dict["time_interval"] = str(time_interval)
    # # temp_dict["finish_rate_list"] = [machine_list, prog_list]
    # temp_dict["finish_rate_list"] = [machine_list, prog_list]
    # # print("--------------------------设备完成率: ", prog_list)
    # j = json.dumps(temp_dict, ensure_ascii=False)
    #
    # publish_message(LOW_FREQ, j)
    pass


def UpdWholeIndex(time_interval: str) -> None:
    """2-4 车间总览 - 设备运行状态 """
    temp_dict = {"task": str("update_whole_index")}

    status_index = ["running", "shutdown", "breakdown", "pausing"]
    machine_status_num = [0, 0, 0, 0]
    # 离线机床数量
    offline_machine_num = 0
    if __check_time_interval(time_interval=time_interval):
        machine_num = __get_machine_num()
        # 只计算MACHINE_ID_LIST数组内的机床
        for i in range(len(MACHINE_ID_LIST)):
            start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
            # 设备运行状态为 查询每个机床的log表中最新行的status列数据
            machine_status = __select_status_from_machine(MACHINE_ID_LIST[i], start_time, end_time)
            machine_status = machine_status.replace("(", "")
            machine_status = machine_status.replace(")", "")
            machine_status = machine_status.replace("[", "")
            machine_status = machine_status.replace("]", "")
            machine_status = machine_status.replace("'", "")
            machine_status = machine_status.replace('"', "")
            machine_status = machine_status.replace(",", "")

            index = status_index.index(MACHINE_STATUS_INV[machine_status])
            machine_status_num[index] = machine_status_num[index] + 1

            # run_number = _update_machine_finish_number(machine_id_list[i], start_time, end_time)
            # if run_number is None:
            #     return None
            # prog_list.append(run_number)

            # 新增：计算所有机床的完成零件数
            # rows = select_from_single_machine(
            #     machine_index=machine_id_list[i],
            #     table_name="program",
            #     column_name=["COUNT(id)"],
            #     where=f"end_time IS NOT NULL AND run_time > 50 AND start_time >= '{start_time}' AND start_time <= '{end_time}'",
            # )
            # if rows:
            #     product_finish_number += int(rows[0][0])
        # product_finish_number, _ = _get_finish_and_planned_number_from_mes(time_interval)
        # machine_num是总共的机床数,被减数3是一期三台机床, 在减去在线机床数
        offline_machine_num = machine_num-3-len(MACHINE_ID_LIST)

    temp_dict["time_interval"] = str(time_interval)
    temp_dict["equip_index"] = [status_index, machine_status_num]
    temp_dict["product"] = offline_machine_num
    # temp_dict["product"] = sum(prog_list)

    # 通过所有机床完成零件数 / 所有机床运行的程序数 = 总完成率
    # temp_dict["product_rate"] = round(int(product_finish_number) / sum(prog_list), 2)

    # 6-18 修改完成率获取方式
    # temp_dict["product_rate"] = run_status[time_interval]

    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdEnv(time_interval: str) -> None:
    """2-5 车间总览-温湿度和碳排放和电量"""
    temp_dict = {"task": str("update_env")}
    # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    try:
        temp_dict["time_interval"] = str(time_interval)
        humidity = _get_humidity_data_from_machine(time_interval)
        temperature = _get_temperature_data_from_machine(time_interval)
        total_carbon_emissions = _get_total_carbon_emissions_data_from_machine(time_interval)
        daily_carbon_emissions = _get_daily_carbon_emissions_data_from_machine(time_interval)
        # 待测试
        daily_electricity_consumption = [round(item / 0.785, 2) for item in daily_carbon_emissions]
        total_electricity_consumption = [round(item / 0.000785, 2) for item in total_carbon_emissions]
        print("humidity: ", humidity)
        print("temperature: ", temperature)
        print("total_carbon_emissions: ", total_carbon_emissions)
        print("daily_carbon_emissions: ", daily_carbon_emissions)
        print("daily_electricity_consumption: ", daily_electricity_consumption)
        print("total_electricity_consumption: ", total_electricity_consumption)

        temp_dict["humidity"] = humidity
        temp_dict["temperature"] = temperature
        temp_dict["daily_carbon_emissions"] = daily_carbon_emissions
        temp_dict["total_carbon_emissions"] = total_carbon_emissions
        temp_dict["daily_electricity_consumption"] = daily_electricity_consumption
        temp_dict["total_electricity_consumption"] = total_electricity_consumption
        j = json.dumps(temp_dict, ensure_ascii=False)
    except Exception as e:
        logger.error(e)
        print(e)
        temp_dict["humidity"] = ["0.98", "0.25", "0.68", "0.67", "0.97", "0.39"]
        temp_dict["temperature"] = ["23.9", "32.7", "12.6", "14.7", "22.9", "10.8"]
        temp_dict["daily_carbon_emissions"] = ["2.8", "3.0", "3.4", "3.6", "2.4", "3.2"]  # 每日排放量
        temp_dict["total_carbon_emissions"] = ["243.0", "366.6", "488.0", "572.0", "677.0", "789.0"]  # 总排放量
        temp_dict["daily_electricity_consumption"] = ["25.0", "23.7", "24.0", "25.0", "26.0", "22.0"]
        temp_dict["total_electricity_consumption"] = ["323.0", "452.6", "589.0", "665.0", "788.0", "890.0"]
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdMachineEnv(time_interval: str, machine_id: int):
    """
    机床动态 - 温湿度，碳排放，电量  【没用上】
    """
    temp_dict = {"task": str("update_single_machine_env")}
    try:
        temp_dict["time_interval"] = str(time_interval)
        humidity = _get_humidity_data_from_machine(time_interval)
        temperature = _get_temperature_data_from_machine(time_interval)
        total_carbon_emissions = _get_total_carbon_emissions_data_from_single_machine(machine_id, time_interval)
        daily_carbon_emissions = _get_daily_carbon_emissions_data_from_single_machine(machine_id, time_interval)
        # 待测试
        daily_electricity_consumption = [round(item / 0.785, 2) for item in daily_carbon_emissions]
        total_electricity_consumption = [round(item / 0.000785, 2) for item in total_carbon_emissions]
        # print("humidity: ", humidity)
        # print("temperature: ", temperature )
        # print("total_carbon_emissions: ", total_carbon_emissions)
        # print("daily_carbon_emissions: ", daily_carbon_emissions)
        # print("daily_electricity_consumption: ", daily_electricity_consumption)
        # print("total_electricity_consumption: ", total_electricity_consumption)

        temp_dict["humidity"] = humidity
        temp_dict["temperature"] = temperature
        temp_dict["daily_carbon_emissions"] = daily_carbon_emissions
        temp_dict["total_carbon_emissions"] = total_carbon_emissions
        temp_dict["daily_electricity_consumption"] = daily_electricity_consumption
        temp_dict["total_electricity_consumption"] = total_electricity_consumption
        j = json.dumps(temp_dict, ensure_ascii=False)
    except Exception as e:
        logger.error(e)
        print(e)
        temp_dict["humidity"] = ["0.98", "0.25", "0.68", "0.67", "0.97", "0.39"]
        temp_dict["temperature"] = ["23.9", "32.7", "12.6", "14.7", "22.9", "10.8"]
        temp_dict["daily_carbon_emissions"] = ["2.8", "3.0", "3.4", "3.6", "2.4", "3.2"]  # 每日排放量
        temp_dict["total_carbon_emissions"] = ["243.0", "366.6", "488.0", "572.0", "677.0", "789.0"]  # 总排放量
        temp_dict["daily_electricity_consumption"] = ["25.0", "23.7", "24.0", "25.0", "26.0", "22.0"]
        temp_dict["total_electricity_consumption"] = ["323.0", "452.6", "589.0", "665.0", "788.0", "890.0"]
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdProduct(time_interval: str) -> None:
    """2-6 车间总览 - 生产完成进度情况  车间大屏 - 生产完成进度情况   【通过mes接口获取 已完成数 和 计划完成数 的数据】 """

    product_finish_number = 0
    product_planned_finish_number = 0
    if __check_time_interval(time_interval=time_interval):
        # 调用mes接口获取数据
        product_finish_number, product_planned_finish_number = _get_finish_and_planned_number_from_mes(time_interval)

    temp_dict = {}
    temp_dict["task"] = str("update_product")
    try:
        temp_dict["time_interval"] = str(time_interval)
        # temp_dict["product_finish_number"] = 33
        temp_dict["product_finish_number"] = product_finish_number
        temp_dict["product_planned_finish_number"] = product_planned_finish_number
        # temp_dict["product_planned_finish_number"] = 66
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["product_finish_number"] = 0
        temp_dict["product_planned_finish_number"] = 0
        j = json.dumps(temp_dict, ensure_ascii=False)
    # print("已完成数和计划完成数： ", product_finish_number, product_planned_finish_number)
    publish_message(LOW_FREQ, j)


def UpdProgRank(time_interval: str, machine_id: int):
    """2-10 进入机床 - 程序运行次数排行； 机床动态 - 程序运行次数"""

    temp_dict = {}
    # 程序名称列表
    prog_list = []
    # 程序运行次数列表
    run_time_list = []

    if __check_time_interval(time_interval=time_interval):
        start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
        # 返回一个包含两个元素的元组：第一个元素是程序的总数量，第二个元素是names_times字典，记录了运行次数前五的程序名及其运行次数
        machine_prog_rank = _update_machine_prog_rank(machine_id, start_time, end_time)

        if not machine_prog_rank:
            return None

        prog_number, run_number = machine_prog_rank
        # key：程序名    value：运行次数
        for key, value in run_number.items():
            prog_list.append(key)
            run_time_list.append(value)

    temp_dict["task"] = str("update_programm_rank")
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_id"] = str(machine_id)
    if sum(run_time_list) != 0:
        temp_dict["programm_rank"] = [prog_list, run_time_list]
        j = json.dumps(temp_dict, ensure_ascii=False)
    else:
        temp_dict["programm_rank"] = []
        j = json.dumps(temp_dict, ensure_ascii=False)
    # print("程序排名： ", j)
    publish_message(LOW_FREQ, j)

    return temp_dict


# NOTE 接口已调整, 等待前端界面调整后测试
def UpdToolRank(time_interval: str, machine_id: int):
    """2-11 进入机床 - 刀具使用次数排行； 机床动态 - 刀具使用次数"""

    temp_dict = {}
    run_time_list = []
    prog_list = []

    if __check_time_interval(time_interval=time_interval):
        start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
        run_number = _update_machine_tool_rank(machine_id, start_time, end_time)

        for key, value in run_number.items():
            prog_list.append(key)
            run_time_list.append(value)

    temp_dict["task"] = str("update_tool_rank")
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_id"] = str(machine_id)

    if sum(run_time_list) != 0:
        temp_dict["tool_rank"] = [prog_list, run_time_list]
        j = json.dumps(temp_dict, ensure_ascii=False)
    else:
        temp_dict["tool_rank"] = []
        j = json.dumps(temp_dict, ensure_ascii=False)
    # print("刀具排名： ", j)
    publish_message(LOW_FREQ, j)

    return temp_dict


def UpdLog(time_interval: str):
    """2-15 更新车间日志   【更新后此接口作废】"""
    # log 字段返回的类型应该是列表还是字典？目前是列表

    # machine_num = __get_machine_num()
    # machine_id_list = __get_machine_id_list()
    # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    # log = None
    # log_dict = {}
    # for i in range(machine_num):
    #     flag, log_data = __select_top_log_from_machine(
    #         int(machine_id_list[i]),
    #         start_time,
    #         end_time,
    #     )
    #     if flag is None:
    #         return None
    #     if flag == str(1):
    #         # print("log_data", log_data)
    #         log = pd.concat([log, log_data]).copy()
    # try:
    #     # 在转换为字典之前，将Timestamp转换为字符串
    #     str_log = log.apply(lambda col: col.dt.strftime('%Y-%m-%d %H:%M:%S') if col.dtype == 'datetime64[ns]' else col)
    #     log_dict = str_log.to_dict(orient="records")
    # except Exception as e:
    #     print(f"Error during conversion: {e}")
    #     log_dict = []
    #
    # temp_dict = {}
    # temp_dict["task"] = str("update_workshop_log")
    # temp_dict["time_interval"] = time_interval
    # # print("log_dict:", log_dict)
    # # print("log", log)
    # # 待测试,将log_dict改成log_dict[0]
    # temp_dict["log"] = log_dict[0]
    #
    # j = json.dumps(temp_dict, ensure_ascii=False)
    # publish_message(LOW_FREQ, j)
    #
    # return temp_dict
    pass


def UpdSlice(time_interval: str, machine_id: int):
    """2-13 更新单台机床切片  车间大屏 - 运行状态切片"""

    machine_name_list = __get_machine_name_list()
    machine_id_list = __get_machine_id_list()
    # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    start_time, end_time = __get_workday_time(time_interval)
    runtime_slice = __update_machine_slice(machine_id, start_time, end_time)

    if runtime_slice is None:
        return None

    slice_final = []

    for slice in runtime_slice:
        slice_final.append([slice[1], MACHINE_STATUS_INV[str(slice[0])]])

    temp_dict = {}
    temp_dict["task"] = str("update_equip_slice")
    temp_dict["machine_id"] = str(machine_id)
    temp_dict["machine_name"] = str(machine_name_list[int(machine_id_list.index(str(machine_id)))])
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_slice"] = slice_final
    j = json.dumps(temp_dict, ensure_ascii=False)
    # print("运行状态切片: ", j)
    # max_num = 0
    # for s in slice_final:
    #     # print(s[0])
    #     if s[0] > max_num:
    #         max_num = s[0]
    # print(f"{time_interval}  {machine_id}机床的运行状态切片最大值为：", max_num)
    publish_message(LOW_FREQ, j)

    return temp_dict


def UpdMachineEnergy(time_interval: str) -> None:
    """2-16 更新所有机床能耗  车间大屏 - 机床能耗排行【假数据】 【更新大屏前端后此接口作废】"""
    # dice = random.randint(0, 1)
    # rank = [[["H6000", "H8000", "NHM6300"], [89, 86, 90]], [["H6000", "H8000", "NHM6300"], [88, 91, 87]]]
    temp_dict = {"task": str("update_machine_energy")}
    try:
        temp_dict["time_interval"] = str(time_interval)
        # temp_dict["energy_rank"] = rank[0]
        temp_dict["energy_rank"] = [["H6000", "H8000", "NHM6300"], [89, 86, 90]]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["energy_rank"] = []
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdEnergyPartion(time_interval: str) -> None:
    """2-18 更新总体能耗构成  【更新大屏前端后此接口作废】"""
    # dice = random.randint(0, 1)
    # energy_partion = [{"running": 68, "shutdown": 23, "breakdown": 7, "pausing": 2},
    #                   {"running": 89, "shutdown": 1, "breakdown": 1, "pausing": 9}]
    temp_dict = {"task": str("update_energy_partion")}
    try:
        temp_dict["time_interval"] = str(time_interval)

        temp_dict["energy_partion"] = {'running': 32, 'shutdown': 23, 'breakdown': 2, 'pausing': 43}
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["energy_partion"] = {}
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdEnergyPartionMachine(time_interval: str, machine_id: int) -> None:
    """
    2-19 更新单台机床能耗  【更新大屏前端后此接口作废】【和机床动态的oee相关，pass掉的话没有数据】
    """
    # dice = random.randint(0, 1)
    # energy_partion = [{"running": 68, "shutdown": 23, "breakdown": 7, "pausing": 2},
    #                   {"running": 89, "shutdown": 1, "breakdown": 1, "pausing": 9}]
    temp_dict = {"task": str("update_energy_partion_machine")}
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)

        temp_dict["energy_partion"] = {'running': 32, 'shutdown': 23, 'breakdown': 2, 'pausing': 43}
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["energy_partion"] = {}
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdCarbonMachine(time_interval: str, machine_id: int) -> None:
    """ 2-20 车间总览 - 碳排放【假数据】  【更新大屏前端后此接口作废】"""
    temp_dict = {"task": str("update_workshop_carbon_emission_machine")}
    # return None
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        # temp_dict["carbon_emission"] = carbon_emissions[dice][time_interval]
        # temp_dict["carbon_per_money"] = carbon_per_money[dice][time_interval]
        temp_dict["carbon_emission"] = ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"]
        temp_dict["carbon_per_money"] = ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["carbon_emission"] = []
        j = json.dumps(temp_dict, ensure_ascii=False)
    # print("carbon_emissions: ", carbon_emissions)
    # print("carbon_per_money: ", carbon_per_money)
    # print("更新单台机床碳排放: ", machine_id)
    # print("数据：", j)
    publish_message(LOW_FREQ, j)


def UpdOEEDaily(time_interval: str, machine_id: int):
    """2-24 机床状态 - 设备分时有效运行率"""
    # TODO： target : dict{str(日期),dict{str(状态),float(数值)}}    current : dict{str(状态),list(数值列表)}
    temp_dict = {"task": str("update_machine_OEE_daily"), "time_interval": str(time_interval),
                 "machine_id": str(machine_id)}
    # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    start_time, end_time = __get_workday_time(time_interval)
    OEE_list = _update_machine_slice_daily(machine_id, start_time, end_time)
    if not OEE_list:
        return None
    OEE_final = {}
    for key, value in OEE_list.items():
        OEE_final[MACHINE_STATUS_INV[str(key)]] = value

    # # # print(OEE_final)
    try:
        temp_dict["OEE_daily"] = OEE_final
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["OEE_daily"] = {}
        j = json.dumps(temp_dict, ensure_ascii=False)
    # print(f"更新设备分时OEE: ", j)
    publish_message(LOW_FREQ, j)

    return temp_dict


def UpdProgTimes(time_interval: str):
    """2-25 更新所有机床累计运行任务数  车间大屏 - 运行任务"""
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    total_prog_number = 0
    # 只计算MACHINE_ID_LIST数组内的机床
    for i in range(len(MACHINE_ID_LIST)):
        machine_prog_rank = _update_machine_prog_rank(
            int(MACHINE_ID_LIST[i]),
            start_time,
            end_time,
        )

        if machine_prog_rank is None:
            return None

        prog_number, run_number = machine_prog_rank

        total_prog_number += prog_number

    temp_dict = {"task": str("update_all_prog_times"), "time_interval": str(time_interval)}
    try:
        temp_dict["times"] = str(total_prog_number)
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["times"] = 0
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


def UpdMachineUseRate(time_interval: str, machine_id: int):
    """2-26 车间大屏 - 左边的设备有效运行率"""

    # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    start_time, end_time = __get_workday_time(time_interval)
    oee_list = {}
    try:
        oee_list = _update_machine_OEE(machine_id=machine_id, start_time=start_time, end_time=end_time)
    except Exception as e:
        print(e)
        logger.error(f"车间大屏 - 左边的设备有效运行率出错!!: {e}")
    if not oee_list:
        return None
    # print(oee_list)

    idle = float(str(oee_list["IDLE"][1]).replace("%", "")) / 100
    not_connect = float(str(oee_list["NOT_CONNECT"][1]).replace("%", "")) / 100
    pausing = float(str(oee_list["PAUSING"][1]).replace("%", "")) / 100
    running = float(str(oee_list["RUNNING"][1]).replace("%", "")) / 100

    temp_dict = {
        "task": str("update_machine_use_rate"),
        "machine_id": str(machine_id),
        "machine_use_rate": {
            # 保留小数点后1位 更改为 保留小数点后2位
            "running": round(running + not_connect, 2),
            # "shutdown": round(idle + not_connect, 2),
            # "breakdown": 0,
            # TODO: 最新版 修改逻辑，待测试
            "shutdown": round(idle, 2),
            "breakdown": 0,
            "pausing": round(pausing, 2),
        },
    }
    try:
        temp_dict["time_interval"] = str(time_interval)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
    # print(f"设备有效运行率：  ", temp_dict)
    publish_message(LOW_FREQ, json.dumps(temp_dict, ensure_ascii=False))


def UpdMachineOEE(UUID: str, machine_id: int, time_interval: str):
    """
    3-98 点击机床（没点进入） - 显示的OEE
    进入机床 - 显示的OEE
    机床动态 - 设备总体有效运行率
    """

    temp_dict = {}
    temp_dict["task"] = str("ask_for_machine_OEE")
    temp_dict["UUID"] = str(UUID)
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_id"] = str(machine_id)
    # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    start_time, end_time = __get_workday_time(time_interval)
    status_list = ["running", "breakdown", "pausing", "shutdown"]
    dict_list = [0, 0, 0, 0]
    OEE_list = _update_machine_OEE(machine_id, start_time, end_time)

    if OEE_list is None:
        return None

    for j in range(len(status_list)):
        dict_list[j] = OEE_list[MACHINE_STATUS[status_list[j]]][0]
        # TODO: 添加 保留小数点后2位 操作
    # print(f"单个机床的OEE: ", dict_list)
    if sum(dict_list) != 0:
        per_list = [str(round(x / sum(dict_list), 2)) for x in dict_list]

        # 7-1 防止per_list列表总和小于1
        per_list_int = [float(x) for x in per_list]
        if sum(per_list_int) < 1:
            difference = 1 - sum(per_list_int)
            # 如果总和少于1，则将缺少的部分填充到running状态中，使其的总和保证 = 1
            per_list[0] = str(float(per_list[0]) + difference)

        # 防止per_list列表总和大于1
        if sum(per_list_int) > 1:
            difference = sum(per_list_int) - 1
            # 如果总和大于1，则将多余的部分从pausing状态中删除，使其的总和保证 = 1
            per_list[2] = str(float(per_list[2]) - difference)

        # 7-2 防止出现有些状态的百分比大于100，有些百分比小于0
        for per in per_list_int:
            if per > 1 or per < 0:
                per_list = ["0.7", "0.0", "0.2", "0.1"]
                break
    else:
        per_list = ["0.0", "0.0", "0.0", "0.0"]

    try:
        temp_dict["pie_list"] = [status_list, per_list]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        logger.error("时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一")
        temp_dict["pie_list"] = []
        j = json.dumps(temp_dict, ensure_ascii=False)
    print("更新单个机床OEE: ", j)
    publish_message(LOW_FREQ, j)

    return temp_dict


# FIXME 获取实时数据
def UpdMachine(UUID: str, machine_id: int):
    """
    3-99 更新机床静态数据
    走到机床前显示的静态数据
    点击机床后显示的静态数据
    机床动态 - 机床参数
    """
    # MACHINES_CONFIG = os.path.join(str(path_depend), MACHINE_CONFIG)
    # api_document = parse(get_conf_file("API_config.xml"))
    # api = api_document.getElementsByTagName("API")

    # machines_config = get_conf_file(MACHINE_CONFIG)
    # domTree = parse(machines_config)
    # rootNode = domTree.documentElement
    # machines = rootNode.getElementsByTagName("Machine")
    temp_dict = {}
    global OLD_DATA
    global TOOL
    # connector = RedisConnector()

    for i in machine:
        if i.getElementsByTagName("id")[0].childNodes[0].data == str(machine_id):
            machine_select = i
            static = machine_select.getElementsByTagName("Static")[0]
            basic = machine_select.getElementsByTagName("Basic")[0]
            # high_freq_element = machine_select.getElementsByTagName("HighFreq")[0]
            machine_name = static.getElementsByTagName("machine_name")[0].childNodes[0].data
            temp_dict = {}
            temp_dict["task"] = str("ask_for_machine")
            temp_dict["UUID"] = str(UUID)
            temp_dict["machine_id"] = str(machine_id)
            temp_dict["machine_type"] = str(
                static.getElementsByTagName("machine_type")[0].childNodes[0].data,
            )
            temp_dict["machine_name"] = str(
                static.getElementsByTagName("machine_name")[0].childNodes[0].data,
            )

            temp_dict["machine_merchant"] = str(
                static.getElementsByTagName("machine_merchant")[0].childNodes[0].data,
            )
            temp_dict["text_id"] = str(static.getElementsByTagName("text_id")[0].childNodes[0].data)
            temp_dict["power(kW)"] = str(
                static.getElementsByTagName("machine_power")[0].childNodes[0].data,
            )
            temp_dict["nc_system"] = str(
                static.getElementsByTagName("machine_nc")[0].childNodes[0].data,
            )

            # # 将判断条件从machine_name != "NHM6000" 修改成 如下:
            # if machine_name == "H6000" or machine_name == "H8000":
            #     # data = connector.get_data_from_single_machine(machine_index=str(machine_id))
            #     host = basic.getElementsByTagName("opc_host")[0].childNodes[0].data
            #     port = basic.getElementsByTagName("opc_port")[0].childNodes[0].data
            #     username = basic.getElementsByTagName("opc_username")[0].childNodes[0].data
            #     password = basic.getElementsByTagName("opc_password")[0].childNodes[0].data
            #
            #     # 实时数据
            #     name_node = "ns=2;s=/Channel/ProgramInfo/selectedWorkPProg"
            #     name_data = get_tool_compensation_to_opc(name_node, host, port, username, password)
            #     # print("+++/////////////////+++name_data", name_data)
            #     # 防止name_data为空获取不到运行程序名
            #     if name_data is None:
            #         name_data = OLD_DATA
            #     else:
            #         OLD_DATA = name_data
            #     running_program = reduce_program_name(
            #         str(name_data))
            #     # print("--------------///////////////running_program", running_program)
            #     workpiece_info = workpiece.get(running_program)
            #     #                 print("workpiece_info", workpiece_info)
            #     if workpiece_info is None:
            #         temp_dict["product"] = ""
            #         temp_dict["product_id"] = ""
            #     else:
            #         product = workpiece[running_program].get("product")
            #         pid = workpiece[running_program].get("product_id")
            #         # print("///////////product", product)
            #         # print("//////////pid", pid)
            #         if product is None:
            #             temp_dict["product"] = ""
            #         else:
            #             temp_dict["product"] = product
            #
            #         if pid is None:
            #             temp_dict["product_id"] = ""
            #         else:
            #             temp_dict["product_id"] = pid
            #
            #     # 运行程序
            #     temp_dict["running_program"] = running_program
            #     # 刀具号
            #     tool_node = "ns=2;s=/Channel/State/actTNumber"
            #     try:
            #         tool_data = get_tool_compensation_to_opc(tool_node, host, port, username, password)
            #         # print("tool_data", tool_data)
            #         if tool_data is None:
            #             temp_dict["tool"] = "暂无"
            #             # temp_dict["tool"] = str(tool_list[random.randint(0, 9)])
            #         else:
            #             temp_dict["tool"] = tool_data
            #             # rows = select_from_single_machine(
            #             #     machine_index=machine_id,
            #             #     table_name="tool_mapping",
            #             #     column_name=["tool_id"],
            #             #     where=f"tool_no = {tool_data}",
            #             # )
            #             # if rows:
            #             #     temp_dict["tool"] = rows[0][0]
            #     except:
            #         temp_dict["tool"] = "暂无"
            #         # temp_dict["tool"] = str(tool_list[random.randint(0, 9)])
            #     TOOL = {"tool": temp_dict["tool"]}
            #     # temp_dict["fault_code"] = "404"
            #     # temp_dict["fault_information"] = "机床未连接"
            #     # j = json.dumps(temp_dict, ensure_ascii=False)
            #     # publish_message(LOW_FREQ, j)
            #     # print("-----________________------发送redis成功了!!!!")
            # else:  # TODO: 通过redis获取product和product_id数据
            try:
                connector = RedisConnector()
                data = connector.get_data_from_single_machine(str(machine_id))
            except:
                print(f"》》》》》》》》》》》》》》》》》》》》》》》》》》{machine_name}的redis连接出错")
                return
            name_data = data['name']
            if name_data is None:
                name_data = OLD_DATA
            else:
                OLD_DATA = name_data
            running_program = reduce_program_name(
                str(name_data))
            temp_dict["running_program"] = running_program
            temp_dict["tool"] = data['tool']
            workpiece_info = workpiece.get(name_data)
            # print("workpiece_info", workpiece_info)
            if workpiece_info is None:
                temp_dict["product"] = ""
                temp_dict["product_id"] = ""
            else:
                product = workpiece[name_data].get("product")
                pid = workpiece[name_data].get("product_id")
                # print("product", product)
                # print("pid", pid)
                if product is None:
                    temp_dict["product"] = ""
                else:
                    temp_dict["product"] = product

                if pid is None:
                    temp_dict["product_id"] = ""
                else:
                    temp_dict["product_id"] = pid
            if temp_dict["running_program"] in WORKPIECE_FORWARD_BACKWARD:
                temp_dict["forward_backward"] = str(WORKPIECE_FORWARD_BACKWARD[temp_dict["running_program"]])
            else:
                temp_dict["forward_backward"] = "1"
            j = json.dumps(temp_dict, ensure_ascii=False)
            publish_message(LOW_FREQ, j)
            break
    return temp_dict


def UpdMachineToolLife(machine_id: int):
    res = []
    for m in machine:
        if m.getElementsByTagName("id")[0].childNodes[0].data == str(machine_id):
            results = select_from_single_machine(machine_id,
                                                 "tools as ts join tool_monitor as tm on ts.tool_area = tm.tool_area "
                                                 "AND ts.tool_no = tm.tool_no",
                                                 ["*"],
                                                 "(ts.tool_monitor = '2' AND tm.TC_MOP4 <= tm.TC_MOP3) OR ("
                                                 "ts.tool_monitor = '1' AND tm.TC_MOP2 <= tm.TC_MOP1) OR ("
                                                 "ts.tool_monitor = '3' AND tm.TC_MOP6 <= tm.TC_MOP5)")
            # print(results)
            # 需要保留的字段索引（排除指定的字段）
            # 排除：索引0（id）, 索引8和9（create_time和update_time，第一个表）,
            # 索引11和12（tool_area和tool_no，第二个表）, 索引23和24（create_time和update_time，第二个表）
            needed_indices = [1, 2, 3, 4, 5, 6, 7, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22]

            # 转换每个元组为键值对字典
            for result in results:
                # 只保留需要的字段
                filtered_result = tuple(result[needi] for needi in needed_indices)

                # 定义字段名（根据之前的输出推断）
                column_names = [
                    "tool_area", "tool_in_mag", "tool_inplace", "tool_no",
                    "tool_name", "sister_tool", "tool_monitor",
                    "duplo_no", "life_warning_value",
                    "remaining_life", "tool_num_warning_value", "remaining_tool_num", "set_life", "set_tool_num",
                    "wear_warning_value", "remaining_wear", "set_wear"
                ]

                # 创建键值对字典
                row_dict = {}
                for i, value in enumerate(filtered_result):
                    if i < len(column_names):
                        key = column_names[i]
                    else:
                        key = f"column_{i}"
                    row_dict[key] = value

                res.append(row_dict)
            break

    # 构造最终的JSON数据
    d = {"task": "update_machine_tool_life", "machine_id": str(machine_id), "life_span": res}
    print("刀具寿命：", d)
    json_data = json.dumps(d, ensure_ascii=False)
    publish_message(LOW_FREQ, json_data)


def UpdMachineOnlineOffline(machine_id: int, status: int):
    """
    点击触发
    机床动态 - 上线/离线按钮
    离线后不参与全部OEE的计算。不参与车间总览 - 设备运行状态的在线机床中，离线的机床算在离线机床数中。离线机床不参与车间大屏 - 运行任务中
    """
    # 要将machine_id的这台机床上线
    if status == 1:
        if str(machine_id) not in MACHINE_ID_LIST:
            MACHINE_ID_LIST.append(str(machine_id))
    # 要将machine_id的这台机床离线
    elif status == 0:
        if str(machine_id) in MACHINE_ID_LIST:
            MACHINE_ID_LIST.remove(str(machine_id))

    temp_dict = {"task": str("update_machine_online_offline")}
    m_list = MACHINE_ID_LIST.copy()
    temp_dict["machine_id_list"] = m_list
    print("更新机床上线/下线：", temp_dict)
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    # 如果刷新频率快，则离线后的逻辑不用在这个函数里写，因为更改完MACHINE_ID_LIST全局数组后，那些依赖于数组的任务再次执行时都会因为全局数组的更新而更新
    # temp_dict = {}
    # dict_list = [0, 0, 0, 0]
    # status_list = ["running", "breakdown", "pausing", "shutdown"]
    # per_list = []
    #
    # if __check_time_interval(time_interval=time_interval):
    #     # start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    #     start_time, end_time = __get_workday_time(time_interval)
    #
    #     # print(start_time, end_time)
    #
    #     # 只计算MACHINE_ID_LIST数组内机床的OEE总和
    #     for i in range(len(MACHINE_ID_LIST)):
    #         OEE_list = _update_machine_OEE(
    #             int(MACHINE_ID_LIST[i]),
    #             start_time,
    #             end_time,
    #         )
    #         # print("OEE_list: ", OEE_list)
    #         if OEE_list is None:
    #             return None
    #
    #         for j in range(len(status_list)):
    #             dict_list[j] += OEE_list[MACHINE_STATUS[status_list[j]]][0]
    #
    #     print("dict_list: ", dict_list)
    #
    #     per_list = [str(round(x / sum(dict_list), 2)) for x in dict_list]
    #
    #     # 7-1 防止per_list列表总和小于1
    #     per_list_int = [float(x) for x in per_list]
    #     if sum(per_list_int) < 1:
    #         difference = 1 - sum(per_list_int)
    #         # 如果总和少于1，则将缺少的部分填充到running状态中，使其的总和保证 = 1
    #         per_list[0] = str(float(per_list[0]) + difference)
    #
    #     # 防止per_list列表总和大于1
    #     if sum(per_list_int) > 1:
    #         difference = sum(per_list_int) - 1
    #         # 如果总和大于1，则将多余的部分从pausing状态中删除，使其的总和保证 = 1
    #         per_list[2] = str(float(per_list[2]) - difference)
    #
    #     # 7-2 防止出现有些状态的百分比大于100，有些百分比小于0
    #     for per in per_list:
    #         if float(per) > 1 or float(per) < 0:
    #             per_list = ["0.8", "0.0", "0.2", "0.0"]
    #             break
    #
    # temp_dict["task"] = str("update_machine_online_offline")
    # temp_dict["time_interval"] = str(time_interval)
    # if sum(dict_list) != 0:
    #     temp_dict["pie_list"] = [status_list, per_list]
    #     j = json.dumps(temp_dict, ensure_ascii=False)
    # else:
    #     temp_dict["pie_list"] = "时间间隔不正确, 请保证时间间隔是day-4hour, week-1day, month-5day之一"
    #     j = json.dumps(temp_dict, ensure_ascii=False)
    # print("更新上下线后的机床OEE：", j)
    # publish_message(LOW_FREQ, j)
