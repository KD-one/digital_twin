"""统一导出"""

from datetime import datetime

from .constant import *
from .xml import *


class CloudError(Exception):
    """自定义错误类型"""

    pass


def reduce_program_name(program: str | int):
    """简化程序名称"""
    return (
        str(program)
        .rsplit("/", maxsplit=1)[-1]
        .replace(
            "_MPF",
            "",
        )
        .replace(".MPF", "")
        .replace(".mpf", "")
        .replace(".NC", "")
        .replace(".nc", "")
        .replace("_N_", "")
        # .split("_")[-1]
    )


DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def date_format(date: datetime):
    """格式化时间"""

    return date.strftime(DATE_FORMAT)
