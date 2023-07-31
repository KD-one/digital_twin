from datetime import datetime
from typing import List, Tuple

import numpy as np
import pandas as pd
from lib.Config.config import GUI_BOTTOM_BAR
from lib.Interface.mysql_api import delete, insert, select
from lib.Interface.redis_api import publish_message

"""自适应算法参数配置，用到的只有比例因子，量化因子，最大最小进给倍率"""
SELF_ADAPTIVE_CONFIG = {"no_load_index": 0.05, "load_index": 0.9, "quantification_factor": 1, "scale_factor": 0.5, "maximum_feed_rate": 1.2, "minimum_feed_rate": 1.0, "R_address": ""}

"""初级生产者发送的消息——键值配置"""
STATUS_CHANGE = "状态变化"
CUR_STATUS = "当前状态"
NAME = "程序名称"
TOOL = "刀具编号"
LOAD = "进给轴扭矩"
LINE = "行号"
FRONT = "is_adp_checked"

"""参数学习读取CSV的列名配置"""
# 定义csv数据接口
COL_NAME_OF_TIME = "时间戳"
COL_NAME_OF_TOOL = "刀具编号"
COL_NAME_OF_NC = "行号"
COL_NAME_OF_LOAD = "进给轴扭矩"
COL_NAME_OF_DELTA_TIME = "delta_time"
COL_NAME_OF_NAME = "程序名称"

"""本地设置，1代表新学习得到的参数列表顺序，2代表历史数据库中的参数列表顺序"""
TOOL_1 = 0
TOOL_2 = 2
EMPTY_1 = 1
EMPTY_2 = 3
TARGET_1 = 2
TARGET_2 = 4
TIMES_1 = 3
TIMES_2 = 5

"""进给修调率反馈键值"""
FEED_BACK = "yx_feedadp"


# class AdaptiveProcess(SecondaryProducer):
#     def init_reserved(self):
#         self.__adaptive_reset()  # 自适应参数初始化
#         self.is_active = True  # 自适应开启状态，默认开启，随前端更新
#         self.is_run = False  # 自适应执行状态，reset后为False，init后为True

#     def working(self, msg: dict) -> dict:
#         # 0.首先判断前端是否有消息更新
#         if FRONT in msg.keys():
#             self.is_active = msg[FRONT]  # 根据前端消息更新

#         # 0.特殊情况：若已经开始运行功能，但中途前端要求停止，则强制复位
#         if self.is_run == True and self.is_active == False:
#             self.__adaptive_reset()
#             self.is_run = False

#         # 1.根据状态变化为start，则初始化自适应功能；若状态变化为end，则清空数据缓存
#         # 仅当前端开启状态为True时才能初始化
#         if self.is_active:
#             if msg[STATUS_CHANGE] == "start":
#                 self.__adaptive_init(msg)
#                 self.is_run = True
#             elif msg[STATUS_CHANGE] == "over":
#                 self.__adaptive_reset()
#                 self.is_run = False

#         # 2.若当前自适应已执行，则更新自适应修调
#         if self.is_run:
#             self.__adaptive_update(msg)

#         # -----------------以下三步骤可一直执行，不受功能加载影响----------------------
#         # 3.向redis中写入自适应修调率
#         set_to_redis(key=FEED_BACK, value=self.feed_rate_adp)
#         # 4.向前端发送自适应效率提升结果
#         effi = "%.2f" % (100 * (self.total_effi - 1.0))
#         d = {
#             "command": "update",
#             "efficiency": effi + "%",
#         }
#         publish_message(GUI_TOP_BAR, str(d))
#         # 5.写入新的数据：自适应进给修调率
#         y = {"进给修调率": self.feed_rate_adp}  # 执行工作（抽象）
#         return y

