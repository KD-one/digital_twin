from __future__ import unicode_literals

import json

import pandas as pd
from lib.Config.config import STATIC_INFO, get_conf_file
from lib.Interface.redis_api import publish_message

# path = os.path.abspath(os.path.dirname(__file__))
# FILE = os.path.join(path, "backend.xlsx")

FILE = get_conf_file("backend.xlsx")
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
    "机床体检评分": [["2022-06-01", "2022-06-02", "2022-06-03", "2022-06-04", "2022-06-05", "2022-06-06", "2022-06-07", "2022-06-08", "2022-06-09"], [10, 10, 10, 100, 100, 100, 100, 100, 20]],
}
### 默认图形库
pie_list = [
    ["0.1", "0.2", "0.4", "0.1"],
    ["0.2", "0.4", "0.3", "0.1"],
    ["0.2", "0.5", "0.2", "0.1"],
    ["0.3", "0.4", "0.2,", "0.1"],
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


# 4-1
def UpdMachineTool(tool: str) -> None:
    temp_dict = {}
    temp_dict["task"] = str("update_machine_tool")
    temp_dict["tool"] = str(tool)
    temp_dict["tool_merchant"] = str("sandvik")
    temp_dict["tool_remain"] = str("保留信息")
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(STATIC_INFO, j)


# 4-2
def UpdMachineProduct(product: str) -> None:
    temp_dict = {}
    temp_dict["task"] = str("update_machine_product")
    temp_dict["product"] = str(product)
    temp_dict["product_id"] = str("484646")
    temp_dict["finished_number"] = str("213")
    temp_dict["product_remain"] = str("保留信息")
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(STATIC_INFO, j)


# 4-3
def UpdMachineInfo(machine_id: str) -> None:
    temp_dict = {}
    temp_dict["task"] = str("update_machine_information")
    temp_dict["machine_id"] = str(machine_id)
    temp_dict["machine_basic_information"] = dict(machine_basic_information)
    temp_dict["machine_constraints"] = dict(machine_constraints)
    temp_dict["machine_tool_magazine"] = dict(machine_tool_magazine)
    temp_dict["machine_cool"] = dict(machine_cool)
    temp_dict["machine_precision"] = dict(machine_precision)
    temp_dict["machine_power"] = dict(machine_power)
    temp_dict["machine_torque"] = dict(machine_torque)
    temp_dict["machine_health"] = dict(machine_health)
    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(STATIC_INFO, j)
