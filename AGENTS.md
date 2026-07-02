# AGENTS.md

## 基本工作规则

- 默认用中文回复，表达简洁、可复制。
- 动手改代码前，先说明计划和将涉及的文件。
- 执行命令前，先说明命令目的。
- 不胡编路径、配置、接口和运行方式；不确定时先读本地文件确认。
- 不泄露密钥和敏感信息。`config.ini`、`conf/machine_config_600.xml` 中包含数据库、Redis、OPC 等连接字段，写说明或回复时不要抄出真实密码。
- 当前项目主要是 Windows/Python 运行环境，路径和启动脚本按 Windows 写法组织。

## 项目定位

这是“活塞头数字孪生大屏”的后端/数据服务项目，负责从机床 Redis、MySQL、OPC UA、HTTP 设备接口和本地配置文件读取数据，整理后通过 Redis Pub/Sub 推送给前端大屏。

项目没有发现 `requirements.txt` 或 `pyproject.toml`。已在源码中确认使用的主要依赖包括：

- `pandas`
- `numpy`
- `requests`
- `redis`
- `mysql-connector-python`
- `opcua`
- `loguru`
- `psutil`
- `ujson`

## 目录结构

- `main.py`：主入口。当前启动 `Structured.offlineServer.OfflineServer`，并调用 `Modular.lowFreqFresh.start_alarm_listeners()`。
- `high.py`：高频服务入口。启动 `Structured.highFreq.HighFreq`，并用 `ProcessManager` 监控子进程。
- `cloud.bat`：Windows 启动脚本，从 `config.ini` 的 `[start]` 读取 Python 和脚本路径，后台启动 `high.py` 与 `main.py`。
- `config.ini`：全局配置，包含 Redis、MySQL、XML 配置文件名、Redis 通道名、启动路径等。不要在文档或回复中复制密码值。
- `README.txt`：历史说明。提到当前 `highFreq.py` 与 `lowFreqFresh.py` 默认都通过 Redis 获取机床数据；后缀 `3.0` 的高频文件用于一期 6000/8000 机床走 OPC 的历史/备选逻辑。
- `Structured/`：常驻服务层。
  - `offlineServer.py`：离线任务服务，订阅 Redis 命令，按配置动态调用业务函数。
  - `highFreq.py`：高频数据采集服务，循环读取机床、机器人、AGV 等数据并发布。
  - `highFreq3.0.py`、`highFreq_test*.py`：历史或测试变体，修改主逻辑前先确认实际入口是否引用。
- `Modular/`：业务函数层。
  - `lowFreqFresh.py`：低频统计、OEE、能耗、碳排、环境、排行、机床详情、报警转发等主业务。
  - `staticInfo.py`：静态信息、刀具、产品、机床资料相关推送。
  - `dataExport.py`：导出数据库加工记录为 CSV，并通过前端底栏通道反馈。
  - `variableR.py`：R 变量地址上传/下达。
  - `deletePro.py`、`deleteAdp.py`：删除数据库记录并反馈前端。
- `lib/Config/config.py`：读取 `config.ini`，导出 `CONFIG_REDIS`、`CONFIG_MYSQL`、各 Redis 通道名、`MACHINE_CONFIG`、`API_CONFIG`、`get_conf_file()`。
- `lib/Interface/`：外部系统接口封装。
  - `redis_api.py`：全局 Redis 读写、批量读写、发布、订阅；`RedisWorker` 是单例。
  - `redisConnector.py`：按机床配置连接各机床 Redis，按 `API_config.xml` 读取高频字段。
  - `mysql_api.py`：连接 `config.ini` 中的 MySQL，提供通用 `select/insert/update/delete`。
  - `mysqlConnector.py`：按 `machine_config_600.xml` 中每台机床的 MySQL 配置查询单机数据。
  - `opc_api.py`、`opcConnector.py`：OPC UA 连接、读节点、写节点、调用方法。
  - `logger.py`：初始化 loguru 日志，输出到 `logs/log.log`、`logs/warn.log`、`logs/error.log`。
- `lib/utils/`：XML 读取、常量、程序名简化、日期格式化等辅助函数。
- `conf/`：配置和 mock 数据。
  - `machine_config_600.xml`：当前 `config.ini` 指向的机床配置文件。
  - `API_config.xml`：高频字段 API 映射。
  - `config_task.csv`：离线任务名到 Python 函数的映射。
  - `machineId_tableName_mapping.csv`：机床 ID 到数据库表名/代号映射。
  - `opc_to_redis.csv`：OPC 节点到高频字段 Key 的映射。
  - 多个 `mock_*.csv`：低频/静态业务使用的基础数据或模拟数据。
