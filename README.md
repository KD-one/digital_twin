# 活塞头数字孪生大屏 - 后端数据服务

## 📋 项目概述

本项目是"活塞头数字孪生大屏"的**后端数据服务系统**，负责从车间现场的多源异构数据源（机床 Redis、MySQL、OPC UA、HTTP 设备接口、MES 系统）实时采集、处理并分发数据，通过 **Redis Pub/Sub** 消息机制推送给前端 3D 数字孪生可视化大屏。

系统覆盖一条完整的活塞头加工产线，包含 **8 台数控机床**、**1 台工业机器人（机械手）**、**1 台 AGV 小车** 和 **1 台立体库堆垛机**，实现了从设备层到展示层的全链路数据贯通。

### 核心能力

| 能力域 | 说明 |
|--------|------|
| **高频实时采集** | 多进程并行采集每台机床的实时运行数据（轴位置、主轴负载/转速、程序名、刀具号等），采集周期约 1 秒 |
| **低频统计分析** | 按需计算 OEE（设备综合效率）、能耗、碳排、完成率、程序/刀具排行等统计指标 |
| **多协议接入** | 支持 Redis、MySQL、OPC UA（西门子 840D）、HTTP REST API 四种数据源 |
| **设备物联** | 接入机器人（夹具状态/工件类型）、AGV（站点/目标）、堆垛机（货架/货位） |
| **报警监听** | 每台机床独立的报警监听线程，实时转发机床报警信息给前端 |
| **进程守护** | 子进程异常退出自动重启，确保 7×24 小时稳定运行 |
| **离线任务** | 前端按需发送命令，后端动态执行对应业务函数并返回结果 |

---

## 🏗️ 系统架构

### 整体数据流

