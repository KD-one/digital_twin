"""
离线服务
对外api接口
"""
import importlib
import os
import threading
import time
from collections import deque
from multiprocessing import Process
# from queue import Queue
from threading import Thread
from typing import Any, Dict, Tuple
from loguru import logger
import pandas as pd
import ujson

from lib.Config.config import OFFLINE_OPERATION
from lib.Interface.redis_api import subscribe_channel
# from lib.utils import CloudError
from redis.exceptions import TimeoutError, RedisError

# from Modular import UpdMachineTool, UpdMachineProduct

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
MACHINE_ID = "machine_id"
DEFAULT_MACHINE_KEY = "global"

"""Run Setting"""
INTERVAL = 0.05


def clear_deque(data_queue):
    """
    定时判断任务队列是否需要清空，并在完成后重新安排下一次清空任务。
    """
    lock = threading.Lock()
    with lock:
        print("任务队列已满，开始清空")
        try:
            data_queue.clear()
            print("任务队列已清空")
        except Exception as e:
            logger.error(f"清空deque时发生错误: {e}")

    # 重新安排下一次定时清空
    # try:
    #     threading.Timer(interval, clear_deque, args=[data_queue,interval]).start()
    # except Exception as e:
    #     logger.error(f"重新安排定时清空任务时发生错误: {e}")

class TaskRegister:
    """
    任务注册
    防止任务队列爆了
    """

    def __init__(self) -> None:
        self.__task_map: Dict[str, Dict[str, int]] = {}

    def __get_machine_id(self, arguments: Dict[str, Any]):
        """从参数中获取machine_id"""

        if MACHINE_ID in arguments:
            return arguments[MACHINE_ID]

        return DEFAULT_MACHINE_KEY

    def __checkout_task(self, task: str, machine_id: str):
        """
        检查任务是否存在
        @return True: 任务存在； False: 任务不存在
        """

        info = self.__task_map.get(machine_id)

        if info:
            # 机床编号存在
            for t, v in info.items():
                if t == task and v > 0:
                    return True

        # 机床编号和任务不存在
        return False

    def register_with_thread(self, task: str, arguments: Dict[str, Any], task_queue: deque):  # TODO：新增 将注册任务改为多线程
        """多线程的形式去注册任务"""
        # logger.debug(f"任务 {task} 已完成, 开始注销")
        thread = Thread(target=self.register, args=[task, arguments, task_queue])
        thread.start()

    def register(self, task: str, arguments: Dict[str, Any], task_queue: deque):  # TODO: 修改
        """注册任务"""

        machine_id = self.__get_machine_id(arguments)

        if not self.__checkout_task(task, machine_id):
            # 任务不存在, 注册
            self.__task_map.update({machine_id: {task: 1}})
            task_queue.appendleft((task, arguments))
            # print(f"任务 {task} 注册成功")

    # def register(self, task: str, arguments: Dict[str, Any], result_queue: Queue):  # 有循环遍历操作，性能影响较大
    #     """注册任务"""
    #
    #     machine_id = self.__get_machine_id(arguments)
    #
    #     if not self.__checkout_task(task, machine_id):
    #         # 任务不存在, 注册
    #         self.__task_map.update({machine_id: {task: 1}})
    #         print(f"任务 {task} 注册成功")
    #         return True
    #
    #     return False

    def unregister_with_thread(self, task: str, arguments: Dict[str, Any]):
        """多线程的形式去注销任务"""
        # logger.debug(f"任务 {task} 已完成, 开始注销")
        thread = Thread(target=self.unregister, args=[task, arguments])
        thread.start()

    def unregister(self, task: str, arguments: Dict[str, Any]):
        """取消注册"""

        machine_id = self.__get_machine_id(arguments)
        info = self.__task_map.get(machine_id)

        if info:
            self.__task_map.update({machine_id: {task: 0}})
        else:
            self.__task_map.update({machine_id: {task: 0}})


