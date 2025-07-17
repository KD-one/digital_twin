from typing import Any, List, Tuple, Union

import mysql.connector
from lib.Config.config import CONFIG_MYSQL

host = CONFIG_MYSQL["host"]
port = CONFIG_MYSQL["port"]
user = CONFIG_MYSQL["user"]
password = CONFIG_MYSQL["password"]
database = CONFIG_MYSQL["dbname_monitor"]
auth_plugin = CONFIG_MYSQL["auth_plugin"]


# 根据配置建立MySQL连接
def __connect() -> mysql.connector.MySQLConnection:
    cnx = mysql.connector.connect(host=host, port=port, user=user, password=password, database=database,
                                  auth_plugin=auth_plugin)
    return cnx


# 将list中的字符串元素用","相连，最后一位没有","
def __list_to_str(lst: List[str]) -> str:
    result = ""
    for i in lst:
        result = result + str(i) + ","
    return result[:-1]


# 生成一个用于充当占位符的长字符串，占位符为"%s"，分隔符为","
def __generate_placeholder(num: int) -> str:
    result = ""
    for i in range(num):
        result = result + "%s,"
    return result[:-1]


# 将list中的元素转换成占位符模式，即"元素=%s,"
def __list_set_str(lst: List[str]) -> str:
    result = ""
    for i in lst:
        result = result + str(i) + "=%s,"
    return result[:-1]


def exists_table(table_name: str) -> bool:
    try:
        # 建立连接
        con = __connect()
        # 建立指针
        cur = con.cursor()
        # 使用INFORMATION_SCHEMA.TABLES来查询表是否存在
        cur.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = %s AND table_name = %s
            """,
            (database, table_name)
        )

        # 获取查询结果
        result = cur.fetchone()[0]

        # 如果结果大于0，则表存在
        return result > 0

    except Exception as e:
        print(f"Error occurred: {e}")
        return False
    finally:
        # 关闭游标
        con.close()


def select(table_name: str, column_name: List[str], where: str = "") -> List[tuple]:
    """
    执行MySQL数据库的SELECT操作，从数据库中取出满足条件的项目
    :param table_name:表名，字符串类型，代表想读取哪张表里的数据
    :param column_name:列名，列表类型，每个列表元素都是一个字符串，代表想要读取的列表名
    :param where: 判断条件，默认为空，字符串类型，若为空，则返回表内所有行，若有条件，则返回满足条件的行
    :return:查询结果，List(Tuple)
    """
    # 建立连接
    con = __connect()
    # 建立指针
    cur = con.cursor()
    # 合成SQL语句
    sql = "select " + __list_to_str(column_name) + " from " + table_name
    if where:  # 若存在判断条件，则对sql语句增加相应条件
        sql = sql + " where " + where
    # 执行SQL语句
    cur.execute(sql)
    # 取出结果
    result = cur.fetchall()
    # 关闭连接
    con.close()
    return result


def insert(table_name: str, column_name: List[str], values: Union[Tuple[Any, ...], List[Tuple[Any, ...]]]) -> None:
    """
    执行MySQL数据库的INSERT INTO操作，向指定表，指定列中写入指定的值
    :param table_name:表名，字符串类型，代表想要向哪张表写入数据
    :param column_name:列名，列表类型，每个列表元素都是一个字符串，代表想要读写入的列表名
    :param values:写入值，有两种情况，若值为元组类型即Tuple[Any]，则执行的是写入一条记录，若值为元组列表，即List[Tuple[Any]]]，则执行写入多条记录
    :return:无返回值
    """
    # 建立连接
    con = __connect()
    # 建立指针
    cur = con.cursor()
    # 合成SQL语句
    sql = "insert into " + table_name + " (" + __list_to_str(column_name) + ") values (" + __generate_placeholder(
        len(column_name)) + ")"
    # 分情况执行SQL语句
    if type(values) == tuple:  # 若values为元组，则只需写入一条记录
        cur.execute(sql, values)
    elif type(values) == list:  # 若values为列表，则需要写入多条记录
        cur.executemany(sql, values)
    # 执行任务
    con.commit()
    # 关闭连接
    con.close()


def update(table_name: str, column_name: List[str], values: Tuple[Any, ...], where: str) -> None:
    """
    执行MySQL数据库的UPDATE操作，用于向指定表更新表中已存在的记录
    :param table_name:表名，字符串类型，代表想要更新向哪张表的数据
    :param column_name:列名，列表类型，每个列表元素都是一个字符串，代表想要更新的列表名
    :param values:写入值，为元组类型即Tuple[Any]，代表即将写入的一条记录，
    :param where:判断条件，字符串类型，不可为空，代表更新哪些行的查询条件
    :return:无返回值
    """
    # 建立连接
    con = __connect()
    # 建立指针
    cur = con.cursor()
    # 合成SQL语句
    sql = "update " + table_name + " set " + __list_set_str(column_name) + " where " + where
    # 执行SQL语句
    cur.execute(sql, values)
    # 执行任务
    con.commit()
    # 关闭连接
    con.close()


def delete(table_name: str, where: str) -> None:
    """
    执行MySQL数据库的DELETE操作，用于删除表中满足条件的行
    :param table_name:表名，字符串类型，代表想要从向哪张表中删除数据
    :param where:判断条件，字符串类型，代表删除哪些行的查询条件，若为空则删除所有行
    :return:无返回值
    """
    # 建立连接
    con = __connect()
    # 建立指针
    cur = con.cursor()
    # 合成SQL语句
    sql = "delete from " + table_name + " where " + where
    # 执行SQL语句
    cur.execute(sql)
    # 执行任务
    con.commit()
    # 关闭连接
    con.close()

# ---------------------------------------测试代码------------------------------------------------
# print(select(table_name="tool", column_name=["pro_id", "number"]))
# print(select(table_name="tool", column_name=["pro_id", "number"],  where="id = 22"))
# insert(table_name="adp", column_name=["program_name", "tool_number", "empty_load", "target_load"],
#        values=("001.spf", 556, 0.34, 5.6))
# insert(table_name="adp", column_name=["program_name", "tool_number"],
#        values=("005.spf", 557, ))
# insert(table_name="adp", column_name=["program_name", "tool_number", "empty_load", "target_load"],
#        values=[("001.spf", 556, 0.34, 5.6), ("002.spf", 556, 0.34, 5.6), ("003.spf", 556, 0.34, 5.6)])
# update(table_name="adp", column_name=["empty_load", "target_load"], values=(0.36, 5.9), where="id=35")
# delete(table_name="adp", where="id>31")
# delete(table_name="adp", where="id=31")
# print(select(table_name="program", column_name=["MAX(id)"])[0][0])
