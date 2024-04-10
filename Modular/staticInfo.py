from __future__ import unicode_literals

import json
from typing import Dict
from xml.dom.minidom import parse

import pandas as pd
from lib.Config.config import MACHINE_CONFIG, STATIC_INFO, get_conf_file
from lib.Interface.mysqlConnector import select_from_single_machine
from lib.Interface.redis_api import publish_message

# path = os.path.abspath(os.path.dirname(__file__))
# FILE = os.path.join(path, "backend.xlsx")

FILE = get_conf_file("backend.xlsx")
### 建立mock表
machine_list = [
    "NB251",
    "NB252",
    "STC600",
    "STC601",
    "LX051",
    "NB251",
    "NB252",
    "STC600",
    "STC601",
    "LX051",
]
machine_type_list = ["五轴加工中心", "车铣复合中心", "车床", "磨床", "钻削中心", "龙门式车床"]
machine_status = ["running", "shutdown", "breakdown", "pausing"]
tool_list = ["12", "34", "67", "15", "10", "76", "59", "23", "61", "316"]
program_list = [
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
    "主轴最大转速": 8000,
    "额定功率": 40,
    "入厂时间": "2022-05-01",
}
machine_constraints = {
    "最大工件直径": 1290,
    "最大工件高度": 1200,
    "最大工件重量": 1400,
}
machine_tool_magazine = {
    "刀库类型": "ATC 刀库",
    "刀库容量": 100,
    "刀位允许直径": 112,
    "刀位最大承重": 35,
    "刀位允许长度": 600,
}
machine_cool = {
    "支持冷却类型": "外冷/内冷",
    "支持冷却液类型": "5%乳化液",
    "内冷却压力": 50,
}
machine_precision = {
    "定位精度": 0.006,
    "重复定位精度": 0.0024,
    "反向差值": 0.002,
    "回转定位精度": 7,
    "回转重复定位精度": 5,
}
machine_power = {
    "主轴功率曲线": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [4000, 4000, 4000, 5000, 6000, 10000, 10000, 15000, 20000]],
}
machine_torque = {
    "主轴扭矩曲线": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [10000, 10000, 10000, 15000, 10000, 10000, 10000, 15000, 20000]],
}
machine_health = {
    "机床体检评分": [[1, 2, 3, 4, 5, 6, 7, 8, 9], [100, 100, 100, 100, 100, 100, 100, 100, 100]],
}
### 默认图形库
pie_list = [
    ["0.1", "0.2", "0.4", "0.1"],
    ["0.2", "0.4", "0.3", "0.1"],
    ["0.2", "0.5", "0.2", "0.1"],
    ["0.3", "0.4", "0.2,", "0.1"],
    ["0.2", "0.7", "0.0", "0.1"],
]
# finish_list = [
#     ["43", "32", "21"],
#     ["646", "544", "124"],
#     ["44", "1", "0"],
#     ["65", "55", "3"],
#     ["21", "3", "1"],
# ]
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
# product_list = ["机匣", "细长轴", "轴承外圈"]
# product_list: list[str] = ["连杆", "连杆", "连杆"]
# product_id = ["WX15736372", "STE78382782", "OIU-9032390"]
product_id_list = ["091123", "324242", "324423"]

data = pd.read_excel(FILE, header=None, engine="openpyxl")
data = pd.DataFrame(data.values.T, columns=data.values.T[0, :])
data = data.drop(index=0)

tool_info = {
    "105": {
        "type": "倒角",
        "blade_number": 3,
    },
    "703": {
        "type": "合金钻头",
        "blade_number": 2,
    },
    "402": {
        "type": "面铣刀",
        "blade_number": 8,
    },
    "D034": {
        "type": "U钻",
        "blade_number": 2,
    },
    "D38": {
        "type": "U钻",
        "blade_number": 2,
    },
    "403": {
        "type": "面铣刀",
        "blade_number": 8,
    },
}