```
┌─────────────────────────────────────────────────────────────────────┐
│                         前端数字孪生大屏                              │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ Redis Pub/Sub 订阅
                               ├── high_freq (高频实时数据)
                               ├── low_freq (低频统计数据)
                               ├── static_information (静态信息)
                               ├── gui_bottom_bar / gui_top_bar (UI 反馈)
                               └── set_status (下行命令通道)
                               │
┌──────────────────────────────┴──────────────────────────────────────┐
│                       后端数据服务 (本项目)                            │
│                                                                      │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────────┐  │
│  │  high.py    │  │   main.py    │  │   cloud.bat (启动脚本)     │  │
│  │  高频入口   │  │   主入口     │  │   同时启动两个服务         │  │
│  └──────┬──────┘  └──────┬───────┘  └───────────────────────────┘  │
│         │                │                                          │
│         ▼                ▼                                          │
│  ┌──────────────┐  ┌──────────────────────────────┐                │
│  │  HighFreq    │  │     OfflineServer             │                │
│  │  (高频采集)  │  │     (离线任务调度)            │                │
│  │              │  │                               │                │
│  │  多进程并行  │  │  订阅 set_status 通道         │                │
│  │  从 Redis    │  │  → TaskRegister 去重排队      │                │
│  │  读取机床    │  │  → task_factory 动态调用      │                │
│  │  实时数据    │  │  → 发布结果到前端通道         │                │
│  └──────┬───────┘  └───────────┬──────────────────┘                │
│         │                      │                                     │
│         │          ┌───────────┴───────────┐                        │
│         │          │  Modular/ 业务函数层   │                        │
│         │          ├───────────────────────┤                        │
│         │          │ lowFreqFresh.py       │ OEE/能耗/碳排/排行等   │
│         │          │ staticInfo.py         │ 产品/刀具/机床资料     │
│         │          │ dataExport.py         │ 数据库导出 CSV         │
│         │          │ variableR.py          │ R 变量上传/下达        │
│         │          │ deletePro/deleteAdp   │ 数据库记录删除         │
│         │          └───────────────────────┘                        │
│         │                      │                                     │
│         └──────────┬───────────┘                                    │
│                    ▼                                                │
│  ┌─────────────────────────────────────────────┐                   │
│  │            lib/Interface/ 接口层             │                   │
│  ├─────────────────────────────────────────────┤                   │
│  │  redis_api.py     → 全局 Redis 读写/发布订阅 │                   │
│  │  redisConnector   → 各机床 Redis 连接池      │                   │
│  │  mysql_api.py     → 全局 MySQL CRUD          │                   │
│  │  mysqlConnector   → 各机床 MySQL 查询        │                   │
│  │  opc_api.py       → OPC UA 客户端            │                   │
│  │  opcConnector     → OPC UA 连接池封装        │                   │
│  └─────────────────────────────────────────────┘                   │
└─────────────────────────────────────────────────────────────────────┘
                               │
          ┌────────────────────┼────────────────────┐
          ▼                    ▼                    ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│  机床侧 Redis   │  │  机床侧 MySQL   │  │  OPC UA 服务器   │
│  (实时数据缓存) │  │  (历史加工记录) │  │  (西门子 840D)  │
└─────────────────┘  └─────────────────┘  └─────────────────┘
          │                    │                    │
          ▼                    ▼                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                    车间现场设备层                                  │
│  H6000 | NHM6300 | H8000 | VNL125SK | VNL125HK×2 | TK6513×2     │
│  机器人 | AGV | 堆垛机 | MES 系统                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 服务入口

系统提供了 **两个独立的 Python 入口**，通过 Windows 批处理脚本 `cloud.bat` 同时启动：

| 入口文件 | 用途 | 核心组件 |
|----------|------|----------|
| `high.py` | 高频数据采集服务 | `Structured.highFreq.HighFreq` |
| `main.py` | 主控/离线任务服务 | `Structured.offlineServer.OfflineServer` + 报警监听 |

两个服务都使用 `ProcessManager` 进行进程生命周期管理，子进程异常退出时 **5 秒内自动重启**。

---

## 📁 目录结构

```
server/
├── main.py                          # 主入口：启动离线服务 + 报警监听
├── high.py                          # 高频入口：启动高频数据采集
├── cloud.bat                        # Windows 启动脚本（生产环境用）
├── config.ini                       # 全局配置（Redis/MySQL/通道/启动路径）
├── README.md                        # 本文档
├── AGENTS.md                        # AI 辅助开发说明
│
├── Structured/                      # 常驻服务层（进程级别）
│   ├── highFreq.py                  # ⭐ 高频数据采集（当前生产使用）
│   ├── highFreq3.0.py               # 高频采集变体（H6000/H8000 走 OPC 版本）
│   ├── highFreq_test1.py            # 测试变体
│   ├── highFreq_test2.py            # 测试变体
│   └── offlineServer.py             # ⭐ 离线任务调度服务
│
├── Modular/                         # 业务函数层（被 OfflineServer 动态调用）
│   ├── lowFreqFresh.py              # ⭐ 低频业务核心（OEE/能耗/碳排/排行/报警等）
│   ├── staticInfo.py                # 静态信息推送（刀具/产品/机床资料）
│   ├── dataExport.py                # 数据库加工记录导出为 CSV
│   ├── variableR.py                 # R 变量地址上传/下达
│   ├── deletePro.py                 # 删除程序记录
│   ├── deleteAdp.py                 # 删除自适应记录
│   └── staticInfo_backup.py         # 静态信息备份
│
├── lib/                             # 基础库
│   ├── Base/                        # 基础类
│   │   └── singleton.py             # 单例元类（Metaclass 实现）
│   ├── Config/                      # 配置管理
│   │   └── config.py                # ⭐ config.ini 解析 + 全局常量导出
│   ├── Interface/                   # ⭐ 外部系统接口封装
│   │   ├── redis_api.py             # 全局 Redis 操作（读写/批量/发布订阅）
│   │   ├── redisConnector.py        # 按机床配置连接 Redis 连接池
│   │   ├── redisConnector_1.py      # Redis 连接器历史版本
│   │   ├── mysql_api.py             # 全局 MySQL CRUD 封装
│   │   ├── mysqlConnector.py        # 按机床配置连接 MySQL
│   │   ├── mysqlConnector_0829.py   # MySQL 连接器历史版本
│   │   ├── opc_api.py               # OPC UA 客户端（连接/读写/方法调用）
│   │   ├── opcConnector.py          # OPC UA 连接池 + 批量读取封装
│   │   └── logger.py                # loguru 日志初始化
│   └── utils/                       # 工具函数
│       ├── constant.py              # 状态码映射、全局常量
│       └── xml.py                   # XML 标签读取工具
│
├── conf/                            # 配置文件目录
│   ├── machine_config_600.xml       # ⭐ 机床配置（连接参数/高频字段/轴偏置）
│   ├── machine_config_60000.xml     # 机床配置备用版本
│   ├── machine_config_600_old.xml   # 机床配置旧版本
│   ├── API_config.xml               # ⭐ 高频字段 API 映射（决定输出 Key）
│   ├── config_task.csv              # ⭐ 离线任务 → 函数映射表
│   ├── config_task_0829.csv         # 任务映射备份
│   ├── opc_to_redis.csv             # OPC 节点 → Redis Key 映射
│   ├── machineId_tableName_mapping.csv  # 机床 ID → 表名映射
│   ├── tool_mapping_config.csv      # 各机床刀具号 → 刀具名映射
│   ├── workpiece_forward_backward.csv   # 程序名正反面标识
│   ├── mock_machine_status_mapping.csv  # 状态映射模拟数据
│   ├── mock_machine_specifications.csv  # ⭐ 机床规格参数（静态资料）
│   ├── mock_tool_info.csv           # 刀具类型/刃数模拟数据
│   ├── mock_workpiece.csv           # 工件信息模拟数据
│   └── unused_config_files/         # 历史/未使用的配置文件备份
│
├── bin/                             # 二进制依赖（Fanuc Fwlib DLL、redis-cli 等）
├── logs/                            # 运行日志（log / warn / error）
└── .codegraph/                      # CodeGraph 代码索引
```

---

## 🔧 核心模块详解

### 1. 高频数据采集 (`Structured/highFreq.py`)

**职责**：实时采集所有机床运行数据，以约 1 秒的周期发布到前端。

**工作流程**：
1. 启动时读取 `machine_config_600.xml`，获取所有机床配置
2. 根据机床数量和 CPU 核数，自动拆分为**多个子进程**并行采集
3. 额外启动**机器人数据进程**和 **AGV 数据进程**（独立子进程）
4. 每个子进程循环执行：
   - 从机床 Redis 读取高频字段（按 `API_config.xml` 定义的字段映射）
   - 应用轴偏置修正（`Setting` 节点中的 `axis_bias_*` 系数）
   - 序列化为 JSON，发布到 `high_freq` 通道

**采集的机床数据字段**：
`task`, `machine_id`, `machine`, `machine_type`, `time`, `load`（主轴负载）, `speed`（主轴转速）, `x_pos`/`y_pos`/`z_pos`/`a_pos`/`b_pos`/`c_pos`（各轴位置）, `tool_compensation`（刀补）, `x_vib`/`y_vib`/`z_vib`（进给电流）, `force`/`torque`/`bending`, `line`（行号）, `status`（运行状态）, `tool`（刀具号）, `name`（程序名）, `feed_rate`（进给速度）

**机器人数据**（`machine_id: 801100`）：
- 从 HTTP 接口 `http://10.21.233.25:9080/robot/readAll/` 获取关节角度
- 从 `readSDI` / `readR` 接口获取 IO 信号和 R 寄存器（夹具状态、工件类型、机床门状态）
- 关节角度乘以修正系数以匹配实际机器人运动

