from __future__ import unicode_literals

import codecs
import datetime
import json
import os
import random
import re
import time
import uuid

import numpy as np
import pandas as pd
import redis
from Config.config import LOW_FREQ, STATIC_INFO
from Interface.mysql_api import delete, insert, select
from Interface.redis_api import publish_message, set_to_redis

path = os.path.abspath(os.path.dirname(__file__))
FILE = os.path.join(path, "backend.xlsx")
### 建立mock表
machine_list = ["NB251", "NB252", "STC600", "STC601", "LX051", "NB251", "NB252", "STC600", "STC601", "LX051"]
machine_type_list = ["五轴加工中心", "车铣复合中心", "车床", "磨床", "钻削中心", "龙门式车床"]
machine_status = ["running", "shutdown", "breakdown", "pausing"]
tool_list = ["12", "34", "67", "15", "10", "76", "59", "23", "61", "316"]
programm_list = [
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_DWED_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2DWEDW2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEDWEP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_264WEDW2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2EDWK2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZADWEDEW_R_X_MPF",
    "/_N_WWDEDWS_DIR/_N_TEMP_WPD/_N_Z130_2643K2_02H_ZAZK_R_X_MPF",
    "/_N_WKS_DIR/_N_TEMP_WPD/_N_Z1WDE_2643K2_02H_ZAZK_R_X_MPF",
]
time_interval = ["day-2hour", "week-1day", "month-3day"]
machine_basic_information = {
    "主轴接口": 3,
    "支持轴数": 4,
    "数控系统": "Simens840D",
    "主轴最大转速": 2300,
    "额定功率": 1500,
    "入厂时间": "2022-05-01",
}
machine_constraints = {
    "最大工件直径": 20,
    "最大工件高度": 20,
    "最大工件重量": 20,
}
machine_tool_magazine = {
    "刀库类型": "集成刀库",
    "刀库容量": 20,
    "刀位允许直径": 20,
    "刀位最大承重": 30,
    "刀位允许长度": 20,
}
machine_cool = {
    "支持冷却类型": "内冷",
    "支持冷却液类型": "5%乳化液",
    "内冷却压力": 200,
}
machine_precision = {
    "精度x": 0.05,
    "精度y": 0.005,
    "精度z": 0.005,
    "精度a": 0.005,
    "精度b": 0.005,
}
machine_power = {
    "主轴功率曲线": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [10000, 10000, 10000, 15000, 10000, 10000, 10000, 15000, 20000]],
}
machine_torque = {
    "主轴扭矩曲线": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [10000, 10000, 10000, 15000, 10000, 10000, 10000, 15000, 20000]],
}
machine_health = {
    "机床体检评分": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [10, 10, 10, 100, 100, 100, 100, 100, 20]],
}
### 默认图形库
pie_list = [
    ["0.1", "0.2", "0.4", "0.1"],
    ["0.2", "0.4", "0.3", "0.1"],
    ["0.2", "0.5", "0.2", "0.1"],
    ["0.3", "0.4", "0.2", "0.1"],
    ["0.2", "0.7", "0.0", "0.1"],
]
finish_list = [
    ["43", "32", "21"],
    ["646", "544", "124"],
    ["44", "1", "0"],
    ["65", "55", "3"],
    ["21", "3", "1"],
]
finish_rate_list = [
    ["0.7", "0.5", "0.5"],
    ["0.6", "0.4", "0.2"],
    ["0.9", "0.5", "0.3"],
    ["0.9", "0.4", "0.3"],
    ["0.8", "0.7", "0.1"],
]
list_seven = [
    ["200.0", "100,0", "200,0", "343.0", "250.0", "112.0", "234.9"],
    ["230.0", "400,0", "240,0", "321.0", "243.0", "156.0", "454.9"],
    ["243.0", "123,0", "780,0", "398.0", "240.0", "113.0", "124.9"],
    ["420.0", "130,0", "300,0", "300.0", "980.0", "123.0", "254.9"],
    ["670.0", "300,0", "500,0", "300.0", "230.0", "145.0", "124.9"],
]
product_list = ["机匣", "细长轴", "轴承外圈"]
product_id = ["WX15736372", "STE78382782", "OIU-9032390"]
product_id_list = ["091123", "324242", "324423"]

data = pd.read_excel(FILE, header=None, engine="openpyxl")
data = pd.DataFrame(data.values.T, columns=data.values.T[0, :])
data = data.drop(index=0)


