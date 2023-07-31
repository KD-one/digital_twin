from __future__ import unicode_literals

import datetime
import json
import os
import random
import time
from math import floor
from uuid import uuid4
from xml.dom.minidom import parse

import numpy as np
import pandas as pd
from lib.Config.config import LOW_FREQ, get_conf_file
from lib.Interface.mysqlConnector import select_from_signle_machine
from lib.Interface.redis_api import publish_message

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

FILE = get_conf_file("backend.xlsx")

### 建立mock表
machine_list = ["NB251", "NB252", "STC600", "STC601", "LX051", "NB251", "NB252", "STC600", "STC601", "LX051"]
machine_type_list = ["五轴加工中心", "车铣复合中心", "车床", "磨床", "钻削中心", "龙门式车床"]
machine_status = ["running", "shutdown", "breakdown", "pausing"]
tool_list = ["12", "34", "67", "15", "10", "76", "59", "23", "61", "316"]
programm_list = [
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_DWED_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2DWEDW2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEDWEP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_264WEDW2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2EDWK2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZADWEDEW_R_X_MPF",
    "/_N_WWDEDWS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z1WDE_2643K2_02H_ZAZK_R_X_MPF",
]
time_interval = ["day-2hour", "week-1day", "month-3day"]
MACHINE_STATUS = {"running": "RUNNING", "shutdown": "IDLE", "breakdown": "NOT_CONNECT", "pausing": "PAUSING"}
MACHINE_STATUS_INV = {"RUNNING": "running", "IDLE": "shutdown", "NOT_CONNECT": "breakdown", "PAUSING": "pausing"}
machine_basic_information = {
    "主轴接口": 3,
    "支持轴数": 4,
    "数控系统": "Simens840D",
    "主轴最大转速": 8000,
    "额定功率": 40,
    "入厂时间": "2022-05-01",
}
machine_constraints = {
    "最大工件直径": 1290,
    "最大工件高度": 1200,
    "最大工件重量": 1400,
}
machine_tool_magazine = {
    "刀库类型": "ATC 刀库",
    "刀库容量": 100,
    "刀位允许直径": 112,
    "刀位最大承重": 35,
    "刀位允许长度": 600,
}
machine_cool = {
    "支持冷却类型": "外冷/内冷",
    "支持冷却液类型": "5%乳化液",
    "内冷却压力": 50,
}
machine_precision = {
    "定位精度": 0.006,
    "重复定位精度": 0.0024,
    "反向差值": 0.002,
    "回转定位精度": 7,
    "回转重复定位精度": 5,
}
machine_power = {
    "主轴功率曲线": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [4000, 4000, 4000, 5000, 6000, 10000, 10000, 15000, 20000]],
}
machine_torque = {
    "主轴扭矩曲线": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [10000, 10000, 10000, 15000, 10000, 10000, 10000, 15000, 20000]],
}
machine_health = {
    "机床体检评分": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [100, 100, 100, 100, 100, 100, 100, 100, 100]],
}
### 默认图形库
pie_list = [
    ["0.1", "0.2", "0.4", "0.1"],
    ["0.2", "0.4", "0.3", "0.1"],
    ["0.2", "0.5", "0.2", "0.1"],
    ["0.3", "0.4", "0.2", "0.1"],
    ["0.2", "0.7", "0.0", "0.1"],
]
finish_list = [
    ["43", "32", "21"],
    ["646", "544", "124"],
    ["44", "1", "0"],
    ["65", "55", "3"],
    ["21", "3", "1"],
]
finish_rate_list = [
    ["0.7", "0.5", "0.5"],
    ["0.6", "0.4", "0.2"],
    ["0.9", "0.5", "0.3"],
    ["0.9", "0.4", "0.3"],
    ["0.8", "0.7", "0.1"],
]
list_seven = [
    ["200.0", "100,0", "200,0", "343.0", "250.0", "112.0", "234.9"],
    ["230.0", "400,0", "240,0", "321.0", "243.0", "156.0", "454.9"],
    ["243.0", "123,0", "780,0", "398.0", "240.0", "113.0", "124.9"],
    ["420.0", "130,0", "300,0", "300.0", "980.0", "123.0", "254.9"],
    ["670.0", "300,0", "500,0", "300.0", "230.0", "145.0", "124.9"],
]
product_list = ["机匣", "细长轴", "轴承外圈"]
product_id = ["WX15736372", "STE78382782", "OIU-9032390"]
product_id_list = ["091123", "324242", "324423"]


def __check_time_interval(time_interval: str) -> bool:
    if time_interval == "day-4hour" or time_interval == "week-1day" or time_interval == "month-5day" or time_interval == "season-30d":
        return True
    else:
        return False


def __get_machine_num() -> int:
    # MACHINES_CONFIG = os.path.join(str(path_depend), "machine_config.xml")
    machines_config = get_conf_file("machine_config.xml")
    domTree = parse(machines_config)
    rootNode = domTree.documentElement
    machine = rootNode.getElementsByTagName("Machine")
    machine_num = len(machine)

    return machine_num


def __get_machine_id_list() -> list:
    # MACHINES_CONFIG = os.path.join(str(path_depend), "machine_config.xml")
    machines_config = get_conf_file("machine_config.xml")
    domTree = parse(machines_config)
    rootNode = domTree.documentElement
    machine = rootNode.getElementsByTagName("Machine")
    machine_num = len(machine)

    machine_id_list = []
    for i in machine:
        machine_id = i.getElementsByTagName("id")[0].childNodes[0].data
        machine_id_list.append(machine_id)

    return machine_id_list