**AGV 数据**（`machine_id: 801106`）：
- 从 `http://10.21.233.129:26001/MonitorShare/Read/?device=AGV_1` 获取
- 推送当前站点 (`current_station`) 和目标 ID (`target_id`)

**堆垛机数据**（`machine_id: 801107`，代码存在但当前未启用）：
- 从 `http://10.21.233.129:26001/MonitorShare/Read/?device=STACKER_1` 获取
- 推送动作类型、目标货架/列/行/深

> **版本说明**：`highFreq3.0.py` 是高频采集的另一个版本，区别在于 H6000 和 H8000 机床的数据通过 **OPC UA** 直接读取（而非 Redis），其余机床仍走 Redis。当前生产使用的是 `highFreq.py`。


### 2. 离线任务服务 (`Structured/offlineServer.py`)

**职责**：作为前端与后端业务逻辑的桥梁，接收前端命令并调度执行对应的业务函数。

**工作流程**：
```
前端发送 JSON → Redis set_status 通道
    ↓
OfflineServer.run() 订阅并解析消息
    ↓
TaskRegister.register() 去重 + 入队 (deque, maxlen=800)
    ↓
working() 后台线程循环取任务
    ↓
task_factory() 从预加载映射表查找函数
    ↓
target_function(**args) 执行
    ↓
结果发布到 low_freq / static_info 等通道
    ↓
TaskRegister.unregister() 注销任务
```

