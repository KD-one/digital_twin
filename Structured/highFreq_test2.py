"""
高频数据模块
实时从redis中获取每个机床中的运行数据
传递数字孪生
"""
import datetime
import json
import os
import time
from multiprocessing import Process, Pool, cpu_count, Lock
from typing import Any, Dict
from xml.dom.minidom import Document, parse

import pandas as pd
import requests
# from requests.adapters import HTTPAdapter
from loguru import logger
import math
# from functools import partial

from lib.Config.config import HIGH_FREQ, MACHINE_CONFIG, get_conf_file
# from lib.Interface.mysqlConnector import select_from_single_machine
from lib.Interface.opcConnector import opcReadMachine, get_tool_compensation_to_opc
from lib.Interface.redis_api import publish_message
from lib.Interface.redisConnector import RedisConnector
from lib.utils.xml import get_tag_value

# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend"  # 依赖文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER)  # 找到配置文件绝对路径
# sys.path.append(str(path_depend))
cwd = os.getcwd()
config_opc = pd.read_csv(os.path.join(cwd, "conf", "opc_to_redis.csv"))[["Node", "Key", "Type"]]
# 互斥锁，防止多进程同时访问互斥资源
lock = Lock()


# session = requests.Session()    # 创建session对象, 复用http连接

def get_robot_io_r_data(session):
    """
    获取工件类型, 获取当前机械手夹持的是什么产品, 获取当前的机械手类型
    """
    robot_io_url = 'http://10.21.233.200:9080/robot/readSDI'
    robot_r_url = 'http://10.21.233.200:9080/robot/readR'

    robot_io_param = {'ip': '10.21.234.45', 'startIndex': 3, 'nums': 11}
    robot_r_param = {'ip': '10.21.234.45', 'startIndex': 100, 'nums': 4}
    try:
        robot_io_response = session.post(robot_io_url, json=robot_io_param)
        robot_r_response = session.post(robot_r_url, json=robot_r_param)
        # print(response1.text)
        if robot_io_response.status_code == 200 and robot_r_response.status_code == 200:
            robot_io_data = robot_io_response.json()
            robot_r_data = robot_r_response.json()
            if not robot_io_data or not robot_r_data or not robot_io_data['result'] or not robot_r_data['result']:
                return
            # 松开到位信号为1 并且 夹紧到位信号为0 == 机械手成功松开物体
            if robot_io_data['values'][-2] == 1 and robot_io_data['values'][-1] == 0:
                claw_status = 1
            # 松开到位信号为0 并且 夹紧到位信号为1 == 机械手成功夹紧物体
            elif robot_io_data['values'][-2] == 0 and robot_io_data['values'][-1] == 1:
                claw_status = 2
            # 机械手上没有物体
            else:
                claw_status = 3
            # 取托盘 并且 没有工件类型 == 单独取放托盘
            if robot_io_data['values'][0] == 0 and robot_r_data['values'][1] == 0:
                return {"robot_status": 1, "claw_type": robot_r_data['values'][0], "claw_status": claw_status,
                        "workpiece_type": robot_r_data['values'][1]}
            # 取料 并且 工件类型不等于0 并且 不是刀具托盘 == 单独取放工件
            elif robot_io_data['values'][0] == 1 and robot_r_data['values'][1] != 0 and robot_r_data['values'][1] != 10000:
                return {"robot_status": 2, "claw_type": robot_r_data['values'][0], "claw_status": claw_status,
                        "workpiece_type": robot_r_data['values'][1]}
            # 取托盘 并且 工件类型不等于0 并且 不是刀具托盘 == 取放工件和托盘的整体
            elif robot_io_data['values'][0] == 0 and robot_r_data['values'][1] != 0 and robot_r_data['values'][1] != 10000:
                return {"robot_status": 3, "claw_type": robot_r_data['values'][0], "claw_status": claw_status,
                        "workpiece_type": robot_r_data['values'][1]}
            # 工件类型是刀具托盘类型 == 取放刀具托盘
            elif robot_r_data['values'][1] == 10000:
                return {"robot_status": 4, "claw_type": robot_r_data['values'][0], "claw_status": claw_status,
                        "workpiece_type": robot_r_data['values'][1]}
            else:
                return {"error": "从IO和R地址获取信号失败"}
    except Exception as e:
        logger.error(f"Robot IO and R request Network Error {e}")
        print(f"Robot IO request Network Error {e}")
        return {"error": "从IO和R地址获取信号失败"}


