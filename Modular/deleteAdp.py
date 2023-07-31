from lib.Config.config import GUI_BOTTOM_BAR
from lib.Interface.mysql_api import delete
from lib.Interface.redis_api import publish_message


def DeleteAdp(name: str):
    where_condition = f'program_name="{name}"'
    delete(table_name="adp", where=where_condition)

    data_log = {"command": "update", "text": "删除成功！"}
    publish_message(GUI_BOTTOM_BAR, str(data_log))
