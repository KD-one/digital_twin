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

    @staticmethod
    def safe_type_conversion(value, target_type):
        """
        安全地将值转换为目标类型，处理各种异常情况
        """
        try:
            # 处理 None 值
            if value is None:
                if target_type == "int":
                    return 0
                elif target_type == "float":
                    return 0.0
                elif target_type == "str":
                    return ""
                else:
                    return None

            # 转换为字符串并清理
            if isinstance(value, bytes):
                value_str = value.decode('utf-8', errors='ignore')
            else:
                value_str = str(value)

            # 移除空字节和其他不可见字符
            value_str = value_str.replace('\x00', '').strip()

            # 如果字符串为空，返回默认值
            if not value_str:
                if target_type == "int":
                    return 0
                elif target_type == "float":
                    return 0.0
                elif target_type == "str":
                    return ""
                else:
                    return None

            # 根据目标类型进行转换
            if target_type == "int":
                # 特殊处理浮点数字符串（如 '1.0'）
                if '.' in value_str:
                    return int(float(value_str))
                else:
                    return int(value_str)
            elif target_type == "float":
                return float(value_str)
            elif target_type == "str":
                return value_str
            else:
                # 对于未知类型，返回清理后的字符串
                return value_str

        except ValueError as e:
            logger.warning(f"类型转换 ValueError: value={repr(value)}, type={target_type}, error={str(e)}")
            # 返回默认值
            if target_type == "int":
                return 0
            elif target_type == "float":
                return 0.0
            elif target_type == "str":
                return str(value) if value is not None else ""
            else:
                return value
        except Exception as e:
            logger.warning(f"类型转换其他错误: value={repr(value)}, type={target_type}, error={str(e)}")
            # 返回默认值
            if target_type == "int":
                return 0
            elif target_type == "float":
                return 0.0
            elif target_type == "str":
                return str(value) if value is not None else ""
            else:
                return value

    def redisReadMachine(self, machine_index):
        """读取单个机床的所有数据, 返回一个 dict"""
        # TODO: 调整了结构, 待测试是否可以正常执行redis收发的高频逻辑
        temp_dict = {}
        # 找到目标机床
        target_machine = None
        for machine in self.machine:
            if machine.getAttribute("id") == str(machine_index):
                target_machine = machine
                break

        if not target_machine:
            return temp_dict

        try:
            redis_pool = self.redis_pool[self.redis_pool_index.index(str(machine_index))]
            with redis.Redis(connection_pool=redis_pool) as r:
                redis_dict = target_machine.getElementsByTagName("HighFreq")[0]
                redis_static_dict = target_machine.getElementsByTagName("Static")[0]

                for API in self.API:
                    if API.hasAttribute("name") and API.getAttribute("name") == "highFreq":
                        for nodes in API.childNodes:
                            if nodes.nodeType == 1 and nodes.nodeName not in ("Type", "Num"):
                                key = nodes.nodeName
                                status_flag = (key == "status")

                                try:
                                    node_data = nodes.firstChild.data
                                    text_parts = node_data.split(".", 2)
                                    text_key, text_type = text_parts[0], text_parts[1]
                                except (AttributeError, IndexError) as e:
                                    logger.warning(f"节点数据解析失败: {e}")
                                    continue

                                if key != "task":
                                    try:
                                        redis_key = redis_dict.getElementsByTagName(text_key)[0].childNodes[
                                            0].data
                                        value = r.get(redis_key)
                                        # print("redis_key = ", redis_key)
                                        # print("value = ", value)

                                        try:
                                            value = value.decode()
                                        except CloudError as e:
                                            logger.exception(e)
                                        value = self.safe_type_conversion(value, text_type)
                                        # logger.debug(type(value))

                                    except IndexError as e:
                                        # logger.exception(e)

                                        static_value = redis_static_dict.getElementsByTagName(text_key)[0].childNodes[0].data
                                        value = self.safe_type_conversion(static_value, text_type)
                                    except redis.exceptions.TimeoutError as e:
                                        logger.exception(e)
                                    except redis.RedisError as e:
                                        logger.exception(e)
                                        # logger.debug(type(value))

                                    if status_flag:
                                        try:
                                            status_key = str(value)
                                            if status_key in status_list:
                                                value = status_list[status_key]
                                            else:
                                                logger.warning(f"未找到状态映射: {status_key}")
                                                value = "shutdown"
                                        except Exception as e:
                                            logger.warning(f"状态映射转换失败: {e}")
                                            value = "shutdown"
                                    temp_dict[key] = value
        except (ValueError, redis.RedisError, redis.TimeoutError) as e:
            logger.error("Redis 连接失败!")
            logger.exception(e)

        except Exception as e:
            logger.error("未知错误发生！")
            logger.exception(e)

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
