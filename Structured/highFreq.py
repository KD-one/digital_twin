import json
from multiprocessing import Process
from xml.dom.minidom import parse

from lib.Config.config import HIGH_FREQ, get_conf_file
from lib.Interface.redis_api import publish_message
from lib.Interface.redisConnector import RedisConnector
from loguru import logger

# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend"  # 依赖文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER)  # 找到配置文件绝对路径
# sys.path.append(str(path_depend))


class HighFreq(Process):
    """获取高频数据进程"""

    def __init__(self) -> None:
        super().__init__(daemon=True, name="Hight Freq")

    @logger.catch
    def run(self):
        """高频数据获取"""
        machines_config = get_conf_file("machine_config.xml")
        domTree = parse(machines_config)
        rootNode = domTree.documentElement
        machine = rootNode.getElementsByTagName("Machine")
        machine_num = len(machine)

        connector = RedisConnector()
        logger.info("开始获取高频数据")
        while True:
            for i in range(machine_num):
                machine_id = machine[i].getElementsByTagName("id")[0].childNodes[0].data
                temp_dict = {"task": "update"}
                data = connector.get_data_from_single_machine(machine_id)
                temp_dict.update(data)
                j = json.dumps(temp_dict, ensure_ascii=False)
                publish_message(HIGH_FREQ, j)

        logger.info("高频数据获取结束")


def high_freq():
    """高频数据获取"""

    # MACHINES_CONFIG = os.path.join(str(path_depend), "machine_config.xml")
    machines_config = get_conf_file("machine_config.xml")
    domTree = parse(machines_config)
    rootNode = domTree.documentElement
    machine = rootNode.getElementsByTagName("Machine")
    machine_num = len(machine)

    connector = RedisConnector()
    logger.info("开始获取高频数据")
    while True:
        for i in range(machine_num):
            machine_id = machine[i].getElementsByTagName("id")[0].childNodes[0].data
            temp_dict = {"task": "update"}
            data = connector.get_data_from_single_machine(machine_id)
            temp_dict.update(data)
            j = json.dumps(temp_dict, ensure_ascii=False)
            publish_message(HIGH_FREQ, j)

    logger.info("高频数据获取结束")
