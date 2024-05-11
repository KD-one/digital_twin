"""定义全局可用的不变变量"""


# 机床状态
status_list = {
    "0": "shutdown",
    "1": "shutdown",
    "3": "running",
    "2": "pausing",
    "5": "shutdown",
}
status_intro = {
    "2": "暂停",
    "3": "运行中",
    "5": "未连接",
}
