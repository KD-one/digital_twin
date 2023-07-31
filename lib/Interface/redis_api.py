from typing import Any

import redis
from pandas import DataFrame
from redis.client import PubSub

from ..Base.singleton import Singleton
from ..Config.config import CONFIG_REDIS


def set_to_redis(key: str, value: Any) -> None:
    """
    设置redis中指定key的值
    :param key:键名
    :param value:具体的值，在python中可以是str，int，float
    :return:无返回值
    """
    worker = RedisWorker()
    worker.singleWrite(key, value)


def get_from_redis(key: str, ptype: str) -> Any:
    """
    从redis中获取指定key的值，并根据需求转化成所需要的python格式
    :param key: 键名
    :param ptype: python数据类型，包括list，str，float，int
    :return: 根据输入的数据类型决定
    """
    worker = RedisWorker()
    return worker.singleRead(key, ptype)


def batch_get_from_redis(to_read: DataFrame) -> dict:
    """
    根据配置从redis中获取指定的批量数据
    :param: to_read: DataFrame格式的配置，index为数据的统一键名，01_Redis Key为Redis的key，01_Redis Type为读取后转化成的python类型
    :return: 将批量读取的数据以字典的形式返回，字典的key为数据的统一键名即index，值为所读取的值
    """
    worker = RedisWorker()
    return worker.batchRead(to_read)


def batch_set_to_redis_with_list(key_list: list, value_list: list) -> None:
    """
    以key_list和value_list的形式批量写入redis
    :param: key_list: 键名列表，value_list: 值列表
    :return: 无
    """
    worker = RedisWorker()
    worker.batchWriteWithList(key_list=key_list, value_list=value_list)


def publish_message(channel: str, message: str) -> int:
    """
    向redis的指定频道发布一条消息
    :param channel:频道名，str
    :param message:信息内容，字符串（常为json字符串）
    :return:返回监听对象的个数
    """
    worker = RedisWorker()
    return worker.publish(channel, message)


def subscribe_channel(channel: str) -> PubSub:
    """
    订阅指定的Redis频道
    :param: channel: 通道名称，字符串类型
    :return: 返回一个订阅指定通道的PubSub对象
    """
    worker = RedisWorker()
    sub = worker.subscribe(channel)
    return sub


class RedisWorker(metaclass=Singleton):
    """该类是Redis操作类，仅操作，无逻辑"""

    def __init__(self):
        # 导入redis连接配置
        redis_host = CONFIG_REDIS["host"]
        redis_port = CONFIG_REDIS["port"]
        redis_db = CONFIG_REDIS["db"]
        redis_password = CONFIG_REDIS["password"]
        # 建立redis连接，自动编解码
        self.__redis_cursor = redis.Redis(host=redis_host, port=redis_port, db=redis_db, password=redis_password, decode_responses=True)

    def batchRead(self, to_read: DataFrame) -> dict:
        """
        用于批量读取的方法
        输入为一个DataFrame，df的index为数据标识，共两列，标题分别是"Redis Type"和"Redis Type"，
        分别代表redis中的键值，和数据的类型
        """
        REDIS_TYPE = "Redis Type"
        REDIS_KEY = "Redis Key"
        CONTENT = "Content"
        pipe = self.__redis_cursor.pipeline()
        for index, row in to_read.iterrows():
            if row[REDIS_TYPE] == "list":
                pipe.lrange(row[REDIS_KEY], 0, -1)
            else:
                pipe.get(row[REDIS_KEY])
        result = pipe.execute()

        result_dic = {}
        n = 0
        for index, row in to_read.iterrows():
            if row[REDIS_TYPE] == "str":
                result_dic[row[CONTENT]] = result[n]
            elif row[REDIS_TYPE] == "float":
                result_dic[row[CONTENT]] = float(result[n])
            elif row[REDIS_TYPE] == "int":
                result_dic[row[CONTENT]] = int(result[n])
            elif row[REDIS_TYPE] == "list":
                result_dic[row[CONTENT]] = [float(x) for x in result[n]]
            n += 1
        return result_dic

    def singleRead(self, key: str, ptype: str) -> Any:
        if ptype == "list":
            result = self.__redis_cursor.lrange(key, 0, -1)
        else:
            result = self.__redis_cursor.get(key)

        if ptype == "str":
            result = result
        elif ptype == "float":
            result = float(result)
        elif ptype == "int":
            result = int(result)
        elif ptype == "list":
            result = [float(x) for x in result]
        return result

    def singleWrite(self, key: str, value: Any) -> None:
        self.__redis_cursor.set(key, value)

    def batchWriteWithList(self, key_list: list, value_list: list) -> None:
        pipe = self.__redis_cursor.pipeline()
        for key, value in zip(key_list, value_list):
            pipe.set(key, value)
        pipe.execute()

    def publish(self, channel: str, message: str) -> int:
        return self.__redis_cursor.publish(channel=channel, message=message)

    def subscribe(self, channel: str) -> PubSub:
        sub = self.__redis_cursor.pubsub()
        sub.subscribe(channel)
        return sub