- `bin/`：Windows 二进制和 DLL，包括 Fanuc Fwlib、redis-cli、状态控制 txt 等。通常不要改动。
- `logs/`、`bin/logs/`：运行日志目录。
- `*.ipynb`：测试/调试笔记本，不是服务入口。

## 运行方式

常见启动方式：

```bat
cloud.bat
```

`cloud.bat` 会读取 `config.ini` 中 `[start]` 的：

- `python_server`
- `script_server`
- `python_high_server`
- `script_high_server`

然后分别启动：

- 高频服务：`high.py`
- 主/离线服务：`main.py`

也可以手动运行：

```powershell
python high.py
python main.py
```

注意：`config.ini` 的 `[start]` 里写的是一组历史/部署路径，当前工作目录是 `C:\Users\17624\Desktop\活塞头数字孪生大屏\server_3.0\server`。如果启动失败，先核对 `config.ini` 中 Python 解释器和脚本路径是否匹配当前机器。

## 主流程

### 高频数据

入口链路：

```text
high.py
  -> ProcessManager.registry(HighFreq)
  -> Structured.highFreq.HighFreq.run()
  -> RedisConnector.get_data_from_single_machine()
  -> publish_message(HIGH_FREQ, json)
```

`Structured/highFreq.py` 的核心逻辑：

- 读取 `conf/machine_config_600.xml` 获取所有 `Machine`。
- 按机器数量和 CPU 数拆分多进程。
- 每个子进程循环读取分配到的机床。
- 对每台机床：
  - 用 `RedisConnector` 按 `HighFreq` 节点读取 Redis 数据。
  - 追加 `task: update`。
  - 根据 `Setting.axis_bias_*` 对 `x_pos/y_pos/z_pos/a_pos/b_pos/c_pos` 做偏置。
  - 发布到 `config.ini` 的 `[channel].high_freq` 通道。
- 额外启动机器人和 AGV 数据采集进程，采集结果也以 `task: update` 发布到高频通道。
- `get_stacker_data()` 存在，但当前 `run()` 中未启动。

`RedisConnector.redisReadMachine()` 的字段来源：

- `conf/API_config.xml` 中 `API name="highFreq"` 的字段决定输出 key。
- 每个字段值形如 `redis_xxx.type`，先到机床 XML 的 `HighFreq` 节点找 Redis key，再读 Redis。
- 如果 `HighFreq` 没有对应字段，会尝试从该机床 `Static` 节点取静态值。
- `status` 会通过 `lib.utils.constant.status_list` 映射为前端状态字符串。

### 主/离线服务

入口链路：

```text
main.py
  -> OfflineServer
  -> subscribe_channel(OFFLINE_OPERATION)
  -> conf/config_task.csv
  -> Modular.lowFreqFresh.* 业务函数
  -> publish_message(LOW_FREQ 或其他前端通道, json)
```

`main.py` 当前只注册 `OfflineServer`，高频注册被注释。它还调用 `start_alarm_listeners()`。

`Structured/offlineServer.py` 逻辑：

- 订阅 `config.ini` 中 `[channel].offline_operation`，当前配置名为 `set_status`。
- 期望收到 JSON，格式为：

```json
{
  "task": "set_all_OEE",
  "args": {
    "time_interval": "day-4hour"
  }
}
```

- `TaskRegister` 用 `task + machine_id` 去重，防止同类任务堆积。
- 任务进入 `deque(maxlen=800)`。
- 后台 `working()` 循环弹出任务。
- `_preload_functions()` 启动时读取 `conf/config_task.csv`，把任务名预加载为函数引用。
- `task_factory()` 从映射中取函数并执行 `target_function(**args)`。

### 低频业务

`Modular/lowFreqFresh.py` 是最大业务模块，职责包括：

- OEE 和状态占比：`UpdAllOEE`、`UpdMachineOEE`、`UpdOEEDaily`
- 完成数、完成率、综合指标：`UpdFinish`、`UpdFinishRate`、`UpdWholeIndex`
- 环境：`UpdEnv`、`UpdMachineEnv`
- 产品、程序排行、刀具排行：`UpdProduct`、`UpdProgRank`、`UpdToolRank`
- 日志、切片、程序次数、使用率：`UpdLog`、`UpdSlice`、`UpdProgTimes`、`UpdMachineUseRate`
- 能源和碳排：`UpdMachineEnergy`、`UpdEnergyPartion`、`UpdEnergyPartionMachine`、`UpdCarbonMachine`
- 机床详情和刀具寿命：`UpdMachine`、`UpdMachineToolLife`
- 机床上下线状态：`UpdMachineOnlineOffline`