#     def __adaptive_init(self, msg: dict) -> None:
#         # 0.获取程序名称
#         name = msg[NAME]
#         # 1.读取自适应记录
#         where_condition = "program_name='%s' " % name
#         toollist = select(table_name="adp", column_name=["*"], where=where_condition)
#         # 2.加载自适应配置
#         for i in range(len(toollist)):
#             self.learned_load[str(toollist[i][2])] = [toollist[i][3], toollist[i][4]]

#     def __adaptive_reset(self) -> None:
#         # 量化因子和比例因子
#         self.K_E = SELF_ADAPTIVE_CONFIG["quantification_factor"]
#         self.K_U = SELF_ADAPTIVE_CONFIG["scale_factor"]
#         # 最大进给和最小进给
#         self.MAX_FEED_RATE = SELF_ADAPTIVE_CONFIG["maximum_feed_rate"]
#         self.MIN_FEED_RATE = SELF_ADAPTIVE_CONFIG["minimum_feed_rate"]
#         # 实时负载
#         self.current_load = 0.0
#         # 每次的输出进给修调
#         self.feed_rate_adp = 1.0
#         # 计算得到效率提升
#         self.total_count = 0
#         self.total_effi = 1.0
#         # 配置是否加载
#         self.is_adp_configed = False
#         # 学习得到的空载和目标负载
#         self.empty_load = 0.0
#         self.target_load = 0.1
#         self.learned_load = {}

#     def __adaptive_update(self, msg: dict) -> None:
#         # 0.首先取出主轴负载和刀具号
#         load = abs(msg[LOAD])
#         line = str(msg[TOOL])
#         # 1.判断当前行号是否经过学习
#         if line in self.learned_load.keys():
#             # 若经过学习则开始分配变量
#             self.empty_load = self.learned_load[line][0]
#             self.target_load = self.learned_load[line][1]
#             self.current_load = load
#             # 再乘一个比例因子,加上之前的进给量,得到下一个采样循环的进给量
#             self.feed_rate_adp = self.feed_rate_adp + self.K_U * self.__calculateAdjust()
#             # 若修调率超出上下界，则做出限定
#             if self.current_load <= self.empty_load:
#                 self.feed_rate_adp = self.MAX_FEED_RATE
#             elif self.current_load >= 1.3 * self.target_load:
#                 self.feed_rate_adp = self.MIN_FEED_RATE
#             elif self.feed_rate_adp > self.MAX_FEED_RATE:
#                 self.feed_rate_adp = self.MAX_FEED_RATE
#             elif self.feed_rate_adp < self.MIN_FEED_RATE:
#                 self.feed_rate_adp = self.MIN_FEED_RATE
#             else:
#                 self.feed_rate_adp = self.feed_rate_adp
#         else:
#             # 若未经过学习，则直接采用最小进给
#             self.feed_rate_adp = self.MIN_FEED_RATE
#         # 累计效率提升
#         self.total_count += 1
#         self.total_effi = (self.total_effi * (self.total_count - 1) + self.feed_rate_adp) / self.total_count

#     def __calculateAdjust(self):
#         e = self.K_E * (self.current_load - self.target_load) / (self.target_load - self.empty_load)
#         # 计算当前的超功比，并乘一个量化因子
#         if e < -0.2:
#             adjust = 0.005
#         elif e < -0.05:
#             adjust = 0.001
#         elif e < 0.01:
#             adjust = 0
#         elif e < 0.1:
#             adjust = -0.005
#         else:
#             adjust = -0.04
#         # 分为五档，每档有不同的控制调整参数
#         return adjust


