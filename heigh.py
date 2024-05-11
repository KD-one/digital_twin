"""主入口"""

import os
from multiprocessing import Process, freeze_support
from time import sleep
from typing import Any, Dict, List

import psutil
from lib.Interface.logger import init
from loguru import logger
from Structured.highFreq import HighFreq
from Structured.offlineServer import OfflineServer

cwd = os.getcwd()
os.environ["cwd"] = cwd
# 初始化日志
init()


class ProcessManager:
    """管理进程状态"""

    def __init__(self) -> None:
        # f"""
        # {
        #     "target": OfflineServer,
        #     "args": {},
        #     "instance": offline_server,
        # }
        # """

        self.process_list: List[dict[str, Any]] = []  # 存储进程信息的字典
        self.is_checkout_alive = True  # 检查是否存活

        self.target = "target"
        self.args = "args"
        self.instance = "instance"

    def registry(self, target: type[Process], args: Dict[str, Any]):
        """注册进程"""

        item = {self.target: target, self.args: args, self.instance: None}

        self.process_list.append(item)

    def start(self):
        """启动进程"""
        if self.process_list:
            for item in self.process_list:
                instance = item[self.target](**item[self.args])
                item[self.instance] = instance
                instance.start()

    def restart(self, target: Process, args: Dict[str, Any]) -> Process:
        """重启子进程"""

        instance = target(**args)
        instance.start()
        return instance

    def stop_checkout_alive(self):
        """停止检查进程状态"""
        self.is_checkout_alive = False

    def checkout_alive(self):
        """检查进程是否存活"""

        while self.process_list and self.is_checkout_alive:
            for item in self.process_list:
                pid = item[self.instance].pid
                print(f"pid:{pid}")
                if pid:
                    try:
                        p = psutil.Process(pid)
                        if p.status() == "running":
                            # logger.debug(f"进程{p.name()}({pid})存活！")
                            pass
                        else:
                            # logger.warning(f"进程{p.name()}({pid})已消亡, 将重启该进程！")
                            raise psutil.Error("进程已结束")
                    except psutil.Error as e:
                        logger.warning(f"进程({pid})已消亡, 将重启该进程！{e}")
                        instance = self.restart(target=item[self.target], args=item[self.args])
                        item[self.instance] = instance
                else:
                    instance = self.restart(target=item[self.target], args=item[self.args])
                    item[self.instance] = instance

            sleep(5)

    def process_over(self):
        """进程结束"""

        for item in self.process_list:
            if item and item[self.instance]:
                p: Process = item[self.instance]
                p.join()


if __name__ == "__main__":
    # high_freq_server = Process(target=high_freq, name="High_Freq_Server", daemon=True)
    # offline_server = OfflineServer()
    # offline_server.is_alive()
    # offline_server.start()
    # high_freq_server.start()

    freeze_support()

    process_manager = ProcessManager()
    process_manager.registry(target=HighFreq, args={})
    # process_manager.registry(target=OfflineServer, args={})

    process_manager.start()

    process_manager.process_over()
    # process_manager.checkout_alive()