def __get_machine_name_list() -> list:
    # MACHINES_CONFIG = os.path.join(str(path_depend), "machine_config.xml")
    machines_config = get_conf_file("machine_config.xml")
    domTree = parse(machines_config)
    rootNode = domTree.documentElement
    machine = rootNode.getElementsByTagName("Machine")
    machine_num = len(machine)

    machine_name_list = []
    for i in machine:
        static = i.getElementsByTagName("Static")[0]
        machine_name = static.getElementsByTagName("machine_name")[0].childNodes[0].data
        machine_name_list.append(machine_name)

    return machine_name_list


def __gen_datetime_interval(time_interval: str) -> tuple:
    end_time = datetime.datetime.now()
    if time_interval == "day-4hour":
        start_time = end_time - datetime.timedelta(days=1)
    elif time_interval == "week-1day":
        start_time = end_time - datetime.timedelta(days=7)
    elif time_interval == "month-5day":
        start_time = end_time - datetime.timedelta(days=30)
    elif time_interval == "season-30d":
        start_time = end_time - datetime.timedelta(days=90)

    start_time = time.mktime(start_time.timetuple())
    start_time = datetime.datetime.fromtimestamp(floor(start_time / 3600) * 3600)

    return (start_time, end_time)


def __select_log_from_machine(machine_id: int, start_time: datetime, end_time: datetime) -> pd.DataFrame:
    where_condition_1 = "time>='%s' and time<='%s'" % (start_time, end_time)
    log_id = select_from_signle_machine(machine_index=machine_id, table_name="log", column_name=["id"], where=where_condition_1)
    # 获取第一条数据
    # BUG 没有处理数据为空的情况
    if log_id == []:
        # 符合时间要求的数据为空自动生成两行start_time,end_time
        log_data = pd.DataFrame(np.empty((2, 3)), columns=["id", "timestamp", "status"])
        log_data.iloc[0, :] = [str(0), start_time.strftime("%Y-%m-%d %H:%M:%S"), MACHINE_STATUS["breakdown"]]
        log_data.iloc[1, :] = [str(1), end_time.strftime("%Y-%m-%d %H:%M:%S"), MACHINE_STATUS["breakdown"]]

    elif log_id[0][0] != 1:
        # 符合时间要求的数据不为空，且第一行不是数据库的第一行，则向前多取一行，时间改为start_time，最后一行改为 NOT_CONNECT, 再插入时间为end_time,状态为NOT_CONNECT
        where_condition_2 = "id>='%s' and id<='%s'" % (log_id[0][0] - 1, log_id[len(log_id) - 1][0])
        log_data = pd.DataFrame(select_from_signle_machine(machine_index=machine_id, table_name="log", column_name=["id", "time", "status"], where=where_condition_2))
        log_data.columns = ["id", "timestamp", "status"]
        log_data.iloc[0, 1] = start_time.strftime("%Y-%m-%d %H:%M:%S")
        log_data.iloc[-1, 2] = MACHINE_STATUS["breakdown"]
        # 待插入数据
        d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
        d1.iloc[0, :] = [0, end_time.strftime("%Y-%m-%d %H:%M:%S"), MACHINE_STATUS["breakdown"]]
        log_data = pd.concat([log_data, d1]).copy()

    else:
        # 符合时间要求的数据不为空，但第一行为数据库的第一行，取出数据后在第一行位置插入一行，时间改为start_time，状态为NOT_CONNECT，最后一行改为 NOT_CONNECT, 再插入时间为end_time,状态为NOT_CONNECT
        where_condition_2 = "id>='%s' and id<='%s'" % (log_id[0][0], log_id[len(log_id) - 1][0])
        log_data = pd.DataFrame(select_from_signle_machine(machine_index=machine_id, table_name="log", column_name=["id", "time", "status"], where=where_condition_2))
        log_data.columns = ["id", "timestamp", "status"]
        # 待插入数据
        d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
        d1.iloc[0, :] = [0, start_time.strftime("%Y-%m-%d %H:%M:%S"), MACHINE_STATUS["breakdown"]]
        log_data = pd.concat([d1, log_data]).copy()
        log_data.iloc[-1, 2] = MACHINE_STATUS["breakdown"]
        # 待插入数据
        d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
        d1.iloc[0, :] = [0, end_time.strftime("%Y-%m-%d %H:%M:%S"), MACHINE_STATUS["breakdown"]]
        log_data = pd.concat([log_data, d1]).copy()

    log_data["timestamp"] = log_data["timestamp"].apply(lambda x: datetime.datetime.fromisoformat(x))
    return log_data


def __select_status_from_machine(machine_id: int, start_time: datetime, end_time: datetime) -> str:
    status = select_from_signle_machine(machine_index=machine_id, table_name="log ORDER BY id DESC LIMIT 1", column_name=["status"])

    return str(status[0])


def __select_top_log_from_machine(machine_id: int, start_time: datetime, end_time: datetime) -> tuple:
    where_condition = "start_time>='%s' and start_time<='%s'" % (start_time, end_time)
    log_id = select_from_signle_machine(machine_index=machine_id, table_name="program", column_name=["id"], where=where_condition)

    if log_id == []:
        # 符合要求的数据为空
        return str(0), None
    else:
        # 存在时间区间内的数据
        where_condition = "id>='%s' and id<='%s'" % (log_id[0][0], log_id[len(log_id) - 1][0])
        log_data = pd.DataFrame(select_from_signle_machine(machine_index=machine_id, table_name="program", column_name=["name", "start_time", "end_time", "run_time"], where=where_condition))
        log_data.columns = ["program_name", "start_time", "end_time", "run_time"]
        # log_data['start_time'] = log_data['start_time'].apply(lambda x: datetime.datetime.fromisoformat(x))
        # log_data['end_time'] = log_data['end_time'].apply(lambda x: datetime.datetime.fromisoformat(x))
    return str(1), log_data