**前端请求格式**：
```json
{
  "task": "set_all_OEE",
  "args": {
    "time_interval": "day-4hour"
  }
}
```

**关键设计**：
- **任务去重**：同一 `task + machine_id` 组合在队列中只存在一份，防止重复执行
- **预加载函数映射**：启动时一次性读取 `config_task.csv` 建立 task→function 映射，避免每次遍历
- **队列上限**：`deque(maxlen=800)`，防止任务堆积导致内存溢出


### 3. 低频业务函数 (`Modular/lowFreqFresh.py`)

这是项目中**最大的业务模块**，包含 20+ 个业务函数，每个都可以被前端按需触发。

| 函数 | 任务名 | 功能说明 |
|------|--------|----------|
| `UpdAllOEE` | `set_all_OEE` | 更新全部机床 OEE 饼图（运行/故障/暂停/关机占比） |
| `UpdMachineOEE` | `ask_for_machine_OEE` | 更新单台机床 OEE |
| `UpdOEEDaily` | `set_machine_OEE_daily` | 更新每日 OEE 趋势 |
| `UpdFinish` | `set_finish` | 更新机床完成件数（已废弃） |
| `UpdFinishRate` | `set_finish_rate` | 更新机床完成率（已废弃） |
| `UpdWholeIndex` | `set_whole_index` | 更新综合指标 |
| `UpdEnv` | `set_env` | 更新车间环境（温度/湿度） |
| `UpdMachineEnv` | `set_machine_env` | 更新单机环境数据 |
| `UpdProduct` | `set_product` | 更新产品/工件信息 |
| `UpdProgRank` | `set_programm_rank` | 更新程序使用排行 |
| `UpdToolRank` | `set_tool_rank` | 更新刀具使用排行 |
| `UpdLog` | `set_workshop_log` | 更新车间日志 |
| `UpdSlice` | `set_equip_slice` | 更新设备切片数据 |
| `UpdProgTimes` | `set_all_prog_times` | 更新程序运行次数 |
| `UpdMachineUseRate` | `set_machine_use_rate` | 更新机床使用率 |
| `UpdMachineEnergy` | `set_machine_energy` | 更新机床能耗 |
| `UpdEnergyPartion` | `set_energy_partion` | 更新整体能耗分布 |
| `UpdEnergyPartionMachine` | `set_energy_partion_machine` | 更新单机能耗分布 |
| `UpdCarbonMachine` | `set_workshop_carbon_emission_machine` | 更新机床碳排放 |
| `UpdMachine` | `ask_for_machine` | 更新机床详细信息 |
| `UpdMachineToolLife` | `set_machine_tool_life` | 更新刀具寿命 |
| `UpdMachineOnlineOffline` | `set_machine_online_offline` | 更新机床在线/离线状态 |