# 2-1 更新所有机床的OEE
def UpdAllOEE(time_interval: str) -> None:
    dice = random.randint(0, 1)
    pie = [
        {
            "day-4hour": [["running", "shutdown", "breakdown", "pausing"], ["0.1", "0.2", "0.4", "0.1"]],
            "week-1day": [["running", "shutdown", "breakdown", "pausing"], ["0.1", "0.2", "0.4", "0.1"]],
            "month-5day": [["running", "shutdown", "breakdown", "pausing"], ["0.1", "0.2", "0.4", "0.1"]],
        },
        {
            "day-4hour": [["running", "shutdown", "breakdown", "pausing"], ["0.2", "0.1", "0.1", "0.4"]],
            "week-1day": [["running", "shutdown", "breakdown", "pausing"], ["0.05", "0.4", "0.5", "0.05"]],
            "month-5day": [["running", "shutdown", "breakdown", "pausing"], ["0.2", "0.3", "0.3", "0.2"]],
        },
    ]
    sdata = data[data["值类型1"] == 'str("update_all_OEE")']
    temp_dict = {}
    # sdata.iloc[:,6].iloc[0]
    for j in range(sdata.shape[1]):
        if j < 4 or (j + 1) % 2 != 0:
            pass
        else:
            key = str(sdata.iloc[:, j].iloc[0])
            if key != "nan":
                value = eval(str(sdata.iloc[:, j + 1].iloc[0]))
                temp_dict[key] = value
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["pie_list"] = pie[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["pie_list"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


# 2-2
def UpdFinish(time_interval: str) -> None:
    dice = random.randint(0, 1)
    finish = [
        {
            "day-4hour": [["NB251", "STC1600", "LX051", "T1542S"], ["60", "59", "23", "1"]],
            "week-1day": [["NB251", "STC1600", "LX051", "T1542S"], ["600", "599", "231", "12"]],
            "month-5day": [["NB251", "STC1600", "LX051", "T1542S"], ["6077", "591", "258", "126"]],
        },
        {
            "day-4hour": [["NB251", "STC1600", "LX051", "T1542S"], ["89", "77", "60", "23"]],
            "week-1day": [["NB251", "STC1600", "LX051", "T1542S"], ["598", "236", "97", "29"]],
            "month-5day": [["NB251", "STC1600", "LX051", "T1542S"], ["8523", "478", "289", "89"]],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_finish")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["finish_list"] = finish[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["finish_list"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdFinishRate(time_interval: str) -> None:
    dice = random.randint(0, 1)
    finish_rate = [
        {
            "day-4hour": [["NB251", "STC1600", "LX051", "T1542S"], ["0.9", "0.85", "0.8", "0.7"]],
            "week-1day": [["NB251", "STC1600", "LX051", "T1542S"], ["0.9", "0.85", "0.8", "0.7"]],
            "month-5day": [["NB251", "STC1600", "LX051", "T1542S"], ["0.9", "0.85", "0.8", "0.7"]],
        },
        {
            "day-4hour": [["NB251", "STC1600", "LX051", "T1542S"], ["0.95", "0.82", "0.8", "0.68"]],
            "week-1day": [["NB251", "STC1600", "LX051", "T1542S"], ["0.94", "0.81", "0.8", "0.56"]],
            "month-5day": [["NB251", "STC1600", "LX051", "T1542S"], ["0.89", "0.82", "0.8", "0.79"]],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_finish_rate")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["finish_rate_list"] = finish_rate[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["finish_rate_list"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdWholeIndex(time_interval: str) -> None:
    dice = random.randint(0, 1)
    equip_index = [
        {
            "day-4hour": [["running", "shutdown", "breakdown", "pausing"], ["10", "20", "5", "5"]],
            "week-1day": [["running", "shutdown", "breakdown", "pausing"], ["100", "200", "50", "50"]],
            "month-5day": [["running", "shutdown", "breakdown", "pausing"], ["1000", "2000", "500", "500"]],
        },
        {
            "day-4hour": [["running", "shutdown", "breakdown", "pausing"], ["25", "16", "3", "2"]],
            "week-1day": [["running", "shutdown", "breakdown", "pausing"], ["229", "169", "32", "26"]],
            "month-5day": [["running", "shutdown", "breakdown", "pausing"], ["596", "369", "58", "11"]],
        },
    ]
    product = [
        {
            "day-4hour": "10",
            "week-1day": "100",
            "month-5day": "1000",
        },
        {
            "day-4hour": "85",
            "week-1day": "129",
            "month-5day": "2369",
        },
    ]
    product_rate = [
        {
            "day-4hour": "0.48",
            "week-1day": "0.98",
            "month-5day": "0.67",
        },
        {
            "day-4hour": "0.59",
            "week-1day": "0.23",
            "month-5day": "0.98",
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_whole_index")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["equip_index"] = equip_index[dice][time_interval]
        temp_dict["product"] = product[dice][time_interval]
        temp_dict["product_rate"] = product_rate[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["equip_index"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdEnv(time_interval: str) -> None:
    dice = random.randint(0, 1)
    carbon_emissions = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["125.3", "563.3", "85.3", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "223.6", "365.3", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "36.9", "200.0", "343.0", "169.3", "112.0"],
        },
    ]
    carbon_per_money = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["589.3", "100.0", "36.9", "343.0", "59.4", "112.0", "100.0"],
            "month-5day": ["200.0", "639.3", "200.0", "269.3", "250.0", "112.0"],
        },
    ]
    humidity = [
        {
            "day-4hour": ["0.98", "0.25", "0.68", "0.67", "0.97", "0.39"],
            "week-1day": ["0.36", "0.37", "0.47", "0.59", "0.37", "0.76", "0.71"],
            "month-5day": ["0.75", "0.39", "0.73", "0.37", "0.74", "0.98"],
        },
        {
            "day-4hour": ["0.14", "0.678", "0.68", "0.67", "0.74", "0.39"],
            "week-1day": ["0.36", "0.07", "0.47", "0.59", "0.59", "0.76", "0.04"],
            "month-5day": ["0.75", "0.39", "0.78", "0.96", "0.74", "0.98"],
        },
    ]
    temperature = [
        {
            "day-4hour": ["23.9", "32.7", "12.6", "14.7", "22.9", "10.8"],
            "week-1day": ["23.9", "16.9", "29.0", "33.0", "20.0", "11.0", "10.0"],
            "month-5day": ["20.0", "10.0", "20.0", "33.0", "20.0", "12.0"],
        },
        {
            "day-4hour": ["43.9", "32.7", "32.6", "14.7", "22.9", "10.8"],
            "week-1day": ["23.9", "16.9", "19.0", "33.0", "23.0", "11.0", "16.0"],
            "month-5day": ["20.0", "10.0", "29.0", "38.0", "21.0", "12.0"],
        },
    ]
    Electricity_consumption = [
        {
            "day-4hour": [["243.0", "123.0", "780.0", "398.0", "240.0", "113.0"], ["670.0", "300.6", "500.0", "300.0", "230.0", "145.0"]],
            "week-1day": [["243.0", "123.0", "780.0", "398.0", "240.0", "113.0", "124.9"], ["670.0", "300.0", "500.0", "300.0", "230.0", "145.0", "124.9"]],
            "month-5day": [["243.0", "123.0", "780.0", "398.0", "240.0", "113.0"], ["670.0", "300.0", "500.0", "300.0", "230.0", "145.0"]],
        },
        {
            "day-4hour": [["234.0", "123.0", "780.0", "278.0", "240.0", "563.0"], ["567.0", "300.6", "345.0", "279.0", "230.0", "89.0"]],
            "week-1day": [["243.0", "123.0", "780.0", "398.63", "240.0", "113.67", "124.9"], ["346.0", "300.0", "500.0", "764.0", "230.0", "145.0", "124.9"]],
            "month-5day": [["243.0", "123.0", "349.0", "398.0", "167.0", "196.0"], ["670.0", "300.0", "279.0", "300.0", "368.0", "198.0"]],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_env")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["carbon_emissions"] = carbon_emissions[dice][time_interval]
        temp_dict["carbon_per_money"] = carbon_per_money[dice][time_interval]
        temp_dict["humidity"] = humidity[dice][time_interval]
        temp_dict["temperature"] = temperature[dice][time_interval]
        temp_dict["Electricity consumption"] = Electricity_consumption[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["carbon_emissions"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdProduct(time_interval: str) -> None:
    product = {
        "day-4hour": "连杆",
        "week-1day": "连杆",
        "month-5day": "连杆",
    }
    product_id = {
        "day-4hour": "L21",
        "week-1day": "L21",
        "month-5day": "L21",
    }
    product_finish_number = {
        "day-4hour": "65",
        "week-1day": "44",
        "month-5day": "63",
    }
    product_good_rate = {
        "day-4hour": "0.266",
        "week-1day": "0.89",
        "month-5day": "0.98",
    }
    temp_dict = {}
    temp_dict["task"] = str("update_product")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["product"] = product[time_interval]
        temp_dict["product_id"] = product_id[time_interval]
        temp_dict["product_finish_number"] = product_finish_number[time_interval]
        temp_dict["product_good_rate"] = product_good_rate[time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["product"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdProgRank(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    prog_rank = [
        {
            "day-4hour": [["001.spf", "004.spf", "010.spf"], [60, 40, 20]],
            "week-1day": [["001.spf", "004.spf", "010.spf"], [60, 40, 20]],
            "month-5day": [["001.spf", "004.spf", "010.spf"], [60, 40, 20]],
        },
        {
            "day-4hour": [["001.spf", "004.spf", "010.spf"], [400, 59, 58]],
            "week-1day": [["001.spf", "004.spf", "010.spf"], [789, 477, 258]],
            "month-5day": [["001.spf", "004.spf", "010.spf"], [800, 580, 450]],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_programm_rank")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["programm_rank"] = prog_rank[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["programm_rank"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdToolRank(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    tool_rank = [
        {
            "day-4hour": [["1", "14", "48"], [60, 40, 20]],
            "week-1day": [["1", "14", "48"], [60, 40, 20]],
            "month-5day": [["1", "14", "48"], [60, 40, 20]],
        },
        {
            "day-4hour": [["1", "14", "48"], [96, 89, 24]],
            "week-1day": [["1", "14", "48"], [896, 789, 236]],
            "month-5day": [["1", "14", "48"], [9657, 7852, 523]],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_tool_rank")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["tool_rank"] = tool_rank[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["tool_rank"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdLog() -> None:
    dice = random.randint(0, 1)
    log = [
        {"programm_name": "001.SPF", "start_time": "2022-04-22 11:00:00", "end_time": "2022-04-22 12:00:00", "run_time": "60000", "tool": "36"},
        {"programm_name": "007.SPF", "start_time": "2022-04-30 11:00:00", "end_time": "2022-04-30 12:00:00", "run_time": "60000", "tool": "67"},
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_workshop_log")
    try:
        temp_dict["log"] = log[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["log"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdSlice(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    slice = [[[12, "pausing"], [10, "running"], [2, "shutdown"], [4, "breakdown"]], [[11, "pausing"], [2, "running"], [3, "shutdown"], [6, "breakdown"]]]
    temp_dict = {}
    temp_dict["task"] = str("update_equip_slice")
    temp_dict["machine_id"] = str(machine_id)
    temp_dict["machine_name"] = str("LX051")
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["machine_slice"] = slice[dice]
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdMachineEnergy(time_interval: str) -> None:
    dice = random.randint(0, 1)
    rank = [[["数控立车", "加工中心"], [20, 10]], [["数控立车", "加工中心"], [50, 20]]]
    temp_dict = {}
    temp_dict["task"] = str("update_machine_energy")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["energy_rank"] = rank[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["energy_rank"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdEnergyPartion(time_interval: str) -> None:
    dice = random.randint(0, 1)
    energy_partion = [{"running": 68, "shutdown": 25, "breakdown": 7, "pausing": 2}, {"running": 89, "shutdown": 1, "breakdown": 1, "pausing": 9}]
    temp_dict = {}
    temp_dict["task"] = str("update_energy_partion")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["energy_partion"] = energy_partion[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["energy_partion"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdEnergyPartionMachine(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    energy_partion = [{"running": 68, "shutdown": 25, "breakdown": 7, "pausing": 2}, {"running": 89, "shutdown": 1, "breakdown": 1, "pausing": 9}]
    temp_dict = {}
    temp_dict["task"] = str("update_energy_partion_machine")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["energy_partion"] = energy_partion[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["energy_partion"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdCarbonMachine(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    carbon_emissions = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["125.3", "563.3", "85.3", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "223.6", "365.3", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "36.9", "200.0", "343.0", "169.3", "112.0"],
        },
    ]
    carbon_per_money = [
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0", "100.0"],
            "month-5day": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
        },
        {
            "day-4hour": ["200.0", "100.0", "200.0", "343.0", "250.0", "112.0"],
            "week-1day": ["589.3", "100.0", "36.9", "343.0", "59.4", "112.0", "100.0"],
            "month-5day": ["200.0", "639.3", "200.0", "269.3", "250.0", "112.0"],
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_workshop_carbon_emission_machine")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["carbon_emission"] = carbon_emissions[dice][time_interval]
        temp_dict["carbon_per_money"] = carbon_per_money[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["carbon_emission"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdOEEDaily(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    OEE = [
        {
            "2022-04-30": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
            "2022-05-30": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
            "2022-06-30": {"running": 0.6, "shutdown": 0.3, "breakdown": 0.1, "pausing": 0.1},
        },
        {
            "2022-04-29": {"running": 0.7, "shutdown": 0.1, "breakdown": 0.1, "pausing": 0.1},
            "2022-05-30": {"running": 0.6, "shutdown": 0.3, "breakdown": 0.1, "pausing": 0.0},
            "2022-06-30": {"running": 0.5, "shutdown": 0.3, "breakdown": 0.1, "pausing": 0.1},
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_machine_OEE_daily")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["OEE_daily"] = OEE[dice]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["OEE_daily"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdProgTimes(time_interval: str) -> None:
    dice = random.randint(0, 1)
    times = [
        {
            "day-4hour": "69",
            "week-1day": "1852",
            "month-5day": "4846",
        },
        {
            "day-4hour": "68",
            "week-1day": "324",
            "month-5day": "1245",
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_all_prog_times")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["times"] = times[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["times"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdMachineUseRate(time_interval: str, machine_id: str) -> None:
    dice = random.randint(0, 1)
    userate = [
        {
            "day-4hour": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
            "week-1day": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
            "month-5day": {"running": 0.6, "shutdown": 0.2, "breakdown": 0.1, "pausing": 0.1},
        },
        {
            "day-4hour": {"running": 0.2, "shutdown": 0.6, "breakdown": 0.1, "pausing": 0.1},
            "week-1day": {"running": 0.1, "shutdown": 0.7, "breakdown": 0.1, "pausing": 0.1},
            "month-5day": {"running": 0.6, "shutdown": 0.1, "breakdown": 0.1, "pausing": 0.2},
        },
    ]
    temp_dict = {}
    temp_dict["task"] = str("update_machine_use_rate")
    try:
        temp_dict["time_interval"] = str(time_interval)
        temp_dict["machine_id"] = str(machine_id)
        temp_dict["machine_use_rate"] = userate[dice][time_interval]
        j = json.dumps(temp_dict, ensure_ascii=False)
    except KeyError:
        temp_dict["times"] = "时间间隔不正确，请保证时间间隔是day-4hour,week-1day,month-5day之一"
        j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdMachineOEE(UUID: str, machine_id: str, time_interval: str) -> None:
    temp_dict = {}
    temp_dict["task"] = str("ask_for_machine_OEE")
    temp_dict["UUID"] = str(UUID)
    temp_dict["machine_id"] = str(machine_id)
    temp_dict["time_interval"] = str(time_interval)
    temp_dict["pie_list"] = list([["running", "shutdown", "breakdown", "pausing"], pie_list[random.randint(0, 4)]])
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)


def UpdMachine(UUID: str, machine_id: str) -> None:
    temp_dict = {}
    temp_dict["task"] = str("ask_for_machine")
    temp_dict["UUID"] = str(UUID)
    temp_dict["machine_id"] = str(machine_id)
    temp_dict["machine_type"] = str("五轴加工中心")
    temp_dict["running_program"] = str("0002.SPF")
    temp_dict["machine_name"] = str(machine_list[random.randint(0, 9)])
    temp_dict["product"] = str(product_list[random.randint(0, 2)])
    temp_dict["product_id"] = str(product_id_list[random.randint(0, 2)])
    temp_dict["tool"] = str(tool_list[random.randint(0, 9)])
    temp_dict["machine_merchant"] = "斯达拉格"
    temp_dict["power(kW)"] = random.randint(1000, 2000)
    temp_dict["nc_system"] = "Simens840D"
    temp_dict["fault_code"] = "404"
    temp_dict["fault_information"] = "机床未连接"
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(LOW_FREQ, j)
