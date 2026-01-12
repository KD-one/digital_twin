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
def get_robot_data(session):
    robot_dict = {'task': 'update', 'machine_id': '801100'}
    robot_url = 'http://10.21.233.200:9080/robot/readAll/10.21.234.45'
    response = session.get(robot_url)
    if response.status_code == 200:
        data = response.json()
        if not data or not data['angle']:
            return
        # print("------data: ", data)
        tmp = {'angle': data['angle']}
        robot_dict.update(tmp)
        j = json.dumps(robot_dict, ensure_ascii=False)
        print("更新机器人数据：", j, "\n")
        publish_message(HIGH_FREQ, j)
        # print(f'===================成功发送到{machine_name}的redis高频通道中======================')
        time.sleep(0.5)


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
    def process_machines(machine_index_range, machines):  # TODO：新增
        """
        子进程任务：处理指定范围内machine的数据获取与发布

        Args:
            machine_index_range (tuple): 机器索引范围，如 (start, end)
            machines: 配置文件Machine标签对象
            connector: Redis连接器实例
        """
        with requests.Session() as session:
            while True:
                # connector = RedisConnector()
                # print("PID:", os.getpid())
                try:
                    for i in range(*machine_index_range):
                        machine_id = machines[i].getElementsByTagName("id")[0].childNodes[0].data
                        machine_name = get_tag_value(machines[i], ["Static", "machine_name"])
                        # machine_type = get_tag_value(machines[i], ["Static", "machine_type"])
                        # timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
                        # print(machine_name)
                        # temp_dict = {"task": "update", "machine_id": int(machine_id), "machine": str(machine_name),
                        #          "machine_type": str(machine_type), "time": timestamp}
                        if machine_name != "robot":
                            connector = RedisConnector()
                            tp_dict = {'task': 'update'}
                            data = connector.get_data_from_single_machine(machine_id)
                            tp_dict.update(data)
                            print("=============data:", data)
                            # print('轴偏置之前：', tp_dict)
                            tp_dict = HighFreq.__set_axis_bias(machines[i], tp_dict)  # 设置轴偏置
                            # print('轴偏置之后：', tp_dict)
                            j = json.dumps(tp_dict, ensure_ascii=False)
                            # if machine_id == "801103":
                            #     print('801103发送的数据：', j)
                            time.sleep(0.7)
                            publish_message(HIGH_FREQ, j)
                        else:
                            get_robot_data(session)
                        # print(f'===================成功发送到{machine_name }的redis高频通道中======================')
                except Exception as e:
                    logger.error(f"进程运行出错5秒后重试: {e}")
                    time.sleep(5)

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
