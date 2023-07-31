import os
import time
from collections import deque
from multiprocessing import Process
from threading import Thread
from typing import Tuple

import loguru
import pandas as pd
from lib.Config.config import OFFLINE_OPERATION
from lib.Interface.redis_api import subscribe_channel

# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend"  # 依赖文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER)  # 找到配置文件绝对路径
# sys.path.append(str(path_depend))


# KEY Setting
TYPE = 0
CHANNEL = 1
DATA = 2
COMMAND = "command"
TASK = "task"
ARGS = "args"

"""Run Setting"""
INTERVAL = 0.05


class OfflineServer(Process):
    """离线服务"""

    @loguru.logger.catch
    def __init__(self) -> None:
        super().__init__(name="CloudOfflineServer", group=None, daemon=True)
        self.lock = True
        self.task_queue = deque()
        # path = os.path.abspath(os.path.dirname(__file__))  # 获取当前脚本绝对路径
        cwd = os.getcwd()
        self.config_task = pd.read_csv(os.path.join(cwd, "conf", "config_task.csv"))

    @loguru.logger.catch
    def run(self) -> None:
        loguru.logger.info("离线服务开启")
        worker = Thread(target=self.working)
        worker.start()

        # 订阅消息并监听命令
        sub = subscribe_channel(channel=OFFLINE_OPERATION)

        while True:
            item = sub.parse_response()
            if item[TYPE] == "message":
                # 若接收到message，则解析
                str1 = item[DATA]
                try:
                    data = eval(str1)
                except TypeError as e:
                    loguru.logger.exception(e)
                # 根据消息的命令执行相关操作
                self.task_queue.appendleft((data[TASK], data[ARGS]))

        print("离线服务器结束")

    def working(self) -> None:
        """执行业务逻辑"""
        while self.lock:
            # 计时部分1
            time_start = time.time()
            # 工作部分
            try:
                if self.task_queue:
                    task = self.task_queue.pop()
                    self.task_factory(task)
            except Exception as e:
                loguru.logger.exception(e)
            # 计时部分2
            time_end = time.time()
            time_cost = time_end - time_start
            if time_cost < INTERVAL:
                time.sleep(INTERVAL - time_cost)

    def task_factory(self, task: Tuple[str, dict]):
        """动态载入离线方法, 并执行"""

        _task = task[0]
        _args = task[1]
        for _index, row in self.config_task.iterrows():
            if row["task"] == _task:
                imp = row["location"]
                fun = row["function"]
                dd = __import__(imp, fromlist=True)
                ff = getattr(dd, fun, None)
                # print(dd)
                try:
                    ff(**_args)
                    # print(ff)
                    # print(_args)
                    # loguru.logger.info(f"{fun}执行成功")
                except Exception as e:
                    # print(ff)
                    # print(_args)
                    loguru.logger.error(f"{fun}执行失败")
                    loguru.logger.exception(e)
                    # pass

                # print(ff, fun, dd)
