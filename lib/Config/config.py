"""配置文件解析模块"""
import configparser
import os

# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_conf = path_root.joinpath("config.ini")  # 找到配置文件绝对路径

cwd = os.getcwd()
path_conf = os.path.abspath(os.path.join(cwd, "config.ini"))
# print(path_conf)
conf = configparser.ConfigParser()  # 配置读取类实例化
conf.read(path_conf, encoding="utf8")  # 读取.ini文件

# Redis 连接配置
CONFIG_REDIS = {
    "host": conf.get("redis", "host"),
    "port": conf.getint("redis", "port"),
    "db": conf.getint("redis", "db"),
    "password": conf.get("redis", "password"),
}

# MySQL连接配置
CONFIG_MYSQL = {
    "host": conf.get("mysql", "host"),
    "port": conf.getint("mysql", "port"),
    "user": conf.get("mysql", "user"),
    "password": conf.get("mysql", "password"),
    "dbname_monitor": conf.get("mysql", "db"),
    "auth_plugin": conf.get("mysql", "auth_plugin"),
}

# 机床加工数据文件储存地址
# CONFIG_FOLDER = conf.get("path", "machine_status")

# 通讯通道定义
# GUI_BOTTOM_BAR = conf.get("channel", "gui_bottom_bar")
# GUI_SETTING = conf.get("channel", "gui_setting")
# ONLINE_OPERATION = conf.get("channel", "online_operation")
GUI_BOTTOM_BAR = conf.get('channel', 'gui_bottom_bar')
GUI_TOP_BAR = conf.get('channel', 'gui_top_bar')
GUI_STREAM_GRAPH = conf.get('channel', 'gui_stream_graph')
GUI_SETTING = conf.get('channel', 'gui_setting')
HIGH_FREQ = conf.get("channel", "high_freq")
LOW_FREQ = conf.get("channel", "low_freq")
# DEMAND_RECEIVE = conf.get("channel", "demand_receive")
STATIC_INFO = conf.get("channel", "static_info")
OFFLINE_OPERATION = conf.get("channel", "offline_operation")
# CAPTURE_OPERATION = conf.get("channel", "capture_operation")

# 配置文件定义
MACHINE_CONFIG = conf.get("xml", "machine_config")
API_CONFIG = conf.get("xml", "api_config")
# OPCUA_CONFIG = {
#     "host": conf.get("cnc_opc", "host"),
#     "port": conf.getint("cnc_opc", "port"),
#     "username": conf.get("cnc_opc", "username"),
#     "password": conf.get("cnc_opc", "password"),
# }

# 程序模式定义
BATCH_TIMES = conf.get("mode", "batch_times")


def get_conf_file(filename: str):
    """获取配置文件路径"""

    return os.path.abspath(os.path.join(cwd, "conf", filename))