模块加载时会读取：

- `conf/tool_mapping_config.csv`
- `conf/mock_machine_status_mapping.csv`
- `conf/mock_workpiece.csv`
- `conf/workpiece_forward_backward.csv`
- `conf/machineId_tableName_mapping.csv`
- `conf/machine_config_600.xml`

重要约定：

- `MACHINE_ID_LIST` 会从 XML 中取全部机床，再移除一期三台：`801022`、`801014`、`801020`。因此多数“全机床统计”只统计产线剩余 5 台。
- `COLLECT_DATA_PLACE = 801103` 表示采集程序部署机床位置的固定业务常量。
- 时间区间字符串常见格式为 `day-4hour`、`week-1day`、`month-5day`，多个函数依赖 `__check_time_interval()` 与 `__get_workday_time()`。
- 低频结果一般发布到 `LOW_FREQ` 通道，消息是 JSON 字符串，包含 `task` 字段。

### 报警监听

`main.py` 调用 `Modular.lowFreqFresh.start_alarm_listeners()`。

当前实现：

- 为每台机床创建 `AlarmListener` 线程。
- 线程订阅传入的通道。
- 当前传入的是 `LOW_FREQ` 通道。
- 当收到 JSON 且 `task == "warning_data"`、`message == "warning start"` 时，组装包含 `machine_id`、`machine_name`、`timestamps`、`tools` 的消息，再发布到 `LOW_FREQ`。

修改报警逻辑时要特别注意是否会在同一通道内自发自收、重复转发。

## 当前机床配置概览

`conf/machine_config_600.xml` 当前有 8 台机床：

| id | name | type |
| --- | --- | --- |
| 801022 | H6000 | 四轴卧式加工中心 |
| 801014 | NHM6300 | 四轴卧式加工中心 |
| 801020 | H8000 | 四轴卧式加工中心 |
| 801101 | VNL125SK | VNL125SK立式车床 |
| 801102 | VNL125HK-1 | VNL125HK立式车床 |
| 801103 | VNL125HK-2 | VNL125HK立式车床 |
| 801104 | TK6513-1 | TK6513镗床 |
| 801105 | TK6513-2 | TK6513镗床 |

单个 `Machine` 的主要 XML 节点：

- `Basic`：机床 ID、图片、MySQL、Redis、OPC 等连接字段。
- `Static`：机床静态展示字段，如名称、类型、编号、厂商、功率。
- `HighFreq`：高频 Redis key 配置。
- `Setting`：轴偏置配置。

`conf/machineId_tableName_mapping.csv` 将机床 ID 映射到表名/代号：

- `801022 -> 6000`
- `801014 -> 6300`
- `801020 -> 8000`
- `801101 -> m3`
- `801102 -> m2`
- `801103 -> m1`
- `801104 -> m5`
- `801105 -> m4`

## Redis 通道约定

通道名由 `config.ini` 的 `[channel]` 提供，代码通过 `lib.Config.config` 导出常量。

主要通道：

- `HIGH_FREQ`：高频实时数据。
- `LOW_FREQ`：低频统计、机床详情、报警转发等。
- `STATIC_INFO`：静态信息、刀具、产品、机床资料等。
- `OFFLINE_OPERATION`：前端/外部命令输入通道，当前配置名为 `set_status`。
- `GUI_BOTTOM_BAR`、`GUI_TOP_BAR`、`GUI_STREAM_GRAPH`、`GUI_SETTING`：GUI 提示或设置相关通道。

不要在业务函数里硬编码通道字符串，优先从 `lib.Config.config` 导入常量。

## 离线任务映射

`conf/config_task.csv` 决定前端任务名到函数的映射。当前主要任务包括：