def __select_pro_from_machine(machine_id: int, start_time: datetime.datetime, end_time: datetime.datetime) -> pd.DataFrame:
    # 根据开始结束时间筛选符合条件的program表id,name列
    start_time = start_time
    end_time = end_time
    where_condition_3 = "start_time>='%s' and start_time<='%s'" % (start_time, end_time)
    log_id = select_from_signle_machine(machine_index=machine_id, table_name="program", column_name=["id"], where=where_condition_3)
    if log_id == []:
        program_data = pd.DataFrame(np.empty((1, 2)), columns=["id", "name"])
        program_data.iloc[0, :] = [1, "nothing"]
    else:
        where_condition_4 = "id>='%s' and id<='%s'" % (log_id[0][0], log_id[len(log_id) - 1][0])
        program_data = pd.DataFrame(select_from_signle_machine(machine_index=machine_id, table_name="program", column_name=["id", "name"], where=where_condition_4))
    program_data.columns = ["id", "name"]

    return program_data


def __select_tool_from_machine(machine_id: int, start_time: datetime.datetime, end_time: datetime.datetime) -> pd.DataFrame:
    # 根据开始结束时间筛选符合条件的program表id,name列
    start_time = start_time
    end_time = end_time
    where_condition_3 = "tool_start_time>='%s' and tool_start_time<='%s'" % (start_time, end_time)
    log_id = select_from_signle_machine(machine_index=machine_id, table_name="tool", column_name=["id"], where=where_condition_3)
    if log_id == []:
        tool_data = pd.DataFrame(np.empty((1, 2)), columns=["id", "name"])
        tool_data.iloc[0, :] = [1, "nothing"]
    else:
        where_condition_4 = "id>='%s' and id<='%s'" % (log_id[0][0], log_id[len(log_id) - 1][0])
        tool_data = pd.DataFrame(select_from_signle_machine(machine_index=machine_id, table_name="tool", column_name=["id", "number"], where=where_condition_4))
    tool_data.columns = ["id", "name"]

    return tool_data


def __log_count_runtime(log_runtime: pd.DataFrame) -> dict:
    # 统计log中四种状态RUNNING,IDLE,PAUSING,NOT_CONNECT所占时长和百分比
    # 统计runtime
    log_runtime["runtime"] = log_runtime.timestamp.diff()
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

    runtime = [*map(lambda x: x / np.timedelta64(1, "h"), runtime)]
    all_time_1 = all_time / np.timedelta64(1, "h")

    # 计算百分比
    per = []
    for i in range(len(runtime)):
        per.append((runtime[i] / all_time_1) * 100)

    d = {
        status[0]: [float("%.1f" % (runtime[0])), ("%.1f" % per[0]) + "%"],
        status[1]: [float("%.1f" % (runtime[1])), ("%.1f" % per[1]) + "%"],
        status[2]: [float("%.1f" % (runtime[2])), ("%.1f" % per[2]) + "%"],
        status[3]: [abs(float("%.1f" % (all_time_1 - runtime[0] - runtime[1] - runtime[2]))), ("%.1f" % abs(100 - per[0] - per[1] - per[2])) + "%"],
    }

    return d


def __log_count_slice(log_df: pd.DataFrame, standar_range: str) -> dict:
    # 统计log切片中三种状态RUNNING,IDLE,PAUSING所占时长
    # 统计runtime
    s_range = standar_range
    log_runtime = log_df
    log_runtime["runtime"] = log_runtime.timestamp.diff()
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
    d = {status[0]: runtime_new[0], status[1]: runtime_new[1], status[2]: runtime_new[2], status[3]: runtime_new[3]}
    return d


def __log_aggre_slice(log_df: pd.DataFrame, standar_range: str) -> list:
    # 统计log切片中三种状态RUNNING,IDLE,PAUSING所占时长
    # 统计runtime
    s_range = standar_range
    log_runtime = log_df
    log_runtime["runtime"] = log_runtime.timestamp.diff()
    log_runtime["runtime_1"] = log_runtime["runtime"].shift(-1)
    log_runtime_1 = log_runtime.drop(columns="runtime")
    log_runtime_2 = log_runtime_1.dropna()
    log_runtime_3 = log_runtime_2.drop(index=log_runtime_2[log_runtime_2["runtime_1"] == pd.to_timedelta("0 days 00:00:00")].index)

    status = list(log_runtime_3["status"])
    runtime = list(log_runtime_3["runtime_1"])
    runtime = [*map(lambda x: x / np.timedelta64(1, s_range), runtime)]

    slice_list = []
    for i in range(len(status)):
        slice_list.append([status[i], runtime[i]])
    return slice_list


def __pro_count_all(pro_df: pd.DataFrame) -> tuple:
    # 统计program中程序总数量和运行次数前五名的程序名

    pro_data = pro_df
    # 统计程序总数量
    if pro_data.iloc[0, 1] == "nothing":
        pro_nummber = 0
        pro_names = [""]
        runtimes = [0]
    else:
        pro_nummber = pro_data.shape[0]

        # 统计运行次数前五名的程序名
        df = pro_data["name"].value_counts()

        len_pro = min(5, len(df))
        pro_names = list(df.index)[:len_pro]
        # 截取程序名后半段
        # for i in range(len(pro_names)):
        # pro_names[i] = pro_names[i].split("/_N_",-1)[-1]

        runtimes = list(df.values)[:len_pro]
        for i in range(len(runtimes)):
            runtimes[i] = int(runtimes[i])

    # 组装成dict
    nrs = zip(pro_names, runtimes)
    names_times = dict((pro_name, run_time) for pro_name, run_time in nrs)
    return pro_nummber, names_times


