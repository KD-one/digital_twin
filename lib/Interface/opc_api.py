"""
西门子数据采集
"""

"""封装opcua模块"""

import datetime
import os
import time
from typing import Union

import pandas as pd
import redis
from lib.Config.config import CONFIG_REDIS
from loguru import logger
from opcua import Client, ua
from opcua.ua import DataValue

INTERVAL = 0.05


class OpcuaRequest:
    """刀具数据请求类"""

    def __init__(self, host, port, username, password):
        self.__client: Union[Client, None] = None
        # self.cnc_opcua_options = {
        #     "host": "192.168.214.241",
        #     "port": "4840",6
        #     "username": "OpcUaClient",
        #     "password": "SUNRISE",
        # }
        self.cnc_opcua_options = {
            "host": host,
            "port": port,
            "username": username,
            "password": password,
        }
        self.initial()

    @property
    def client(self):
        """获取句柄"""
        if self.__client is None:
            self.initial()

        if self.__client:
            return self.__client

        self.disconnect()
        logger.error("连接设备失败, 请重试")

    def initial(self):
        """opcua模块实例化"""

        if self.__client is not None:
            return

        url = f"opc.tcp://{self.cnc_opcua_options.get('host')}:{self.cnc_opcua_options.get('port')}"

        try:
            self.__client = Client(url)
            self.__client.set_user(self.cnc_opcua_options.get("username"))
            self.__client.set_password(self.cnc_opcua_options.get("password"))
        except Exception as e:
            logger.error(f"》》》》》》》》》》》》》》》》》》》》》》》opc连接时出错！！！{e}")
        self.__connect()

    def __connect(self):
        """建立连接opcua"""
        if self.__client is not None:
            # print("建立opcua连接")

            self.__client.connect()
            # self.__is_connected = True

    def disconnect(self):
        """断开opcua连接"""
        if self.__client is not None:
            try:
                self.__client.disconnect()
            except Exception as e:
                logger.error(e)

        self.__client = None

    def is_connected(self):
        """
        判断opcua是否正常连接
        因为没有opc直接判断连接是否断开
        只能通过获取根节点是否成功来判断
        能获取则连接正常, 不能获取则认为连接断开
        """
        is_connected = False

        if self.__client is not None:
            try:
                self.__client.get_root_node()
                is_connected = True
            except Exception as e:
                is_connected = False
                self.disconnect()  # 断开连接并重置连接属性
                logger.error(f"opcua断开连接: {e}")
                # raise ResponseException("获取刀具数据失败, 请重试！")

        return is_connected

    def get_value(self, node_id: str):
        """读取节点数据"""
        try:
            # print("----------------读取的opc节点: ", node_id)
            if self.client is not None:
                node = self.client.get_node(node_id)
                # print('---------------读取到的opc节点和数据: ', node, node.get_value(), '\n')
                # print("//////////////////node: ", node)
                return node.get_value()
        except Exception as e:
            logger.error(e)
            print("获取opc数据失败！！！")
            self.disconnect()

    # TODO: 根据opc_to_redis.csv文件中Node列解析出命名空间索引和路径，获取节点
    # def get_value(self, node_id: str):
    #     """读取节点数据"""
    #     try:
    #         if self.client is not None:
    #             # 解析节点ID字符串，提取命名空间索引和路径
    #             ns_index, path = node_id.split(";")[0].split("=")[1], node_id.split(";")[1]
    #
    #             # 使用解析出的命名空间索引和路径获取节点
    #             node = self.client.get_node(ua.NodeId(int(ns_index), path))
    #
    #             return node.get_value()
    #     except Exception as e:
    #         logger.error(e)
    #         self.disconnect()

    def set_value(self, node_id: str, param: str, value: DataValue):
        """设置节点值"""
        try:
            if self.client is not None:
                node = self.client.get_node(f"{node_id}{param}")
                node.set_value(value)
        except Exception as e:
            logger.error(e)
            self.disconnect()

    def call_method(self, method_id: str, *args):
        """执行方法"""

        node_path_list = method_id.split("/")
        parent_node = "/".join(node_path_list[0:-1])
        try:
            if self.client is not None:
                parent_method_node = self.client.get_node(parent_node)
                method_node = self.client.get_node(method_id)

                return parent_method_node.call_method(method_node, *list(args))

        except Exception as e:
            logger.error(e)
            self.disconnect()


def redis_connect():
    return redis.Redis(
        host=CONFIG_REDIS["host"],
        port=int(CONFIG_REDIS["port"]),
        db=int(CONFIG_REDIS["db"]),
        password=CONFIG_REDIS["password"],
        decode_responses=True,
        # protocols=3,
    )


def parse_config():
    """采集数据"""

    dirname = os.path.abspath(os.path.dirname(__file__))
    csv_path = os.path.abspath(os.path.join(dirname, "opc_to_redis.csv"))
    return pd.read_csv(csv_path)


if __name__ == "__main__":

    capture_data = parse_config()

    opc_request = OpcuaRequest()
    redis_client = redis_connect()  # 数字大屏的redis
    df = capture_data[["Node", "Key", "Type"]]
    print("开始循环采集数据...")
    while True:

        start_time = time.time()

        for index, item in df.iterrows():
            node_id = item["Node"]
            key = item["Key"]

            val = opc_request.get_value(node_id)
            if val:
                redis_client.set(key, str(val))
            else:
                t = item["Type"]
                redis_client.set(key, "" if t == "string" else 0)

        end_time = time.time()

        yx_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        redis_client.set("yx_time", str(yx_time))

        time_cost = end_time - start_time

        if time_cost < INTERVAL:
            time.sleep(INTERVAL - time_cost)
            print("获取数据超时")