# ---------------------------------离线部分：自适应学习算法总函数--------------------------------------
def AdaptiveLearn_SKF(path: str) -> None:
    """
    自适应学习总函数（应用于SKF车削过程），分为以下四步骤：
    1.读取数据+预处理；2.从数据库中获取历史数据；3.结合历史数据进行增量学习；4.写入新参数
    param：path加工档案文件路径
    output：无
    """
    # 0.向前端发送消息，开始自适应加工学习
    data_log = {
        "command": "update",
        "text": "开始自适应加工参数学习：" + path,
    }
    publish_message(GUI_BOTTOM_BAR, str(data_log))
    # 1.读取数据+预处理
    name, toollist1 = AdpPreProcess(path)
    # 2.从数据库中获取历史数据
    where_condition = "program_name='%s' " % name
    toollist2 = select(table_name="adp", column_name=["*"], where=where_condition)
    print("列表2为：", toollist2)
    # # 3.结合历史数据进行增量学习
    if toollist2:
        data = IncrementLearning(toollist1, toollist2)
        print("列表2不为空")
        times = 1
    else:
        data = toollist1
        times = 0
        print("列表2为空")
    # 4.写入新参数
    # 4.1首先删除同行号数据，并生成写入的数据结构
    insert_data = []
    for i in range(len(data)):
        where_condition = "program_name = '%s' and tool_number = %d" % (name, int(data[i][TOOL_1]))
        print("这次得到的data是", data)
        if times == 0:
            insert_data.append((str(name), int(data[i][TOOL_1]), float(data[i][EMPTY_1]), float(data[i][TARGET_1]), 1))
        else:
            data_temp = select(table_name="adp", column_name=["*"], where=where_condition)
            print("得到的datatemp是", data_temp)
            if data_temp:
                insert_data.append((str(name), int(data[i][TOOL_1]), float(data[i][EMPTY_1]), float(data[i][TARGET_1]), int(data_temp[0][TIMES_2]) + 1))
        delete(table_name="adp", where=where_condition)
    times = 1

    # 4.2然后写入新的数据
    insert(table_name="adp", column_name=["program_name", "tool_number", "empty_load", "target_load", "learn_times"], values=insert_data)
    # -1.向前端发送消息，完成自适应加工参数学习
    data_log = {
        "command": "update",
        "text": "完成自适应加工参数学习：" + name,
    }
    publish_message(GUI_BOTTOM_BAR, str(data_log))


# ---------------------------------自适应算法子函数--------------------------------------


def AdpPreProcess(csv_file: str) -> Tuple[str, List[list]]:
    """从文件路径读取数据并进行预处理"""
    data = ReadProcessData(csv_file)
    name, toollist = AnalysisLoadForDiffNC(pd.DataFrame(data))
    return str(name), toollist


def ReadProcessData(file_name: str) -> pd.DataFrame:
    """从CSV文件中读取所需要的数据结构"""
    # 读入数据
    local_data = pd.read_csv(file_name)

    # 读取需要的列，包括时间、刀具编号、行号、主轴负载、程序名称
    t = np.array(local_data[COL_NAME_OF_TIME])
    tool = np.array(local_data[COL_NAME_OF_TOOL])
    tool.astype(int)
    nc = np.array(local_data[COL_NAME_OF_NC])
    nc.astype(int)
    load = np.array(local_data[COL_NAME_OF_LOAD])
    load = np.abs(load)
    name = np.array(local_data[COL_NAME_OF_NAME])
    name.astype(str)
    # print(load)
    # 把日期转换成时间,并计算加工总时长，单位s
    timestamp = np.array([])

    # 将时间戳变成数值
    for i in range(len(t)):
        tmp = datetime.fromisoformat(t[i])
        tmp = tmp.timestamp()
        timestamp = np.append(timestamp, tmp)

    # 计算加工总时长
    t = np.diff(timestamp)
    t = np.append(np.array([0]), t)
    t = t.cumsum()

    local_data = pd.DataFrame({COL_NAME_OF_TIME: t, COL_NAME_OF_TOOL: tool, COL_NAME_OF_NC: nc, COL_NAME_OF_LOAD: load, COL_NAME_OF_NAME: name})

    # 输出数据：DataFrame, columns:4, rows:depends
    return local_data