def __pro_count_number(pro_df: pd.DataFrame) -> int:
    # 统计program中程序总数量作为本日产量

    pro_data = pro_df
    # 统计程序总数量
    if pro_data.iloc[0, 1] == "nothing":
        pro_nummber = 0
        pro_names = [""]
        runtimes = [0]
    else:
        pro_nummber = pro_data.shape[0]

    return pro_nummber


def __gen_slice(data_OEE: pd.DataFrame) -> tuple:
    """
    1、 1h间隔：12-20hours
    2、 4h间隔：20-72hours
    3、 12h间隔：3-6days
    4、 1d间隔：6-25days
    5、 5d间隔：26-60days
    6、 30d间隔：61-900days
    """
    period = data_OEE.iloc[-1, 1] - data_OEE.iloc[0, 1]
    standard = []
    standard.append(pd.to_timedelta("0 days 1:00:00"))
    standard.append(pd.to_timedelta("0 days 4:00:00"))
    standard.append(pd.to_timedelta("0 days 12:00:00"))
    standard.append(pd.to_timedelta("1 days 00:00:00"))
    standard.append(pd.to_timedelta("5 days 00:00:00"))
    standard.append(pd.to_timedelta("30 days 00:00:00"))
    period_max = []
    period_max.append(pd.to_timedelta("0 days 20:00:00"))
    period_max.append(pd.to_timedelta("3 days 00:00:00"))
    period_max.append(pd.to_timedelta("6 days 00:00:00"))
    period_max.append(pd.to_timedelta("25 days 00:00:00"))
    period_max.append(pd.to_timedelta("60 days 00:00:00"))
    period_max.append(pd.to_timedelta("900 days 00:00:00"))
    r = {standard[0]: "m", standard[1]: "m", standard[2]: "m", standard[3]: "h", standard[4]: "h", standard[5]: "h"}
    interval = pd.to_timedelta("30 days 00:00:00")
    for i in range(len(period_max)):
        if period <= period_max[i]:
            interval = standard[i]
            break
    standard_range = r[interval]

    dfs = []
    num = floor(period / interval)
    for i in range(num):
        pro_time = data_OEE.iloc[0, 1] + interval
        for j in range(data_OEE.shape[0] - 1):
            if pro_time >= data_OEE.iloc[j, 1] and pro_time <= data_OEE.iloc[j + 1, 1]:
                # 待插入行索引
                row_n = j + 1
                # 待插入数据
                d1 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
                d1.iloc[0, :] = [int(data_OEE.iloc[j, 0]) + 1, pro_time, data_OEE.iloc[j, 2]]
                d2 = pd.DataFrame(np.empty((1, 3)), columns=["id", "timestamp", "status"])
                d2.iloc[0, :] = [int(data_OEE.iloc[j + 1, 0]) - 1, pro_time, data_OEE.iloc[j, 2]]
                # 拆分
                pd_arr1 = data_OEE.iloc[:row_n]
                pd_arr2 = data_OEE.iloc[row_n:]
                # 参数：添加数据，是否无视行索引
                pd_arr = pd.concat([pd_arr1, d1]).copy()
                data_OEE = pd.concat([d2, pd_arr2]).copy()
                dfs.append(pd_arr)
                break
    return (dfs, interval, standard_range)


def __gen_period(start_time: datetime.datetime, end_time: datetime.datetime, inter: pd.Timedelta) -> list:
    # 根据开始时间，结束时间，时间间隔生成横坐标

    start_time = start_time
    end_time = end_time
    inter = inter

    zero = pd.to_timedelta(0)
    period = end_time - start_time
    num = int(period / inter)
    if (period % inter) == zero:
        num = num - 1

    p = []
    t = start_time
    for i in range(num + 1):
        s = datetime.datetime.strftime(t, "%Y-%m-%d %H") + "时"
        t = t + inter
        p.append(s)

    return p


def __gen_interval(length: int) -> int:
    len = length
    if len <= 6:
        l = 0
    else:
        if len <= 12:
            l = 2
        else:
            l = 5
    return l


def _update_machine_OEE(machine_id: int, start_time: datetime, end_time: datetime) -> dict:
    # 1. 筛选符合条件的 log 记录
    data_log = __select_log_from_machine(machine_id=machine_id, start_time=start_time, end_time=end_time)

    # 1.2 runtime，统计所有时间的四种状态的时长和百分比
    data_log_runtime = data_log.copy()
    runtime = __log_count_runtime(data_log_runtime)

    return runtime


def _update_machine_slice(machine_id: int, start_time: datetime, end_time: datetime) -> list:
    # 1. 筛选符合条件的 log 记录
    data_log = __select_log_from_machine(machine_id=machine_id, start_time=start_time, end_time=end_time)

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


def _update_machine_slice_daily(machine_id: int, start_time: datetime, end_time: datetime) -> list:
    # 1. 筛选符合条件的 log 记录
    data_log = __select_log_from_machine(machine_id=machine_id, start_time=start_time, end_time=end_time)

    # 1.3 统计切片数据
    data_log_slice = data_log.copy()
    series = {"RUNNING": [], "IDLE": [], "PAUSING": [], "NOT_CONNECT": []}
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


