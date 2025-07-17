import time

from .opc_api import OpcuaRequest

INTERVAL = 0.05
COUNT = 10
# opc连接池
OPC_CONNECT = {}


def opcReadMachine(df, host, port, username, password):
    """读取单个机床的所有数据, 返回一个 dict"""

    temp_dict = {}

    # TODO:复用opc连接
    global OPC_CONNECT
    if host in OPC_CONNECT:
        opc_request = OPC_CONNECT[host]
    else:
        opc_request = OpcuaRequest(host, port, username, password)
        OPC_CONNECT[host] = opc_request
    # opc_request.initial()
    #
    # if not opc_request.is_connected():
    #     print("opcReadMachine: OPCUA 连接失败")
    #     return

    start_time = time.time()

    for index, item in df.iterrows():
        node_id = item["Node"]
        key = item["Key"]

        val = opc_request.get_value(node_id)
        # print(f"opcReadMachine_node_id: {node_id} value= {val}")
        if val:
            temp_dict[key] = val
        else:
            t = item["Type"]
            temp_dict[key] = "" if t == "string" else 0

    end_time = time.time()

    # yx_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
    # temp_dict["yx_time"] = str(yx_time)

    time_cost = end_time - start_time
    # print(f"**************opcReadMachine: 读取时间, 耗时: {time_cost}")

    if time_cost < INTERVAL:
        # print(f"**************opcReadMachine: 读取时间过长, 耗时: {time_cost}")
        time.sleep(INTERVAL - time_cost)
    return temp_dict


def get_tool_compensation_to_opc(node, host, port, username, password):
    """读取指定opc节点的数据并返回"""
    # TODO:复用opc连接
    global OPC_CONNECT
    if host in OPC_CONNECT:
        opc_request = OPC_CONNECT[host]
    else:
        opc_request = OpcuaRequest(host, port, username, password)
        OPC_CONNECT[host] = opc_request
    tool_compensation = opc_request.get_value(node)
    return tool_compensation