def AnalysisLoadForDiffNC(data: pd.DataFrame) -> Tuple[str, List[list]]:
    """根据不同行号分析负载"""
    # 预处理时间
    temp = np.diff(np.array(data[COL_NAME_OF_TIME]))
    data[COL_NAME_OF_DELTA_TIME] = np.append(np.array([0]), temp)
    # 根据行号1聚类
    group = data.groupby(COL_NAME_OF_TOOL)
    nc_limit = CalculateLoad(group, COL_NAME_OF_TOOL)
    # print('NC1的学习结果是', nc_limit)
    return ncProcess(data[COL_NAME_OF_NAME]), nc_limit


def CalculateLoad(DataFrame: pd.DataFrame, col_NAME_OF_TOOL: str) -> List[list]:
    """计算目标负载，双通道立车算法"""
    # DataFrame 是一个已经经过排序的数据框
    nc_limit = []
    for i in range(0, len(list(DataFrame))):
        grouped_data = list(DataFrame)[i][1]

        # 提取data中的信息
        dt = np.array(grouped_data[COL_NAME_OF_DELTA_TIME])
        nc = np.array(grouped_data[col_NAME_OF_TOOL])
        load = np.array(grouped_data[COL_NAME_OF_LOAD])

        index = np.argsort(load)
        load_arg = load[index]
        dt_arg = dt[index]
        t_arg = dt_arg.cumsum()

        # 目标负载：按90%的时间长度截取目标负载
        index = np.array(np.where(t_arg <= 0.9 * t_arg.max()))
        if len(list(index[0])) == 0:
            c_upper = 1
        else:
            c_upper = max(load_arg[index.max()], 1)
        # 空载负载
        if (0.2 * c_upper) >= (c_upper - 4.0):
            c_lower = 0.2 * c_upper
        else:
            c_lower = c_upper - 4.0
        # 打包
        nc_limit.append([nc[0], c_lower, c_upper])
    return nc_limit


def ncProcess(narray: pd.Series) -> str:
    """求名称众数"""
    series = np.array(narray)
    series_info = ["-1" for i in range(len(series))]
    series_times = -1 * np.ones((len(series), 1))
    series_info_num = 0
    series.astype(str)

    for i in range(0, len(series) - 1):
        flag = 0
        while flag != 1:
            if series[i] == series_info[series_info_num]:
                series_times[series_info_num] = series_times[series_info_num] + 1
                flag = 1
            elif series_info[series_info_num + 1] == str(-1):
                series_info[series_info_num + 1] = series[i]
            else:
                series_info_num = series_info_num + 1
        series_info_num = 0
    series_times = series_times.tolist()
    max_index = series_times.index(max(series_times))
    zhongshu = series_info[max_index]
    return zhongshu


def IncrementLearning(data1: List[list], data2: List[tuple]) -> List[list]:
    """增量学习"""
    # data1:list of list, new learning result
    # data2:list of tuple, original learning result
    for i in data1:
        for j in data2:
            if int(i[TOOL_1]) == int(j[TOOL_2]):
                if (int(j[TIMES_2])) >= 10:
                    # 若历史数据中该行号学习次数达到10次，则不再学习，使用历史负载
                    i[EMPTY_1] = float(j[EMPTY_2])
                    i[TARGET_1] = float(j[TARGET_2])
                else:
                    if float(i[EMPTY_1]) >= float(j[EMPTY_2]):
                        # 若同一标识下，新学负载高于历史负载，则增量
                        i[EMPTY_1] = 0.75 * float(i[EMPTY_1]) + 0.25 * float(j[EMPTY_2])
                        i[TARGET_1] = 0.75 * float(i[TARGET_1]) + 0.25 * float(j[TARGET_2])
                    elif float(i[EMPTY_1]) < float(j[EMPTY_2]):
                        # 若同一标识下，新学负载低于历史负载，则使用历史负载
                        i[EMPTY_1] = float(j[EMPTY_2])
                        i[TARGET_1] = float(j[TARGET_2])
            else:
                # 若新学数据无历史记录，则使用新学负载
                pass
    return data1
