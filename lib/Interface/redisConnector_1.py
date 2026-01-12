"""redis相关"""

import json
import time
from xml.dom.minidom import parse

import redis
from lib.utils import CloudError, status_list
from loguru import logger

from ..Config.config import API_CONFIG, MACHINE_CONFIG, get_conf_file


# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend"  # 依赖文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER)  # 找到配置文件绝对路径
# sys.path.append(str(path_depend))
# MACHINES_CONFIG = os.path.join(str(path_depend), MACHINE_CONFIG)
# APIS_CONFIG = os.path.join(str(path_depend), "API_config.xml")


class RedisConnector:
    """
    主页需要的redis数据: 所有机床的机床状态、加工进度（行号
    机床页面需要的redis数据 机床编号当前程序、x y z a b, 主轴负载图、主轴转速图、灯
    """

    def __init__(self):
        self.config_redis()

    def config_redis(self):
        """读取redis配置"""

        self.redis_host = []
        self.redis_port = []
        self.redis_db = []
        self.redis_password = []
        self.redis_pool = []
        self.redis_pool_index = []

        machines_config = get_conf_file(MACHINE_CONFIG)
        apis_config = get_conf_file(API_CONFIG)

        self.domTree = parse(machines_config)
        self.rootNode = self.domTree.documentElement
        self.machine = self.rootNode.getElementsByTagName("Machine")
        self.API = parse(apis_config).documentElement.getElementsByTagName("API")
        self.machine_num: int = len(self.machine)

        connection_timeout = 5  # 设置连接超时时间为5秒
        for i in self.machine:
            basic = i.getElementsByTagName("Basic")[0]

            redis_host = basic.getElementsByTagName("redis_host")[0].childNodes[0].data
            redis_port = basic.getElementsByTagName("redis_port")[0].childNodes[0].data
            redis_db = basic.getElementsByTagName("redis_db")[0].childNodes[0].data
            # 尝试获取redis_password，如果没有则赋值为None
            try:
                redis_password = basic.getElementsByTagName("redis_password")[0].childNodes[0].data
            except IndexError:
                redis_password = None
            redis_id = str(basic.getElementsByTagName("id")[0].childNodes[0].data)

            try:
                self.redis_pool.append(
                    redis.ConnectionPool(
                        host=redis_host,
                        port=redis_port,
                        db=redis_db,
                        password=redis_password,
                        socket_timeout=connection_timeout,  # 添加连接超时设置
                    )
                )
                self.redis_pool_index.append(redis_id)
            except redis.RedisError as e:
                self.redis_pool.append(None)
                logger.exception(e)

    def redisReadMachine(self, machine_index):
        """读取单个机床的所有数据, 返回一个 dict"""
        temp_dict = {}
        for machine in self.machine:
            if machine.getAttribute("id") == str(machine_index):
                redis_dict = machine.getElementsByTagName("HighFreq")[0]
                redis_static_dict = machine.getElementsByTagName("Static")[0]
                try:
                    redis_pool = self.redis_pool[self.redis_pool_index.index(str(machine_index))]
                    # logger.debug('redis_pool_index是 ', self.redis_pool_index)
                    r = redis.Redis(connection_pool=redis_pool)
                    # logger.debug(self.redis_pool_index.index(str(machine_index)))
                except (redis.RedisError, redis.TimeoutError) as e:
                    logger.error("redis连接失败! ")
                    logger.exception(e)
                    r = None
                for API in self.API:
                    if API.hasAttribute("name"):
                        if API.getAttribute("name") == "highFreq":
                            if r:
                                for nodes in API.childNodes:
                                    if nodes.nodeType == 1 and nodes.nodeName != "Type" and nodes.nodeName != "Num":
                                        key = nodes.nodeName
                                        # print("nodes.firstChild.data = ", nodes.firstChild.data)
                                        text_key = str(nodes.firstChild.data).split(".", 2)[0]
                                        text_type = str(nodes.firstChild.data).split(".", 2)[1]
                                        # print(f"key: {key}, text_key: {text_key}, text_type: {text_type}")
                                        status_flag = False
                                        if key == "status":
                                            status_flag = True
                                            # logger.debug("检测到状态")
                                        if key != "task":
                                            try:
                                                redis_key = redis_dict.getElementsByTagName(text_key)[0].childNodes[
                                                    0].data
                                                value = r.get(redis_key)
                                                # print("redis_key = ", redis_key)
                                                # print("value = ", value)

                                                try:
                                                    if value is not None:
                                                        value = value.decode()
                                                except CloudError as e:
                                                    logger.exception(e)

                                                value = eval(str(text_type) + "('" + (value) + "')")
                                                # logger.debug(type(value))

                                            except IndexError as e:
                                                # logger.exception(e)

                                                value = str(
                                                    redis_static_dict.getElementsByTagName(text_key)[0].childNodes[
                                                        0].data)
                                                value = eval(str(text_type) + "('" + (value) + "')")
                                            except redis.exceptions.TimeoutError as e:
                                                logger.exception(e)
                                            except redis.RedisError as e:
                                                logger.exception(e)
                                                # logger.debug(type(value))

                                            if status_flag:
                                                try:
                                                    value = eval(
                                                        str(text_type) + "('" + (status_list[str(value)]) + "')")
                                                except CloudError:
                                                    # logger.exception(e)
                                                    value = "shutdown"
                                            temp_dict[key] = value
                                r.close()
                            else:
                                logger.warning("没有对应的数据库！")
            else:
                pass
        return temp_dict

    def redisSubOEE(self, id, machine_index, mode):
        """向某台机床发送一个OEE请求"""

        for machine in self.machine:
            if machine.getAttribute("id") == str(machine_index):
                try:
                    redis_pool = self.redis_pool[self.redis_pool_index == str(machine_index)]
                    r = redis.Redis(connection_pool=redis_pool)
                except redis.RedisError as e:
                    logger.error("redis连接失败!")
                    logger.exception(e)
                    r = None
                if mode == "1day":
                    j = {"id": str(id), "task": "TimeSelect",
                         "args": {"start_time": "2022/06/01 12:12:12", "end_time": "2022/06/02 12:12:12"}}
                elif mode == "7day":
                    j = {"id": str(id), "task": "TimeSelect",
                         "args": {"start_time": "2022/06/01 12:12:12", "end_time": "2022/06/08 12:12:12"}}
                elif mode == "30day":
                    j = {"id": str(id), "task": "TimeSelect",
                         "args": {"start_time": "2022/06/01 12:12:12", "end_time": "2022/07/01 12:12:12"}}
                r.publish("demand_send", json.dumps(j))

    def redisReadStatus(self):
        """读取所有机床的状态, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                # print(self.redis_cursor[i])
                data.append(int(self.redis_cursor[i].get(
                    (self.machine[i]).getElementsByTagName("redis_status")[0].childNodes[0].data)))
            except CloudError:
                data.append(100)
        return data

    def redisReadLoad(self):
        """读取所有机床的主轴负载, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                data.append(float(self.redis_cursor[i].get(
                    (self.machine[i]).getElementsByTagName("redis_load")[0].childNodes[0].data)))
            except CloudError:
                data.append(float(0))
        return data

    def redisReadName(self):
        """读取所有机床的程序名, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                data.append(str(self.redis_cursor[i].get(
                    (self.machine[i]).getElementsByTagName("redis_proname")[0].childNodes[0].data)))
            except CloudError:
                data.append(str(0))
        return data

    def redisReadSpeed(self):
        """读取所有机床的主轴转速, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                data.append(float(self.redis_cursor[i].get(
                    (self.machine[i]).getElementsByTagName("redis_speed")[0].childNodes[0].data)))
            except CloudError:
                data.append(float(0))
        return data

    def redisReadPosX(self):
        """读取所有机床的posX, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                if (self.machine[i]).getElementsByTagName("redis_posx")[0].childNodes[0].data == "0":
                    data.append(str(0))
                else:
                    data.append(str(self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posx")[0].childNodes[0].data).decode("utf-8")))
            except CloudError:
                data.append(str(0))
        return data

    def redisReadPosY(self):
        """读取所有机床的posY, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                if (self.machine[i]).getElementsByTagName("redis_posy")[0].childNodes[0].data == "0":
                    data.append(str(0))
                else:
                    data.append(
                        str(
                            self.redis_cursor[i].get(
                                (self.machine[i]).getElementsByTagName("redis_posy")[0].childNodes[0].data).decode(
                                "utf-8"),
                        ),
                    )
            except CloudError:
                data.append(str(0))
        # print(data)
        return data

    def redisReadPosZ(self):
        """读取所有机床的posZ, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                if (self.machine[i]).getElementsByTagName("redis_posz")[0].childNodes[0].data == "0":
                    data.append(str(0))
                else:
                    data.append(str(self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posz")[0].childNodes[0].data).decode("utf-8")))
            except CloudError:
                data.append(str(0))
        return data

    def redisReadPosA(self):
        """读取所有机床的posA, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                if (self.machine[i]).getElementsByTagName("redis_posa")[0].childNodes[0].data == "0":
                    data.append(str(0))
                elif self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posa")[0].childNodes[0].data):
                    data.append(str(self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posa")[0].childNodes[0].data).decode("utf-8")))

                else:
                    data.append(str(0))
            except CloudError:
                data.append(str(0))
        return data

    def redisReadPosB(self):
        """读取所有机床的posB, 返回一个list"""

        data = []

        for i in range(self.machine_num):
            try:
                if (self.machine[i]).getElementsByTagName("redis_posb")[0].childNodes[0].data == "0":
                    data.append(str(0))
                elif self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posb")[0].childNodes[0].data):
                    data.append(str(self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posb")[0].childNodes[0].data).decode("utf-8")))
                else:
                    data.append(str(0))
            except CloudError:
                data.append(str(0))

        return data

    def redisReadPosC(self):
        """读取所有机床的posC, 返回一个list"""

        data = []

        for i in range(self.machine_num):
            try:
                if (self.machine[i]).getElementsByTagName("redis_posc")[0].childNodes[0].data == "0":
                    data.append(str(0))
                elif self.redis_cursor[i].get(
                        (self.machine[i]).getElementsByTagName("redis_posc")[0].childNodes[0].data):
                    data.append(
                        str(
                            self.redis_cursor[i].get(
                                (self.machine[i]).getElementsByTagName("redis_posc")[0].childNodes[0].data).decode(
                                "utf-8"),
                        )
                    )
                else:
                    data.append(str(0))
            except CloudError:
                data.append(str(0))

        return data

    def redisReadToolNum(self):
        """读取所有机床的刀具名称, 返回一个list"""

        data = []
        for i in range(self.machine_num):
            try:
                data.append(
                    int(
                        self.redis_cursor[i].get(
                            (self.machine[i])
                            .getElementsByTagName(
                                "redis_toolnum",
                            )[0]
                            .childNodes[0]
                            .data,
                        )
                    )
                )
            except CloudError:
                data.append(0)
        return data

    def redisReadTime(self):
        data = []
        for i in range(self.machine_num):
            try:
                data.append(
                    str(
                        self.redis_cursor[i].get(
                            (self.machine[i])
                            .getElementsByTagName(
                                "redis_time",
                            )[0]
                            .childNodes[0]
                            .data,
                        )
                    )
                )
            except CloudError:
                data.append(str(0))
        return data

    def get_OEE_from_single_machine(self, id: str, machine_index: str, mode: str) -> None:
        """
        获得指定机床的OEE
        :param machine_id:指定机床的id
        :param mode:获取的模式, 包括 1day, 7day 和 30day
        :return:无返回值
        """
        self.redisSubOEE(id, machine_index, mode)

    def get_data_from_single_machine(self, machine_index: str) -> dict:
        """
        获得指定机床的所有高频数据
        :param machine_id:指定机床的id
        :return:返回所有数据组成的 dict
        """
        data = self.redisReadMachine(machine_index)
        return data