def _update_machine_prog_rank(machine_id: int, start_time: datetime, end_time: datetime) -> tuple:
    ## 2 program表统计：
    # 2.1 根据开始结束时间筛选符合条件的program表id,name列
    program_data = __select_pro_from_machine(machine_id, start_time, end_time)

    # 2.2 统计时间内程序数量和运行次数前五名的程序名
    pro_nummber, run_nummber = __pro_count_all(program_data)

    return pro_nummber, run_nummber


def _update_machine_tool_rank(machine_id: int, start_time: datetime, end_time: datetime) -> tuple:
    ## 2 program表统计：
    # 2.1 根据开始结束时间筛选符合条件的tool表id,name列
    tool_data = __select_tool_from_machine(machine_id, start_time, end_time)

    # 2.2 统计时间内程序数量和运行次数前五名的程序名
    tool_times, tool_nummber = __pro_count_all(tool_data)

    return tool_nummber


def _update_machine_finish_number(machine_id: int, start_time: datetime, end_time: datetime) -> int:
    ###
    programm_data = __select_pro_from_machine(machine_id, start_time, end_time)
    # print(programm_data)
    finish_number = __pro_count_number(programm_data)

    return finish_number


# 2-1 更新所有机床的OEE
def UpdAllOEE(time_interval: str) -> None:
    temp_dict = {}
    if __check_time_interval(time_interval=time_interval):
        machine_num = __get_machine_num()
        machine_id_list = __get_machine_id_list()
        status_list = ["running", "shutdown", "breakdown", "pausing"]
        dict_list = [0, 0, 0, 0]
        start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
        for i in range(machine_num):
            OEE_list = _update_machine_OEE(str(machine_id_list[i]), start_time, end_time)
            for j in range(len(status_list)):
                dict_list[j] += OEE_list[MACHINE_STATUS[status_list[j]]][0]
        per_list = [str(x / sum(dict_list)) for x in dict_list]

    temp_dict["task"] = str("update_all_OEE")
    temp_dict["time_interval"] = str(time_interval)
    if sum(dict_list) != 0:
        temp_dict["pie_list"] = [status_list, per_list]
        j = json.dumps(temp_dict, ensure_ascii=False)
    else:
        temp_dict["pie_list"] = "时间间隔不正确, 请保证时间间隔是day-4hour, week-1day, month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return per_list


# 2-2 更新所有机床完成件数
def UpdFinish(time_interval: str) -> None:
    temp_dict = {}
    if __check_time_interval(time_interval=time_interval):
        prog_list = []
        machine_list = []
        machine_num = __get_machine_num()
        machine_id_list = __get_machine_id_list()
        machine_name_list = __get_machine_name_list()
        for i in range(machine_num):
            start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
            run_number = _update_machine_finish_number(machine_id_list[i], start_time, end_time)
            # print(run_number)
            machine_name = machine_name_list[i]
            prog_list.append(run_number)
            machine_list.append(machine_name)

    temp_dict["task"] = str("update_finish")
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["finish_list"] = [machine_list, prog_list]
    # # # print([machine_list, prog_list])
    j = json.dumps(temp_dict, ensure_ascii=False)

    publish_message(LOW_FREQ, j)


# 2-3 更新所有机床完成率，暂时没有数据
def UpdFinishRate(time_interval: str) -> None:
    temp_dict = {}
    if __check_time_interval(time_interval=time_interval):
        prog_list = []
        machine_list = []
        machine_num = __get_machine_num()
        machine_id_list = __get_machine_id_list()
        machine_name_list = __get_machine_name_list()
        for i in range(machine_num):
            start_time, end_time = __gen_datetime_interval(time_interval=time_interval)

            # 需要新增个接口
            run_number = _update_machine_finish_number(machine_id_list[i], start_time, end_time)
            machine_name = machine_name_list[i]
            prog_list.append(0.99)
            machine_list.append(machine_name)

    temp_dict["task"] = str("update_finish_rate")
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["finish_rate_list"] = [machine_list, prog_list]
    # # # print([machine_list, prog_list])
    j = json.dumps(temp_dict, ensure_ascii=False)

    publish_message(LOW_FREQ, j)