# 临时工件信息
workpiece: Dict[str, Dict[str, str]] = {
    "O2760": {
        # 零件名称
        "product": "L27连杆-80",
        # 零件型号
        "product_id": "Z11.03000-0822-1.I.a",
        # 零件数
        "finished_number": "0",
        # 零件信息
        "product_remain": "加工杆身四周面",
    },
    "O2761": {
        # 零件名称
        "product": "L27连杆-90-2-l",
        # 零件型号
        "product_id": "Z11.03000-0822-1.K.a",
        # 零件数
        "finished_number": "0",
        # 零件信息
        "product_remain": "卧加杆盖, 中段外侧三面",
    },
    "O2762": {
        # 零件名称
        "product": "L27连杆-90-2-r",
        # 零件型号
        "product_id": "Z11.03000-0822-1.K.a",
        # 零件数
        "finished_number": "0",
        # 零件信息
        "product_remain": "卧加杆盖, 中段外侧三面",
    },
    "O2763": {
        # 零件名称
        "product": "L27连杆-90-3-l",
        # 零件型号
        "product_id": "Z11.03000-0822-1.K.a",
        # 零件数
        "finished_number": "0",
        # 零件信息
        "product_remain": "卧加杆盖, 中段哈佛面",
    },
    "O2764": {
        # 零件名称
        "product": "L27连杆-90-3-r",
        # 零件型号
        "product_id": "Z11.03000-0822-1.K.a",
        # 零件数
        "finished_number": "0",
        # 零件信息
        "product_remain": "卧加杆盖, 中段哈佛面",
    },
}


machines_config = get_conf_file(MACHINE_CONFIG)
domTree = parse(machines_config)
rootNode = domTree.documentElement
machine = rootNode.getElementsByTagName("Machine")


def UpdMachineTool(tool: str) -> None:
    """
    4-1 获取刀具信息
    TODO 接口调整, 添加新的入参：机床编号(machine_id)
    1. 根据机床编号区分excel表
    2. 根据刀具名称从excel表中查询刀具信息
    """

    temp_dict = {}
    temp_dict["task"] = str("update_machine_tool")
    temp_dict["tool"] = str(tool)
    detail = ""

    # for i in machine:
    #     machine_id = i.getElementsByTagName("id")[0].childNodes[0].data
    #     rows = select_from_single_machine(
    #         machine_index=machine_id,
    #         table_name="tool_mapping",
    #         column_name=["edge_length", "edge_radius"],
    #         where=f"tool_id = '{tool}'",
    #     )
    #     if rows:
    #         edge_length, edge_radius = rows[0]
    #         detail = f"{detail};刀补长度: {edge_length};刀补半径: {edge_radius}"
    #         break

    ti = tool_info.get(tool)
    if ti:
        tool_type = ti.get("type")
        # blade_number = ti.get("blade_number")
        if tool_type:
            detail = str(tool_type)
        # if not blade_number:
        #     detail = f"{detail};刃数: {blade_number}"

    temp_dict["tool_merchant"] = str("sandvik")
    temp_dict["tool_remain"] = detail

    j = json.dumps(temp_dict, ensure_ascii=False)
    publish_message(STATIC_INFO, j)


def UpdMachineProduct(product: str) -> None:
    """
    4-2 获取零件信息
    TODO 接口需要调整, 添加新的入参: 机床编号(machine_id)、当前正在运行的程序名称(program_running)
    1. 根据机床编号和程序名称查询对应program表, 计算加工完成的零件数量
    2. 根据零件名称和程序名称在excel表中(前期, 后期从MES系统接口中获取)查找对应的零件信息
    """

    # print("product: ", product)

    temp_dict = {}
    program_name = ""
    product_id = ""
    finished_number = ""
    product_remain = ""

    for pro_name, workpiece_info in workpiece.items():
        p = workpiece_info.get("product")
        if p == product:
            program_name = pro_name
            product_id = workpiece_info.get("product_id")
            product_remain = workpiece_info.get("product_remain")
            break

    if program_name:
        # 如果程序名称存在

        finish_list = []
        for i in machine:
            machine_id = i.getElementsByTagName("id")[0].childNodes[0].data
            rows = select_from_single_machine(
                machine_index=machine_id,
                table_name="program",
                column_name=["COUNT(id)"],
                where=f"`name` LIKE '%{program_name}%' AND end_time IS NOT NULL AND run_time > 30",
            )
            if rows:
                finish_list.append(str(rows[0][0]))

        if finish_list:
            temp_dict["finished_number"] = str(max(finish_list))
        else:
            temp_dict["finished_number"] = finished_number

    temp_dict["task"] = str("update_machine_product")
    temp_dict["product"] = product.split("-")[0]
    temp_dict["product_id"] = product_id
    temp_dict["product_remain"] = product_remain

    publish_message(STATIC_INFO, json.dumps(temp_dict, ensure_ascii=False))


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
