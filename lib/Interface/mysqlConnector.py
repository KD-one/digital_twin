from typing import List
from xml.dom.minidom import parse

import mysql.connector
from loguru import logger

from ..Config.config import get_conf_file

# 找到软件系统根目录
# ROOT_FOLDER = "IMS"  # 根文件夹
# DEPEND_FOLDER = "99_Layer_Depend"  # 依赖文件夹
# path_abs = pathlib.Path().absolute()  # 当前文件绝对路径
# path_part = path_abs.parts  # 文件路径截取
# path_root = pathlib.Path().joinpath(*path_part[0 : path_part.index(ROOT_FOLDER) + 1])  # 找到根文件夹路径
# path_depend = path_root.joinpath(DEPEND_FOLDER)  # 找到配置文件绝对路径
# sys.path.append(str(path_depend))
# MACHINES_CONFIG = os.path.join(str(path_depend), "machine_config.xml")


class MysqlConnector:
    def __init__(self):
        self.connectToMysql()

    def connectToMysql(self):
        self.machinestatuslist = []
        self.programlist = []
        self.mysql_connection = []
        self.mysql_index = []

        # self.domTree = parse(MACHINES_CONFIG)
        self.domTree = parse(get_conf_file("machine_config.xml"))
        self.rootNode = self.domTree.documentElement
        self.machine = self.rootNode.getElementsByTagName("Machine")

    def connectToMachine(self, machine_index: str):
        for i in self.machine:
            basic = i.getElementsByTagName("Basic")[0]
            # print("现有机床id为", str(basic.getElementsByTagName("id")[0].childNodes[0].data))
            # print("传入机床id为", str(machine_index))

            machine_id = basic.getElementsByTagName("id")[0].childNodes[0].data
            host = basic.getElementsByTagName("mysql_host")[0].childNodes[0].data
            port = basic.getElementsByTagName("mysql_port")[0].childNodes[0].data
            user = basic.getElementsByTagName("mysql_user")[0].childNodes[0].data
            password = basic.getElementsByTagName("mysql_password")[0].childNodes[0].data
            database = basic.getElementsByTagName("dbname_monitor")[0].childNodes[0].data

            if str(machine_id) == str(machine_index):
                # logger.debug(f"开始连接数据库{host}")
                con_program = mysql.connector.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    database=database,
                )
                # logger.debug(f"{host}数据库连接成功！")
                self.cursor = con_program.cursor()
                self.con = con_program

    def list_to_str(self, lst: List[str]) -> str:
        result = ""
        for i in lst:
            result = result + str(i) + ","
        return result[:-1]

    def fetchMysqlData(self):
        # # print("machine list",len(self.machinestatuslist))
        return self.machinestatuslist, self.programlist

    def fetchMysqlProg(self):
        self.connectToMysql()
        return self.programlist

    def fetchMysqlLog(self):
        self.connectToMysql()
        return self.machinestatuslist

    # def fetchNcProg(self,programName):
    #     countlist=[]
    #     for i in range(15):
    #         con_program = mysql.connector.connect(host=self.row[i + 1][4],
    #                                               port=self.row[i + 1][5],
    #                                               user=self.row[i + 1][6],
    #                                               password=self.row[i + 1][7],
    #                                               database="nc_file",
    #                                               auth_plugin=self.row[i + 1][9])
    #         self.cursor_nc = con_program.cursor()
    #         self.cursor_nc.execute("SELECT COUNT(*) FROM `%s`" % (programName[i]))
    #         nc_count = self.cursor_nc.fetchall()[0][0]
    #         countlist.append(nc_count)
    #     return countlist


def select_from_signle_machine(machine_index: str, table_name: str, column_name: List[str], where: str = "") -> List[tuple]:
    """
    执行MySQL数据库的SELECT操作，从数据库中取出满足条件的项目
    :param table_name:表名，字符串类型，代表想读取哪张表里的数据
    :param column_name:列名，列表类型，每个列表元素都是一个字符串，代表想要读取的列表名
    :param where: 判断条件，默认为空，字符串类型，若为空，则返回表内所有行，若有条件，则返回满足条件的行
    :return:查询结果，List(Tuple)
    """
    # 建立连接
    connector = MysqlConnector()
    # 建立指针
    connector.connectToMachine(machine_index)
    cur = connector.cursor
    con = connector.con
    # 合成SQL语句
    sql = "select " + connector.list_to_str(column_name) + " from " + table_name
    if where:  # 若存在判断条件，则对sql语句增加相应条件
        sql = sql + " where " + where
    # 执行SQL语句
    # print(sql)
    cur.execute(sql)
    # 取出结果
    result = cur.fetchall()
    # 关闭连接
    con.close()
    return result