# 2-4 更新产线情况，需要调用各个机床Redis，暂时数据不全， 设备运行总指标
def UpdWholeIndex(time_interval: str) -> None:
    # dice = random.randint(0,1)
    # equip_index = [{"day-4hour":[['running', 'shutdown', 'breakdown', 'pausing'],  ['10', '20', '5', '5']],
    #         "week-1day":[['running', 'shutdown', 'breakdown', 'pausing'],  ['100', '200', '50', '50']],
    #         "month-5day":[['running', 'shutdown', 'breakdown', 'pausing'],  ['1000', '2000', '500', '500']],
    #         },
    #         {"day-4hour":[['running', 'shutdown', 'breakdown', 'pausing'],  ['25', '16', '3', '2']],
    #         "week-1day":[['running', 'shutdown', 'breakdown', 'pausing'],  ['229', '169', '32', '26']],
    #         "month-5day":[['running', 'shutdown', 'breakdown', 'pausing'],  ['596', '369', '58', '11']],
    #         }]
    # product = [{
    #     "day-4hour":'10',
    #     "week-1day":'100',
    #     "month-5day":'1000',
    # },
    # {
    #     "day-4hour":'85',
    #     "week-1day":'129',
    #     "month-5day":'2369',
    # }]
    # product_rate = [{
    #     "day-4hour":'0.48',
    #     "week-1day":'0.98',
    #     "month-5day":'0.67',
    # },
    # {
    #     "day-4hour":'0.59',
    #     "week-1day":'0.23',
    #     "month-5day":'0.98',
    # }]
    temp_dict = {}
    temp_dict["task"] = str("update_whole_index")

    status_index = ["running", "shutdown", "breakdown", "pausing"]
    machine_status_num = [0, 0, 0, 0]

    if __check_time_interval(time_interval=time_interval):
        prog_list = []
        machine_num = __get_machine_num()
        machine_id_list = __get_machine_id_list()
        for i in range(machine_num):
            start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
            machine_status = __select_status_from_machine(machine_id_list[i], start_time, end_time)
            machine_status = machine_status.replace("(", "")
            machine_status = machine_status.replace(")", "")
            machine_status = machine_status.replace("[", "")
            machine_status = machine_status.replace("]", "")
            machine_status = machine_status.replace("'", "")
            machine_status = machine_status.replace('"', "")
            machine_status = machine_status.replace(",", "")

            index = status_index.index(MACHINE_STATUS_INV[machine_status])
            machine_status_num[index] = machine_status_num[index] + 1
            run_number = _update_machine_finish_number(machine_id_list[i], start_time, end_time)
            prog_list.append(run_number)

    temp_dict["time_interval"] = str(time_interval)
    temp_dict["equip_index"] = [status_index, machine_status_num]

    # # # print([status_index, machine_status_num])
    temp_dict["product"] = sum(prog_list)
    temp_dict["product_rate"] = 0.99
    j = json.dumps(temp_dict, ensure_ascii=False)

    publish_message(LOW_FREQ, j)