- `set_all_OEE -> Modular.lowFreqFresh.UpdAllOEE`
- `set_finish -> Modular.lowFreqFresh.UpdFinish`
- `set_finish_rate -> Modular.lowFreqFresh.UpdFinishRate`
- `set_whole_index -> Modular.lowFreqFresh.UpdWholeIndex`
- `set_env -> Modular.lowFreqFresh.UpdEnv`
- `set_machine_env -> Modular.lowFreqFresh.UpdMachineEnv`
- `set_product -> Modular.lowFreqFresh.UpdProduct`
- `set_programm_rank -> Modular.lowFreqFresh.UpdProgRank`
- `set_tool_rank -> Modular.lowFreqFresh.UpdToolRank`
- `set_workshop_log -> Modular.lowFreqFresh.UpdLog`
- `set_equip_slice -> Modular.lowFreqFresh.UpdSlice`
- `set_machine_energy -> Modular.lowFreqFresh.UpdMachineEnergy`
- `set_energy_partion -> Modular.lowFreqFresh.UpdEnergyPartion`
- `set_energy_partion_machine -> Modular.lowFreqFresh.UpdEnergyPartionMachine`
- `set_workshop_carbon_emission_machine -> Modular.lowFreqFresh.UpdCarbonMachine`
- `set_machine_OEE_daily -> Modular.lowFreqFresh.UpdOEEDaily`
- `set_all_prog_times -> Modular.lowFreqFresh.UpdProgTimes`
- `set_machine_use_rate -> Modular.lowFreqFresh.UpdMachineUseRate`
- `ask_for_machine -> Modular.lowFreqFresh.UpdMachine`
- `ask_for_machine_OEE -> Modular.lowFreqFresh.UpdMachineOEE`

新增离线任务时通常要同时改：

1. 新增或修改 `Modular/` 中的业务函数。
2. 在 `conf/config_task.csv` 添加 `task,location,function`。
3. 确认前端发送到 `OFFLINE_OPERATION` 的 JSON `args` 能匹配函数参数名。
4. 确认函数发布到正确通道，并包含前端识别的 `task` 字段。

## 数据访问约定

- 全局 Redis：使用 `lib.Interface.redis_api`。
- 单机 Redis 高频读取：使用 `lib.Interface.redisConnector.RedisConnector`。
- 全局 MySQL：使用 `lib.Interface.mysql_api`，配置来自 `config.ini`。
- 单机 MySQL：使用 `lib.Interface.mysqlConnector.select_from_single_machine()` 或 `select_single_machine_with_raw()`，连接配置来自 `machine_config_600.xml`。
- OPC UA：使用 `lib.Interface.opcConnector` 或更底层的 `lib.Interface.opc_api.OpcuaRequest`。
- 配置路径：使用 `lib.Config.config.get_conf_file(filename)`，不要手拼绝对路径。

## 修改注意事项

- 不要把 `__pycache__`、`logs`、`bin` 下 DLL/EXE 当作源码修改点。
- `Structured/highFreq3.0.py` 有 OPC 读取一期机床的逻辑，但当前 `high.py` 引用的是 `Structured.highFreq.HighFreq`。切换前要确认部署需求。
- `README.txt` 明确说明当前 `lowFreqFresh.py` 的低频逻辑全部通过 Redis 获取，一期 6000/8000 没走 OPC。
- `lowFreqFresh.py` 很大，修改时优先定位具体 `Upd*` 函数和它调用的私有查询/统计函数，避免大范围重构。
- 多个函数把 Python 字典用 `str(data_log)` 发到 Redis，而不是 JSON；改协议时要确认前端兼容。
- `mysql_api.py` 中部分 SQL 通过字符串拼接生成，涉及用户输入时要小心 SQL 注入风险。
- 高频和离线服务都有无限循环/多进程/多线程逻辑，测试时不要直接长时间阻塞当前终端，必要时只做导入检查或局部函数验证。
- 如果要运行完整服务，先确认本机 Redis、MySQL、OPC/HTTP 设备接口是否可达，否则会持续重试并写日志。
- 源文件是 UTF-8。PowerShell 直接 `Get-Content` 有时会显示乱码，可用 Python 按 UTF-8 读取确认内容。

## 常用排查命令

确认文件结构：

```powershell
rg --files
```

查任务映射：

```powershell
Get-Content conf\config_task.csv
```

查某个任务对应函数：

```powershell
rg -n "def UpdMachine|ask_for_machine|set_all_OEE" Modular conf
```

只做导入检查：

```powershell
python -m py_compile main.py high.py Structured\offlineServer.py Structured\highFreq.py Modular\lowFreqFresh.py
```

查看日志：

```powershell
Get-Content logs\error.log -Tail 100
Get-Content logs\warn.log -Tail 100
Get-Content logs\log.log -Tail 100
```

