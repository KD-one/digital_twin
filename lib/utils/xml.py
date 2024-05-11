"""xml文件相关操作"""

from typing import List, Optional
from xml.dom.minicompat import NodeList
from xml.dom.minidom import Document, Element

from loguru import logger


def __get_tag_value(els: Document | NodeList[Element] | Element, tag: int | str):
    """获取值"""

    if isinstance(tag, str) and isinstance(els, (Document, Element)):
        return els.getElementsByTagName(tag)
    elif isinstance(tag, int) and isinstance(els, NodeList):
        return els[tag]

    return None


def get_tag_value(document: Document, paths: List[str]):
    """
    获取xml中指定标签中的值
    所有的标签默认获取第一个
    """

    incomplete: Optional[Element] = None

    for tag in paths:
        if incomplete:
            incomplete = incomplete.getElementsByTagName(tag)[0]
        else:
            incomplete = document.getElementsByTagName(tag)[0]

    if incomplete:
        value = str(incomplete.childNodes[0].data)
        return value

    return None


def get_any_tag_value(document: Document, paths: List[str | int]):
    """
    获取任意一个标签值
    path路径中需要指定编号, 且必须是int型
    """

    element: Element | NodeList[Element] | None = None

    for i, tag in enumerate(paths):
        if i == 0:
            element = __get_tag_value(document, tag)
        else:
            if element:
                element = __get_tag_value(element, tag)
            else:
                break

    value = None

    if element and isinstance(element, Element):
        value = str(element.childNodes[0].data)
    elif element and isinstance(element, NodeList):
        value = str(element[0].childNodes[0].data)
    else:
        logger.error(f"字段不存在： {paths}")

    return value


def get_key_name(key: str):
    """处理xml中的高频数据, 获取对应的字段名称"""

    return key.split(".", 2)[0]

# def get_attribute():
#     """获取xml中的name"""