def get_robot_data(session):
    robot_dict = {'task': 'update', 'machine_id': '801100'}
    robot_url = 'http://10.21.233.200:9080/robot/readAll/10.21.234.45'
    response = session.get(robot_url)
    # print(response.text)
    if response.status_code == 200:
        data = response.json()
        # print(data)
        if not data or not data['angle'] or data['noStart'] == 1:
            return
        # print("------data: ", data)
        tmp = {'angle': data['angle']}
        robot_dict.update(tmp)
        # print(robot_dict)
    tmptmp = get_robot_io_r_data(session)
    robot_dict.update(tmptmp)

    j = json.dumps(robot_dict, ensure_ascii=False)
    # f.write(j + "," + "\n")
    print("更新机器人数据：", j)
    publish_message(HIGH_FREQ, j)
    print(f'=========================================')
    time.sleep(0.6)


def get_agv_data(session,f):
    agv_dict = {'task': 'update', 'machine_id': '801106'}
    agv_url = 'http://10.21.233.129:26001/MonitorShare/Read/?device=AGV_1'
    response = session.get(agv_url)
    if response.status_code == 200:
        data = response.json()
        # 导航状态不是运行状态 或者 当前站点数据是NaN
        if not data or data['data']['move_status']['value'] != "2" or data['data']['current_station']['value'] == 'NaN':
            return
        tmp = {'current_station': data['data']['current_station']['value']}
        agv_dict.update(tmp)
        j = json.dumps(agv_dict, ensure_ascii=False)
        f.write(j + "," + "\n")
        print("更新agv小车数据: ", j)
        publish_message(HIGH_FREQ, j)
        time.sleep(1)


def get_stacker_data(session,f):
    stacker_dict = {'task': 'update', 'machine_id': '801107'}
    stacker_url = 'http://10.21.233.129:26001/MonitorShare/Read/?device=STACKER_1'
    response = session.get(stacker_url)
    if response.status_code == 200:
        data = response.json()
        # 动作类型是无动作 或者 目标货架==0(无意义)时退出函数
        if (not data or data['data']['ctrl_act']['value'] not in ["1", "2", "3"] or
                data['data']['ctrl_tar_rac']['value'] not in ["1", "2", "3"]):
            return
        tmp = {'ctrl_act': data['data']['ctrl_act']['value'],
               'ctrl_tar_rac': data['data']['ctrl_tar_rac']['value'],
               'ctrl_tar_col': data['data']['ctrl_tar_col']['value'],
               'ctrl_tar_row': data['data']['ctrl_tar_row']['value'],
               'ctrl_tar_dep': data['data']['ctrl_tar_dep']['value']}
        stacker_dict.update(tmp)
        j = json.dumps(stacker_dict, ensure_ascii=False)
        f.write(j + "," + "\n")
        print("更新立体库数据: ", j)
        publish_message(HIGH_FREQ, j)
        time.sleep(1)