**重要约定**：
- `MACHINE_ID_LIST` = 全部机床 **排除一期三台**（801022, 801014, 801020），大多数统计只覆盖产线 5 台
- `COLLECT_DATA_PLACE = 801103`：采集程序部署位置常量
- 时间区间格式：`day-4hour` / `week-1day` / `month-5day`
- 工昨日计算：排除周末，以"业务昨天"为基准


### 4. 静态信息推送 (`Modular/staticInfo.py`)

| 函数 | 任务名 | 功能 |
|------|--------|------|
| `UpdMachineTool` | `set_machine_tool` | 推送刀具信息（类型、刃数） |
| `UpdMachineProduct` | `set_machine_product` | 推送工件信息 + 从 MES 获取完成数 |
| `UpdMachineInfo` | `set_machine_info` | 推送机床完整规格资料（主轴/刀库/精度/功率扭矩曲线等） |

数据来源包括 `mock_tool_info.csv`、`mock_workpiece.csv`、`mock_machine_specifications.csv` 以及 MES HTTP 接口。


### 5. 报警监听 (`Modular/lowFreqFresh.py: AlarmListener`)

为**每台机床**创建独立的 `AlarmListener` 守护线程：
- 订阅 `LOW_FREQ` 通道
- 过滤 `task == "warning_data"` 且 `message == "warning start"` 的消息
- 组装包含 `machine_id`、`machine_name`、`timestamps`、`tools` 的报警消息
- 重新发布到 `LOW_FREQ` 通道供前端消费


### 6. 其他模块

| 模块 | 功能 |
|------|------|
| `dataExport.py` | 从全局 MySQL `program` 表导出加工记录为 CSV，按程序名切片合并，通过 GUI 底栏通道反馈结果 |
| `variableR.py` | 解析 CNC 程序文件中的 R 变量地址，支持上传（读取）和下达（修改） |
| `deletePro.py` | 从全局 MySQL 删除指定程序名的记录 |
| `deleteAdp.py` | 从全局 MySQL 删除指定程序名的自适应记录 |


## 🗄️ 数据源详解

### Redis（实时数据缓存）

系统使用**两级 Redis 架构**：

| 层级 | 说明 | 代码位置 |
|------|------|----------|
| 全局 Redis | `config.ini` 配置，用于 Pub/Sub 消息传递 | `lib/Interface/redis_api.py` |
| 机床 Redis | `machine_config_600.xml` 中每台机床各自配置，存储实时运行数据 | `lib/Interface/redisConnector.py` |

每台机床有独立的 Redis 实例（host/port/db），高频字段 key 在 XML 的 `HighFreq` 节点中定义。`RedisConnector` 为所有机床建立**连接池**，通过 `redisReadMachine()` 方法按 `API_config.xml` 映射读取数据。

### MySQL（历史记录）

同样分两级：

| 层级 | 用途 | 代码位置 |
|------|------|----------|
| 全局 MySQL | `config.ini` 配置，存储 `program`/`adp` 等汇总表 | `lib/Interface/mysql_api.py` |
| 机床 MySQL | `machine_config_600.xml` 中每台机床配置，存储各自加工记录 | `lib/Interface/mysqlConnector.py` |

### OPC UA

通过西门子 840D 数控系统的 OPC UA 服务器直接读取机床数据。`opc_to_redis.csv` 定义了 OPC 节点到数据 Key 的映射关系（33 个字段，包括模式、状态、程序名、主轴负载/转速、各轴位置/进给/电流等）。

### HTTP 接口