# 2-5 更新环境，数据不全
def UpdEnv(time_interval: str) -> None:
    dice = random.randint(0, 1)
    carbon_emissions = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["125.3", "563.3", "85.3", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "223.6", "365.3", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "36.9", "200.0", "343.0", "169.3", "112.0"],
        },
    ]
    carbon_per_money = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["589.3", "100.0", "36.9", "343.0", "59.4", "112.0", "100.0"],
            "month-5day": ["200.0", "639.3", "200.0", "269.3", "250.0", "112.0"],
        },
    ]
    humidity = [
        {
            "day-4hour": ["0.98", "0.25", "0.68", "0.67", "0.97", "0.39"],
            "week-1day": ["0.36", "0.37", "0.47", "0.59", "0.37", "0.76", "0.71"],
            "month-5day": ["0.75", "0.39", "0.73", "0.37", "0.74", "0.98"],
        },
        {
            "day-4hour": ["0.14", "0.678", "0.68", "0.67", "0.74", "0.39"],
            "week-1day": ["0.36", "0.07", "0.47", "0.59", "0.59", "0.76", "0.04"],
            "month-5day": ["0.75", "0.39", "0.78", "0.96", "0.74", "0.98"],
        },
    ]
    temperature = [
        {
            "day-4hour": ["23.9", "32.7", "12.6", "14.7", "22.9", "10.8"],
            "week-1day": ["23.9", "16.9", "29.0", "33.0", "20.0", "11.0", "10.0"],
            "month-5day": ["20.0", "10.0", "20.0", "33.0", "20.0", "12.0"],
        },
        {
            "day-4hour": ["43.9", "32.7", "32.6", "14.7", "22.9", "10.8"],
            "week-1day": ["23.9", "16.9", "19.0", "33.0", "23.0", "11.0", "16.0"],
            "month-5day": ["20.0", "10.0", "29.0", "38.0", "21.0", "12.0"],
        },
    ]
    Electricity_consumption = [
        {
            "day-4hour": [["243.0", "123.0", "780.0", "398.0", "240.0", "113.0"], ["670.0", "300.6", "500.0", "300.0", "230.0", "145.0"]],
            "week-1day": [["243.0", "123.0", "780.0", "398.0", "240.0", "113.0", "124.9"], ["670.0", "300.0", "500.0", "300.0", "230.0", "145.0", "124.9"]],
            "month-5day": [["243.0", "123.0", "780.0", "398.0", "240.0", "113.0"], ["670.0", "300.0", "500.0", "300.0", "230.0", "145.0"]],
        },
        {
            "day-4hour": [["234.0", "123.0", "780.0", "278.0", "240.0", "563.0"], ["567.0", "300.6", "345.0", "279.0", "230.0", "89.0"]],
            "week-1day": [["243.0", "123.0", "780.0", "398.63", "240.0", "113.67", "124.9"], ["346.0", "300.0", "500.0", "764.0", "230.0", "145.0", "124.9"]],
            "month-5day": [["243.0", "123.0", "349.0", "398.0", "167.0", "196.0"], ["670.0", "300.0", "279.0", "300.0", "368.0", "198.0"]],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_env")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["carbon_emissions"] = carbon_emissions[dice][time_interval]
        temp_dict["carbon_per_money"] = carbon_per_money[dice][time_interval]
        temp_dict["humidity"] = humidity[dice][time_interval]
        temp_dict["temperature"] = temperature[dice][time_interval]
        temp_dict["Electricity consumption"] = Electricity_consumption[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["carbon_emissions"] = "时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-6 更新产品，数据不全
def UpdProduct(time_interval: str) -> None:
    product = {
        "day-4hour": "轴承外圈",
        "week-1day": "细长轴",
        "month-5day": "机匣",
    }
    product_id = {
        "day-4hour": "128732",
        "week-1day": "928392",
        "month-5day": "0237473",
    }
    product_finish_number = {
        "day-4hour": "65",
        "week-1day": "44",
        "month-5day": "63",
    }
    product_good_rate = {
        "day-4hour": "0.266",
        "week-1day": "0.89",
        "month-5day": "0.98",
    }
    temp_dict = {}
    temp_dict["task"] = str("update_product")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["product"] = product[time_interval]
        temp_dict["product_id"] = product_id[time_interval]
        temp_dict["product_finish_number"] = product_finish_number[time_interval]
        temp_dict["product_good_rate"] = product_good_rate[time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["product"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-10 更新程序排行
def UpdProgRank(time_interval: str, machine_id: int) -> None:
    temp_dict = {}
    if __check_time_interval(time_interval=time_interval):
        start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
        prog_number, run_number = _update_machine_prog_rank(machine_id, start_time, end_time)
        prog_list = []
        run_time_list = []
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
        temp_dict["programm_rank"] = "该时间段内没有运行过程序!"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


# 2-11
def UpdToolRank(time_interval: str, machine_id: int) -> None:
    temp_dict = {}
    if __check_time_interval(time_interval=time_interval):
        start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
        run_number = _update_machine_tool_rank(machine_id, start_time, end_time)
        prog_list = []
        run_time_list = []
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
        temp_dict["tool_rank"] = "该时间段内没有使用过刀具!"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


# 2-15 更新车间日志
def UpdLog(time_interval: str) -> None:
    machine_num = __get_machine_num()
    machine_id_list = __get_machine_id_list()
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    log = None
    log_dict = {}
    for i in range(machine_num):
        flag, log_data = __select_top_log_from_machine(str(machine_id_list[i]), start_time, end_time)
        if flag == str(1):
            log = pd.concat([log, log_data]).copy()
    try:
        log_dict = log.to_dict(orient="records")
    except:
        pass

    temp_dict = {}
    temp_dict["task"] = str("update_workshop_log")
    temp_dict["time_interval"] = time_interval
    temp_dict["log"] = log_dict

    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


# 2-13 更新单台机床切片
def UpdSlice(time_interval: str, machine_id: int) -> None:
    machine_name_list = __get_machine_name_list()
    machine_id_list = __get_machine_id_list()
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    runtime_slice = _update_machine_slice(machine_id, start_time, end_time)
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
    publish_message(LOW_FREQ, j)

    return temp_dict


# 2-16 更新所有机床能耗，暂无数据
def UpdMachineEnergy(time_interval: str) -> None:
    dice = random.randint(0, 1)
    rank = [[["H6000", "H8000", "NHM6300"], [0, 0, 0]], [["H6000", "H8000", "NHM6300"], [0, 0, 0]]]
    temp_dict = {}
    temp_dict["task"] = str("update_machine_energy")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["energy_rank"] = rank[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["energy_rank"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-18 更新所有机床能耗构成，暂无数据
def UpdEnergyPartion(time_interval: str) -> None:
    dice = random.randint(0, 1)
    energy_partion = [{"running": 68, "shutdown": 25, "breakdown": 0, "pausing": 2}, {"running": 89, "shutdown": 1, "breakdown": 0, "pausing": 9}]
    temp_dict = {}
    temp_dict["task"] = str("update_energy_partion")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["energy_partion"] = energy_partion[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["energy_partion"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-19 更新单台机床能耗，暂无数据
def UpdEnergyPartionMachine(time_interval: str, machine_id: int) -> None:
    dice = random.randint(0, 1)
    energy_partion = [{"running": 68, "shutdown": 25, "breakdown": 7, "pausing": 2}, {"running": 89, "shutdown": 1, "breakdown": 1, "pausing": 9}]
    temp_dict = {}
    temp_dict["task"] = str("update_energy_partion_machine")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["energy_partion"] = energy_partion[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["energy_partion"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-20 更新单台机床碳排放，暂无数据
def UpdCarbonMachine(time_interval: str, machine_id: int) -> None:
    dice = random.randint(0, 1)
    carbon_emissions = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["125.3", "563.3", "85.3", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "223.6", "365.3", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "36.9", "200.0", "343.0", "169.3", "112.0"],
        },
    ]
    carbon_per_money = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["589.3", "100.0", "36.9", "343.0", "59.4", "112.0", "100.0"],
            "month-5day": ["200.0", "639.3", "200.0", "269.3", "250.0", "112.0"],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_workshop_carbon_emission_machine")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["carbon_emission"] = carbon_emissions[dice][time_interval]
        temp_dict["carbon_per_money"] = carbon_per_money[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["carbon_emission"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-24 更新分时OEE
def UpdOEEDaily(time_interval: str, machine_id: int) -> None:
    temp_dict = {}
    temp_dict["task"] = str("update_machine_OEE_daily")
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_id"] = str(machine_id)
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    OEE_list = _update_machine_slice_daily(machine_id, start_time, end_time)
    OEE_final = {}
    for key, value in OEE_list.items():
        OEE_final[MACHINE_STATUS_INV[str(key)]] = value

    # # # print(OEE_final)
    try:
        temp_dict["OEE_daily"] = OEE_final
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["OEE_daily"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


# 2-25 更新所有机床累计运行任务
def UpdProgTimes(time_interval: str) -> None:
    machine_num = __get_machine_num()
    machine_id_list = __get_machine_id_list()
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    total_prog_number = 0
    for i in range(machine_num):
        prog_number, run_number = _update_machine_prog_rank(str(machine_id_list[i]), start_time, end_time)
        total_prog_number += prog_number

    temp_dict = {}
    temp_dict["task"] = str("update_all_prog_times")
    temp_dict["time_interval"] = str(time_interval)
    try:
        temp_dict["times"] = total_prog_number
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["times"] = "时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


# 更新机床利用率
# FIXME 改成OEE的数据
# def UpdMachineUseRate(time_interval: str, machine_id: int) -> None:
#     dice = random.randint(0, 1)
#     userate = [
#         {
#             "day-4hour": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
#             "week-1day": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
#             "month-5day": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
#         },
#         {
#             "day-4hour": {"running": 0.2, "shutdown": 0.6, "breakdown": 0.1, "pausing": 0.1},
#             "week-1day": {"running": 0.1, "shutdown": 0.7, "breakdown": 0.1, "pausing": 0.1},
#             "month-5day": {"running": 0.6, "shutdown": 0.1, "breakdown": 0.1, "pausing": 0.2},
#         },
#     ]
#     temp_dict = {}
#     temp_dict["task"] = str("update_machine_use_rate")
#     try:
#         temp_dict["time_interval"] = str(time_interval)
#         temp_dict["machine_id"] = str(machine_id)
#         temp_dict["machine_use_rate"] = userate[dice][time_interval]
#         j = json.dumps(temp_dict, ensure_ascii=False)
#     except KeyError:
#         temp_dict["times"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
#         j = json.dumps(temp_dict, ensure_ascii=False)
#     publish_message(LOW_FREQ, j)


def UpdMachineUseRate(time_interval: str, machine_id: int):
    """更新机床利用率"""

    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    oee_list = _update_machine_OEE(machine_id=machine_id, start_time=start_time, end_time=end_time)
    print(oee_list)
    idle = float(str(oee_list["IDLE"][1]).replace("%", "")) / 100
    not_connect = float(str(oee_list["NOT_CONNECT"][1]).replace("%", "")) / 100
    pausing = float(str(oee_list["PAUSING"][1]).replace("%", "")) / 100
    running = float(str(oee_list["RUNNING"][1]).replace("%", "")) / 100

    temp_dict = {
        "task": str("update_machine_use_rate"),
        "machine_id": str(machine_id),
        "machine_use_rate": {
            time_interval: {
                "running": running,
                "shutdown": idle + not_connect,
                "breakdown": 0,
                "pausing": pausing,
            }
        },
    }
    try:
        temp_dict["time_interval"] = str(time_interval)
    except KeyError:
        temp_dict["times"] = "时间间隔不正确, 请保证时间间隔是day-4hour,week-1day,month-5day之一"

    publish_message(LOW_FREQ, json.dumps(temp_dict, ensure_ascii=False))


def UpdMachineOEE(UUID: str, machine_id: int, time_interval: str) -> None:
    """3-98 更新某台机床的OEE"""

    temp_dict = {}
    temp_dict["task"] = str("ask_for_machine_OEE")
    temp_dict["UUID"] = str(UUID)
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_id"] = str(machine_id)
    start_time, end_time = __gen_datetime_interval(time_interval=time_interval)
    status_list = ["running", "shutdown", "breakdown", "pausing"]
    dict_list = [0, 0, 0, 0]
    OEE_list = _update_machine_OEE(machine_id, start_time, end_time)
    for j in range(len(status_list)):
        dict_list[j] = OEE_list[MACHINE_STATUS[status_list[j]]][0]
    per_list = [str(x / sum(dict_list)) for x in dict_list]

    try:
        temp_dict["pie_list"] = [status_list, per_list]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["pie_list"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)

    return temp_dict


# 3-99 更新机床静态数据
# FIXME 获取实时数据
def UpdMachine(UUID: str, machine_id: int) -> None:
    # MACHINES_CONFIG = os.path.join(str(path_depend), "machine_config.xml")
    MACHINES_CONFIG = get_conf_file("machine_config.xml")
    domTree = parse(MACHINES_CONFIG)
    rootNode = domTree.documentElement
    machine = rootNode.getElementsByTagName("Machine")
    temp_dict = {}

    for i in machine:
        if i.getElementsByTagName("id")[0].childNodes[0].data == str(machine_id):
            machine_select = i
            static = machine_select.getElementsByTagName("Static")[0]
            machine_name = static.getElementsByTagName("machine_name")[0].childNodes[0].data

            temp_dict = {}
            temp_dict["task"] = str("ask_for_machine")
            temp_dict["UUID"] = str(UUID)
            temp_dict["machine_id"] = str(machine_id)
            temp_dict["machine_type"] = str(static.getElementsByTagName("machine_type")[0].childNodes[0].data)
            temp_dict["running_program"] = str("0002.SPF")
            temp_dict["machine_name"] = str(static.getElementsByTagName("machine_name")[0].childNodes[0].data)
            temp_dict["product"] = str(product_list[random.randint(0, 2)])
            temp_dict["product_id"] = str(product_id_list[random.randint(0, 2)])
            temp_dict["tool"] = str(tool_list[random.randint(0, 9)])
            temp_dict["machine_merchant"] = str(static.getElementsByTagName("machine_merchant")[0].childNodes[0].data)
            temp_dict["text_id"] = str(static.getElementsByTagName("text_id")[0].childNodes[0].data)
            temp_dict["power(kW)"] = str(static.getElementsByTagName("machine_power")[0].childNodes[0].data)
            temp_dict["nc_system"] = str(static.getElementsByTagName("machine_nc")[0].childNodes[0].data)
            temp_dict["fault_code"] = "404"
            temp_dict["fault_information"] = "机床未连接"
            j = json.dumps(temp_dict, ensure_ascii=False)
            publish_message(LOW_FREQ, j)

    return temp_dict
