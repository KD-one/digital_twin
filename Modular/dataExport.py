import os
from pickle import TRUE

import pandas as pd
from lib.Config.config import GUI_BOTTOM_BAR
from lib.Interface.mysql_api import select
from lib.Interface.redis_api import publish_message


# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend"  # 依赖文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER)  # 找到配置文件绝对路径
# sys.path.append(str(path_depend))


def DataExport(path: str) -> None:
    # 查询数据库相应记录，返回元组列表
    # where_condition = 'name=\"%s\"'% (pro_name)
    try:
        pro_data = select(table_name='program', column_name=['start_time', 'name', 'run_time', 'max_line', 'adp_ratio'])

        # 将元组列表转化为DataFrame，剔除异常值
        df = pd.DataFrame(pro_data)
        df.columns = ['start_time', 'name', 'time', 'line', 'ratio']
        df = df.dropna(subset=['time'])
        df = df.drop(df[df['time'] < 10].index)
        # 重置行索引
        df1 = df.reset_index(drop=TRUE)

        # 进行切片操作
        slice = []
        j = 0
        sum = df1.loc[0, 'time']
        pro_name = df1.loc[0, 'name']
        for i in range(1, df1.shape[0]):
            if df1.loc[i, 'name'] == pro_name:
                if df1.loc[i, 'line'] >= df1.loc[i - 1, 'line']:
                    sum += df1.loc[i, 'time']
                else:
                    slice.append((j, i - 1, sum))
                    j = i
                    sum = df1.loc[j, 'time']
            else:
                slice.append((j, i - 1, sum))
                j = i
                sum = df1.loc[j, 'time']
                pro_name = df1.loc[j, 'name']
        slice.append((j, i, sum))

        # 添加运行时间的新列
        new_data = []
        for item in slice:
            program = df1.loc[item[0], 'name']
            start_time = df1.loc[item[0], 'start_time']
            run_time = item[2]
            adp = 0
            for i in range(item[0], item[1] + 1):
                if df1.loc[i, 'ratio'] != 0:
                    adp = 1
                    break
            new_data.append((program, start_time, run_time, adp))
        df_new = pd.DataFrame(new_data)

        # 写入csv
        file_list = os.listdir(path)
        name = "channel1record"
        while name + ".csv" in file_list:
            name += "_1"
        path = path + '/' + name + '.csv'
        # print(path)
        df_new.columns = ['程序名称', '开始时间', '运行时间', '自适应开启状态']
        df_new.to_csv(path, mode='a', header=True, index=False)

        # 向前端发送成功的消息
        data_log = {
            'command': "update",
            'text': "导出成功！"
        }
        publish_message(GUI_BOTTOM_BAR, str(data_log))

    except Exception as e:
        print('Error', e)
        # 向前端发送成功的消息
        data_log = {
            'command': "update",
            'text': "导出异常!" + str(e)
        }
        publish_message(GUI_BOTTOM_BAR, str(data_log))

#     print(new_data)
#     print(df)
#     print(slice)

# DataExport('C:\\Users\\SJTU\\Desktop\\新建文件夹 (2)')