| 设备 | 接口地址 | 用途 |
|------|----------|------|
| 机器人 | `http://10.21.233.25:9080/robot/readAll/{ip}` | 关节角度 |
| 机器人 IO | `http://10.21.233.25:9080/robot/readSDI` | 数字输入信号 |
| 机器人 R | `http://10.21.233.25:9080/robot/readR` | R 寄存器 |
| AGV | `http://10.21.233.129:26001/MonitorShare/Read/?device=AGV_1` | 站点/目标 |
| 堆垛机 | `http://10.21.233.129:26001/MonitorShare/Read/?device=STACKER_1` | 货架/货位 |
| MES | `http://192.168.25.140:8081/mes-web/zcplanmanagerController/zyfhGxrw11.do` | 生产计划/完成数 |


## 🏭 机床清单

`machine_config_600.xml` 配置了 **8 台数控机床**，分为两期：

### 一期机床（3 台卧式加工中心）

| ID | 名称 | 类型 | 数控系统 | 厂商 | 数据源 |
|------|------|------|----------|------|--------|
| 801022 | H6000 | 四轴卧式加工中心 | 西门子 840D | HELLER | Redis / OPC UA 备选 |
| 801014 | NHM6300 | 四轴卧式加工中心 | Fanuc-840D | DOOSAN | Redis |
| 801020 | H8000 | 四轴卧式加工中心 | - | - | Redis / OPC UA 备选 |

> ⚠️ **重要**：一期三台机床在大多数"全机床统计"中被排除（`MACHINE_ID_LIST` 会 remove 它们），仅参与高频数据展示。

### 产线机床（5 台）

| ID | 名称 | 类型 | 数据库代号 |
|------|------|------|------------|
| 801101 | VNL125SK | VNL125SK 立式车床 | m3 |
| 801102 | VNL125HK-1 | VNL125HK 立式车床 | m2 |
| 801103 | VNL125HK-2 | VNL125HK 立式车床 | m1 |
| 801104 | TK6513-1 | TK6513 镗床 | m5 |
| 801105 | TK6513-2 | TK6513 镗床 | m4 |

### 辅助设备

| ID | 设备 | 数据来源 |
|------|------|----------|
| 801100 | 工业机器人 | HTTP API |
| 801106 | AGV 小车 | HTTP API |
| 801107 | 立体库堆垛机 | HTTP API（当前未启用） |


## 📡 Redis 通道约定

所有通道名在 `config.ini` 的 `[channel]` 段定义，代码通过 `lib.Config.config` 导入常量：

| 常量 | 通道名 | 方向 | 用途 |
|------|--------|------|------|
| `HIGH_FREQ` | `high_freq` | 后端→前端 | 高频实时数据（机床/机器人/AGV） |
| `LOW_FREQ` | `low_freq` | 后端→前端 | 低频统计、机床详情、报警转发 |
| `STATIC_INFO` | `static_information` | 后端→前端 | 静态信息（刀具/产品/机床资料） |
| `OFFLINE_OPERATION` | `set_status` | 前端→后端 | 离线任务命令 |
| `GUI_BOTTOM_BAR` | `gui_bottom_bar_1` | 后端→前端 | 底部状态栏消息 |
| `GUI_TOP_BAR` | `gui_top_bar_1` | 后端→前端 | 顶部状态栏消息 |
| `GUI_STREAM_GRAPH` | `gui_stream_graph_1` | 后端→前端 | 流图数据 |
| `GUI_SETTING` | `gui_setting_1` | 后端→前端 | 设置界面反馈 |


## 🚀 运行方式

### 生产环境启动

```bat
cloud.bat
```

该脚本会读取 `config.ini` 中 `[start]` 段的 Python 解释器和脚本路径，后台启动：
- **高频服务**：`python high.py`
- **主控服务**：`python main.py`

### 手动启动

```powershell
# 终端 1：高频数据采集
python high.py

# 终端 2：主控/离线服务
python main.py
```

### 前置条件

1. 本机 Redis 服务可用（`config.ini` 中配置的 host/port）
2. 本机 MySQL 服务可用
3. 各机床 Redis/MySQL 网络可达
4. OPC UA 服务器可达（如需 OPC 采集）
5. 机器人/AGV HTTP 接口可达

### 仅做导入检查（不实际运行）

