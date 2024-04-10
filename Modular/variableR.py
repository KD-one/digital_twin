from __future__ import unicode_literals

import pandas as pd
from lib.Config.config import GUI_BOTTOM_BAR, GUI_SETTING
from lib.Interface.redis_api import publish_message


# from main import CHANNEL
# 找到软件系统根目录
# ROOT_FOLDER = "IMS" # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend" # 依赖文件夹
# path_abs = pathlib.Path().absolute() # 当前文件绝对路径
# path_part = path_abs.parts # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0:path_part.index(ROOT_FOLDER)+1]) # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER) # 找到配置文件绝对路径
# sys.path.append(str(path_depend))


# ---------------------------------离线功能1：R变量地址上传--------------------------------------
def VariableRUpload(path: str) -> None:
    df = pd.read_csv(path)
    address = df.loc[0, "Code"]
    address = address[12:14] + address[15:17]
    variable_R = int(address, 16) - 1
    d = {"command": "update", "valueR": str(variable_R)}
    publish_message(GUI_SETTING, str(d))


# ---------------------------------离线功能2：R变量地址下达--------------------------------------
def VariableRDownload(path: str, variable: str) -> None:
    dff = pd.read_csv(path)
    df = dff.drop([0])

    address1 = "R" + str(variable)
    df.loc[0, "Content"] = address1
    variable_R = "{:04x}".format(int(variable) + 1)
    # print(variable_R)
    # variable_R = hex(variable)
    # if(len(variable_R[2:])<4):
    #     variable_data = variable_R[2:]
    #     variable_dataa = variable_data.zfill(4)
    #     print(variable_dataa)
    # else:
    #     variable_dataa = variable_R[2:]
    address = dff.loc[0, "Code"][0:11] + " " + variable_R[0:2] + " " + variable_R[2:4] + dff.loc[0, "Code"][17:23]
    df.loc[0, "Code"] = address
    df.loc[0, "Default"] = dff.loc[0, "Default"]
    df.loc[0, "Key"] = dff.loc[0, "Key"]
    df.to_csv(path, mode="w", sep=",", index=False, header=True)
    data_log = {"command": "update", "text": "R变量修改成功！"}
    publish_message(GUI_BOTTOM_BAR, str(data_log))

# VariableRUpload("C:\\IMS_Turning_Double\\Channel_1\\IMS\\01_Layer_Capture\\Siemens840D\\Write\\redis_to_cnc.csv")
# VariableRDownload("C:\\IMS_Turning_Double\\Channel_1\\IMS\\01_Layer_Capture\\Siemens840D\\Write\\redis_to_cnc.csv",453)
