# -*- coding:utf-8 -*-

import sys
from os import getcwd, path

from loguru import logger

section = "logger"

save_path = path.abspath(path.join(getcwd(), "logs"))
rotation = "500MB"
retention = "30 days"

info_file = path.join(save_path, "log.log")
warn_file = path.join(save_path, "warn.log")
error_file = path.join(save_path, "error.log")


def init() -> None:
    """根据启动命令判断是否开启debug日志模式"""

    try:
        logger.add(
            sys.stdout,
            level="DEBUG",
            filter=lambda m: "DEBUG" in str(m["level"]).upper(),
            enqueue=True,
        )
    except Exception as e:
        pass

    logger.add(
        info_file,
        rotation=rotation,
        enqueue=True,
        retention=retention,
        level="INFO",
        compression="zip",
        filter=lambda m: "INFO" in str(m["level"]).upper(),
    )

    logger.add(
        warn_file,
        rotation=rotation,
        enqueue=True,
        retention=retention,
        level="WARNING",
        compression="zip",
        filter=lambda m: "WARNING" in str(m["level"]).upper(),
    )

    logger.add(
        error_file,
        rotation=rotation,
        enqueue=True,
        retention=retention,
        level="ERROR",
        compression="zip",
    )