class OfflineServer(Process):
    """离线服务"""

    @logger.catch
    def __init__(self) -> None:
        super().__init__(name="CloudOfflineServer", group=None, daemon=True)
        self.lock = True
        self.task_queue = deque(maxlen=800)
        self.__tasks = TaskRegister()
        # path = os.path.abspath(os.path.dirname(__file__))  # 获取当前脚本绝对路径
        cwd = os.getcwd()
        self.config_task = pd.read_csv(os.path.join(cwd, "conf", "config_task.csv"))
        # 预加载函数映射
        self.function_mapping = self._preload_functions()
        # clear_deque(self.task_queue)

    @logger.catch
    def run(self) -> None:
        logger.info("离线服务开启")
        worker = Thread(target=self.working)
        worker.start()

        # 订阅消息并监听命令
        sub = subscribe_channel(channel=OFFLINE_OPERATION)  # OFFLINE_OPERATION通道 = set_status

        while True:
            item = sub.parse_response()
            # print(item)
            if item[TYPE] == "message":  # 使用pubsub.parse_response()方法，解析的消息的格式是一个列表，包含三个元素：['message', 'channel', data]
                # 若接收到message，则解析
                str1 = item[DATA]
                try:
                    data = ujson.loads(str1)
                    # print(f'json data: {data}')

                    self.__tasks.register(data[TASK], data[ARGS],  # TODO：修改为多线程注册任务
                                          self.task_queue)  # 离线服务传输数据格式必须为task，args两个键。除task外其他参数全部放入args中

                    # 将此处逻辑移至register函数中
                    # if task_existed:
                    #     self.task_queue.appendleft((data[TASK], data[ARGS]))

                except TypeError as e:
                    logger.exception(e)
                # 根据消息的命令执行相关操作
                # print("请求数量：", len(self.task_queue))

    def working(self) -> None:
        """执行业务逻辑"""
        while self.lock:
            # 计时部分1
            time_start = time.time()
            # 工作部分
            try:
                if self.task_queue:
                    print("离线任务队列长度：", len(self.task_queue))
                    if len(self.task_queue) > 800:
                        clear_deque(self.task_queue)
                    else:
                        task = self.task_queue.pop()
                        self.task_factory(task)
            except Exception as e:
                logger.exception(e)

            # 计时部分2
            time_end = time.time()
            time_cost = time_end - time_start
            if time_cost < INTERVAL:
                time.sleep(INTERVAL - time_cost)

    # def task_factory(self, task: Tuple[str, dict]):   # 每次来任务都需要遍历config文件，找到相同task的函数
    #     """动态载入离线方法, 并执行"""
    #
    #     _task = task[0]
    #     _args = task[1]
    #     for _index, row in self.config_task.iterrows():
    #         if row["task"] == _task:
    #             imp = row["location"]
    #             module = imp.split(".")[-1]
    #             fun = row["function"]
    #             dd = __import__(imp, fromlist=[module])  # 动态导入指定路径下的模块，并通过 fromlist 参数确保可以访问到模块下的对象
    #             target_function = getattr(dd, fun, None)  # 从导入的模块中获取对应函数的引用
    #             print(dd)
    #             try:
    #                 if target_function:
    #                     target_function(**_args)
    #                 # loguru.logger.info(f"{fun}执行成功")
    #                 print(f"{dd}执行成功")
    #             except CloudError as e:
    #                 logger.error(f"{fun}执行失败")
    #                 logger.exception(e)
    #             finally:
    #                 self.__tasks.unregister_with_thread(_task, _args)
    #
    #             print(f"---------------{target_function}, {fun}, {dd}")

    def _preload_functions(self) -> Dict[str, Any]:  # TODO：新增 通过预加载函数映射，避免了在每次任务执行时重复遍历配置文件
        """预加载配置中指定的函数到一个字典中"""
        function_mapping = {}
        for _, row in self.config_task.iterrows():
            try:
                imp = row["location"]
                # print(f'{imp}')
                module = imp.split(".")[-1]
                fun = row["function"]
                dd = __import__(imp, fromlist=[module])  # 动态导入指定路径下的模块，并通过 fromlist 参数确保可以访问到模块下的对象
                target_function = getattr(dd, fun, None)  # 从导入的模块中获取对应函数的引用
                print(f'获取{target_function.__name__}函数引用成功')
                function_mapping[row["task"]] = target_function
            except Exception as e:
                logger.error(f"预加载函数 {row['function']} 失败: {e}")
        return function_mapping

    def task_factory(self, task: Tuple[str, dict]):  # TODO：重构 从function_mapping中取函数
        """动态载入离线方法, 并执行"""
        _task = task[0]
        _args = task[1]
        if _task not in self.function_mapping:
            logger.error(f"函数 {_task} 不存在")
            return
        target_function = self.function_mapping[_task]
        try:
            # start = time.time()
            target_function(**_args)
#             end = time.time()
#             print(f"{target_function.__name__}函数执行时长： ", end - start)
            # loguru.logger.info(f"{fun}执行成功")
            print(f"{target_function.__module__}.{target_function.__name__}执行成功")
        except (TimeoutError, RedisError) as e:
            logger.error(f"{target_function.__name__}执行失败")
            logger.exception(e)
        finally:
            self.__tasks.unregister(_task, _args)  # TODO： 修改为多线程