class HighFreq(Process):
    """获取高频数据进程"""

    def __init__(self) -> None:
        super().__init__(daemon=False, name="High Freq")

    # @logger.catch
    # def run(self):
    #     """高频数据获取"""
    #     machines_config = get_conf_file(MACHINE_CONFIG)
    #     domTree = parse(machines_config)
    #     rootNode = domTree.documentElement
    #     machine = rootNode.getElementsByTagName("Machine")
    #     machine_num = len(machine)
    #
    #     connector = RedisConnector()
    #     logger.info("开始获取高频数据")
    #     while True:
    #         for i in range(machine_num):
    #             machine_id = machine[i].getElementsByTagName("id")[0].childNodes[0].data
    #             temp_dict = {"task": "update"}
    #             data = connector.get_data_from_single_machine(machine_id)
    #             data = HighFreq.__set_axis_bias(machine[i], data)
    #             data = HighFreq._get_tool_compensation(machine_id, data)
    #             temp_dict.update(data)
    #             j = json.dumps(temp_dict, ensure_ascii=False)
    #             publish_message(HIGH_FREQ, j)
    #
    #     logger.info("高频数据获取结束")

    @staticmethod
    def process_machines(machine_index_range, machines):
        """
        子进程任务：处理指定范围内machine的数据获取与发布

        Args:
            machine_index_range (tuple): 机器索引范围，如 (start, end)
            machines: 配置文件Machine标签对象
            # connector: Redis连接器实例
        """
        with requests.Session() as robot_session:
            # with requests.Session() as agv_stacker_session:
            # with open('robot_data.json', 'a') as f:
            while True:
                # connector = RedisConnector()
                # print("PID:", os.getpid())
                try:
                    for i in range(*machine_index_range):
                        machine_id = machines[i].getElementsByTagName("id")[0].childNodes[0].data
                        # machine_name = get_tag_value(machines[i], ["Static", "machine_name"])
                        # machine_type = get_tag_value(machines[i], ["Static", "machine_type"])
                        # timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
                        # print(machine_name)
                        # temp_dict = {"task": "update", "machine_id": int(machine_id), "machine": str(machine_name),
                        #          "machine_type": str(machine_type), "time": timestamp}
                        # if machine_id != "801100":
                        connector = RedisConnector()
                        tp_dict = {'task': 'update'}
                        data = connector.get_data_from_single_machine(machine_id)
                        tp_dict.update(data)
                        print("=============data:", data)
                        # print('轴偏置之前：', tp_dict)
                        tp_dict = HighFreq.__set_axis_bias(machines[i], tp_dict)  # 设置轴偏置
                        # print('轴偏置之后：', tp_dict)
                        j = json.dumps(tp_dict, ensure_ascii=False)
                        publish_message(HIGH_FREQ, j)
                        time.sleep(0.7)
                    # 获取机器人高频数据
                    get_robot_data(robot_session)
                except Exception as e:
                    logger.error(f"进程运行出错5秒后重试: {e}")
                    time.sleep(5)

    # @staticmethod
    # def process_machines(machine_index_range, machines):
    #     """
    #     子进程任务：处理指定范围内machine的数据获取与发布
    #
    #     Args:
    #         machine_index_range (tuple): 机器索引范围，如 (start, end)
    #         machines: 配置文件Machine标签对象
    #         # connector: Redis连接器实例
    #     """
    #     # with requests.Session() as robot_session:
    #     with requests.Session() as agv_stacker_session:
    #         with open('agv_stacker_data.json', 'a') as f:
    #             while True:
    #                 # connector = RedisConnector()
    #                 # print("PID:", os.getpid())
    #                 try:
    #                     get_agv_data(agv_stacker_session, f)
    #                     get_stacker_data(agv_stacker_session, f)
    #                 except Exception as e:
    #                     logger.error(f"进程运行出错5秒后重试: {e}")
    #                     time.sleep(5)

    @logger.catch
    def run(self):  # TODO:  重构
        """高频数据获取"""
        machines_config = get_conf_file(MACHINE_CONFIG)
        domTree = parse(machines_config)
        rootNode = domTree.documentElement
        machines = rootNode.getElementsByTagName("Machine")
        machine_num = len(machines)
        # machine_num = 2

        # connector = RedisConnector()
        logger.info("开始获取高频数据")

        # 确定进程数及每个进程处理的machine数量
        num_processes = min(cpu_count(), machine_num)  # 根据机器数量和CPU核心数确定进程数
        # print(f'cpu count: {cpu_count()}')
        machines_per_process = math.ceil(machine_num / num_processes)  # 计算每个进程处理的机器数量

        actual_processes = math.ceil(machine_num / machines_per_process)  # 计算实际需要的进程数，防止因机器数量不足以分配给所有CPU核心而导致的越界问题
        # 预先绑定一些不可序列化的参数
        # bound_process_machines = partial(HighFreq.process_machines, machines=machine)

        with Pool(processes=actual_processes) as pool:
            # 分割machine索引范围,以便于多个进程并行处理
            # 对每个子范围的右边界进行了min()处理，使其不会超过machine_num。这样，即使machines_per_process大于1，也不会导致进程访问超出实际范围的machine索引。
            index_ranges = [(i * machines_per_process, min((i + 1) * machines_per_process, machine_num))
                            for i in range(actual_processes)]
            # 使用map并发处理各进程任务
            pool.starmap(HighFreq.process_machines,
                         [(range_tuple, machines) for range_tuple in index_ranges])
        # 关闭输入队列，防止新的任务被提交
        pool.close()
        # 等待所有子进程完成
        pool.join()

        logger.info("高频数据获取结束")

    @staticmethod
    def __set_axis_bias(machine_document: Document, data: Dict[str, Any]):
        """设置轴偏置"""

        axis_bias_x = get_tag_value(machine_document, ["Setting", "axis_bias_x"])
        axis_bias_y = get_tag_value(machine_document, ["Setting", "axis_bias_y"])
        axis_bias_z = get_tag_value(machine_document, ["Setting", "axis_bias_z"])
        axis_bias_a = get_tag_value(machine_document, ["Setting", "axis_bias_a"])
        axis_bias_b = get_tag_value(machine_document, ["Setting", "axis_bias_b"])
        axis_bias_c = get_tag_value(machine_document, ["Setting", "axis_bias_c"])

        # axis_x = get_tag_value(api_document, ["HighFreq", "redis_posx"])
        # axis_y = get_tag_value(api_document, ["HighFreq", "redis_posy"])
        # axis_z = get_tag_value(api_document, ["HighFreq", "redis_posz"])
        # axis_a = get_tag_value(api_document, ["HighFreq", "redis_posa"])
        # axis_b = get_tag_value(api_document, ["HighFreq", "redis_posb"])
        # axis_c = get_tag_value(api_document, ["HighFreq", "redis_posc"])

        axis_bias_list = [
            axis_bias_x,
            axis_bias_y,
            axis_bias_z,
            axis_bias_a,
            axis_bias_b,
            axis_bias_c,
        ]
        axis_list = ["x_pos", "y_pos", "z_pos", "a_pos", "b_pos", "c_pos"]
        # print("data", data)
        # print("axis_bias_list", axis_bias_list)
        # print("axis_list", axis_list)
        for axis, bias in zip(axis_list, axis_bias_list):
            # print('--------------------------------')
            # print(axis, bias)
            # print('--------------------------------')
            if axis in data and bias:  # TODO:  修改
                data.update({axis: float(data[axis]) + float(bias)})

        return data

    @staticmethod
    def _get_tool_compensation_from_opc(data: Dict[str, Any], host, port, username, password):
        """从opc节点获取刀补数据"""

        # 如果data["tool"]为空，或者不存在，则设置默认值
        if "tool" not in data:  # TODO:  修改
            data.update(
                {
                    "tool": "",
                    "tool_compensation": "",
                }
            )
            return data

        if data["tool"] < "1":
            data.update(
                {
                    "tool_compensation": "",
                }
            )
            return data

        node = f"ns=2;s=/Tool/Compensation/cuttEdgeParam[u1, c{data['tool']}, 3]"
        # print("///////////////////", node)
        tool_compensation = get_tool_compensation_to_opc(node, host, port, username, password)

        data.update(
            {
                "tool_compensation": tool_compensation,
            }
        )
        return data

        # tool = data["tool"]
        #
        # rows = select_from_single_machine(
        #     machine_index=machine_id,
        #     table_name="tool_mapping",
        #     column_name=["tool_id", "edge_length", "edge_radius"],
        #     where=f"tool_no = {tool}",
        # )
        # if rows:
        #     (tool_id, edge_length, _edge_radius) = rows[0]
        #     data.update(
        #         {
        #             "tool": tool_id,
        #             "tool_compensation": edge_length,
        #         }
        #     )
        # return data

# def high_freq():
#     """高频数据获取"""

#     # MACHINES_CONFIG = os.path.join(str(path_depend), MACHINE_CONFIG)
#     machines_config = get_conf_file(MACHINE_CONFIG)
#     domTree = parse(machines_config)
#     rootNode = domTree.documentElement
#     machine = rootNode.getElementsByTagName("Machine")
#     machine_num = len(machine)

#     connector = RedisConnector()
#     logger.info("开始获取高频数据")
#     while True:
#         for i in range(machine_num):
#             machine_id = machine[i].getElementsByTagName("id")[0].childNodes[0].data
#             temp_dict = {"task": "update"}
#             data = connector.get_data_from_single_machine(machine_id)
#             data = __set_axis_bias(machine[i], data)
#             temp_dict.update(data)
#             j = json.dumps(temp_dict, ensure_ascii=False)
#             publish_message(HIGH_FREQ, j)

#     logger.info("高频数据获取结束")