```powershell
python -m py_compile main.py high.py Structured\offlineServer.py Structured\highFreq.py Modular\lowFreqFresh.py
```


## 📊 依赖项

项目未提供 `requirements.txt`，从源码中确认的主要依赖：

| 包名 | 用途 |
|------|------|
| `pandas` | 数据处理与 CSV 读写 |
| `numpy` | 数值计算 |
| `requests` | HTTP 接口调用（机器人/AGV/MES） |
| `redis` | Redis 连接与操作 |
| `mysql-connector-python` | MySQL 数据库连接 |
| `opcua` | OPC UA 协议通信 |
| `loguru` | 日志记录 |
| `psutil` | 进程状态监控与守护 |
| `ujson` | 高性能 JSON 解析 |


## 📝 配置文件说明

### config.ini（全局配置）

```ini
[redis]       # 全局 Redis 连接
[mysql]       # 全局 MySQL 连接
[xml]         # 机床配置文件和 API 配置文件名
[channel]     # 各 Redis 通道名
[mode]        # 程序运行模式参数
[start]       # Python 解释器和脚本路径（供 cloud.bat 使用）
```

### machine_config_600.xml（机床配置）

每台 `<Machine>` 包含：
- `<Basic>`：机床 ID、图片路径、MySQL/Redis/OPC 连接参数
- `<Static>`：静态展示信息（名称/类型/数控系统/厂商/功率）
- `<HighFreq>`：高频 Redis Key 映射
- `<Setting>`：轴偏置系数（`axis_bias_x` ~ `axis_bias_c`）

### API_config.xml（高频字段映射）

定义高频数据发布的字段名和数据类型，格式为 `RedisKey.Type`（如 `redis_load.float`）。

### config_task.csv（任务函数映射）

三列：`task`（前端任务名）, `location`（Python 模块路径）, `function`（函数名）。


## 🔍 常用排查命令

```powershell
# 查看任务映射
Get-Content conf\config_task.csv

# 查找函数定义
rg -n "def UpdMachine|ask_for_machine|set_all_OEE" Modular conf

# 查看最新错误日志
Get-Content logs\error.log -Tail 100

# 查看最新警告日志
Get-Content logs\warn.log -Tail 100

# 查看运行日志
Get-Content logs\log.log -Tail 100

# 只做语法检查
python -m py_compile main.py
```


## ⚠️ 修改注意事项

1. **不随意改动一期排除逻辑**：`MACHINE_ID_LIST` 移除了 801022/801014/801020，大多数统计只覆盖产线 5 台，改动会影响所有低频统计。
2. **通道名不硬编码**：始终从 `lib.Config.config` 导入常量，不要写死字符串。
3. **子进程谨慎测试**：高频和离线服务都有无限循环/多进程逻辑，测试时避免长时间阻塞终端。
4. **编码格式**：源码为 UTF-8，Windows PowerShell 直接 `Get-Content` 可能乱码，建议用 Python 按 UTF-8 读取。
5. **不修改 bin/ 和 __pycache__/**：这些不是源码。
6. **新增离线任务的标准流程**：
   1. 在 `Modular/` 中新增或修改业务函数
   2. 在 `conf/config_task.csv` 添加 `task,location,function` 行
   3. 确认前端发送的 JSON `args` 参数名与函数参数名匹配
   4. 确认函数发布到正确的通道，并包含前端识别的 `task` 字段


## 🗺️ 技术栈总结

- **语言**：Python 3.7+
- **并发模型**：`multiprocessing`（CPU 密集型高频采集） + `threading`（IO 密集型报警监听）
- **消息中间件**：Redis Pub/Sub
- **数据存储**：MySQL 8.0 + Redis
- **工业协议**：OPC UA（西门子 840D 数控系统）
- **HTTP 客户端**：`requests`（REST API 调用）
- **日志**：`loguru`（分级日志 + 自动轮转 + 压缩归档）
- **运行平台**：Windows（`cloud.bat` + PowerShell）
