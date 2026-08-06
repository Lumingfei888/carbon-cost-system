# 碳成本综合测算系统 · 项目说明书

> **最新验证状态**（2026-08-06）
> - main.py 导入检查：通过（17 个路由注册成功）
> - 端到端测试：26/26 全部通过
> - 模拟脚本：8 步全流程跑通，无报错
> - 数据存储：内存存储（无数据库依赖），开箱即用
> - 测试覆盖：健康检查、碳市场配置、自产/外购上传、模板下载、测算、会话隔离、优缺点分析、参数覆盖

## 一、项目概述

### 1.1 项目背景

钢铁与建材企业获取石灰主要有两种方式：**自产**（自有窑炉煅烧石灰石）与**外购**（向供应商采购成品石灰）。传统采购决策只比较实物成本，未将碳排放成本纳入口径，导致在碳市场环境下决策偏差。

本系统在传统实物成本之上叠加碳排放成本，把两种获取方式统一折算为「单位有效 CaO 综合成本（元/t-CaO）」的可比口径，输出对比结论与优缺点分析，辅助采购决策。

### 1.2 业务定位

- 自产：石灰石在窑炉中煅烧产生 CO₂，本厂承担碳成本
- 外购：碳排放发生在供应商厂区，本厂碳成本为 0
- 输出：统一口径下的综合成本对比 + 优缺点 + 中间过程

### 1.3 适用对象

钢铁、建材、化工等需进行石灰自产/外购决策的企业，以及为企业提供碳成本测算服务的技术与采购团队。

## 二、技术栈

| 层 | 技术 | 版本 |
|---|---|---|
| Web 框架 | FastAPI（异步 ASGI） | ≥0.110 |
| ASGI 服务器 | uvicorn[standard] | ≥0.29 |
| 数据存储 | 内存存储（dataclass + 全局列表） | — |
| 数据校验 | Pydantic | v2 |
| Excel 处理 | openpyxl | 3.1.x |
| 容器化 | Docker + docker-compose | — |
| Python | ≥ 3.8 | — |

## 三、项目架构

### 3.1 目录结构

```
.
├── main.py                         # 主程序入口（FastAPI 应用：CORS + 路由注册 + 启动写入示例数据）
├── simulate.py                     # 模拟演示脚本（TestClient 内存跑全流程）
├── app/                            # 接口层
│   ├── __init__.py
│   ├── routers.py                  # 全部路由（12 个接口，camelCase 响应）
│   └── schemas.py                  # 全部 Pydantic 数据契约（camelCase 输出）
├── func/                           # 函数层（业务逻辑 + 数据层）
│   ├── __init__.py
│   ├── constants.py                # 计算常量 + 预设碳市场品种
│   ├── excel.py                    # Excel 模板生成 + 上传解析
│   ├── services.py                 # 全部业务逻辑（碳市场/自产/外购/测算）
│   └── store.py                    # 内存数据存储（dataclass + 全局列表，替代数据库）
├── data/                           # 数据目录（运行时自动生成）
│   ├── self_produced/              # 自产台账上传文件
│   ├── purchased/                  # 外购台账上传文件
│   └── sample/                     # 模板文件
├── tests/                          # 测试
│   ├── __init__.py
│   └── test_api.py                 # 端到端 API 测试（26 项）
├── Dockerfile                      # 应用镜像（python:3.8-slim）
├── docker-compose.yml              # app 编排（内存存储，无需外部数据库）
├── .dockerignore
└── requirements.txt                # Python 依赖
```

### 3.2 分层职责

| 目录/文件 | 职责 |
|---|---|
| `main.py` | 主程序入口：CORS、路由注册、启动时写入示例数据 |
| `app/` | 接口层：路由定义（routers.py）+ 数据契约（schemas.py） |
| `func/` | 函数层：业务逻辑（services.py）、内存存储（store.py）、Excel 处理（excel.py）、计算常量（constants.py） |
| `data/self_produced/` | 自产台账上传文件存储 |
| `data/purchased/` | 外购台账上传文件存储 |
| `data/sample/` | 模板文件存储 |
| `tests/` | 端到端测试覆盖全部接口（26 项断言） |
| `simulate.py` | 模拟演示脚本：TestClient 内存跑 8 步全流程，输出格式化测算结果 |

## 四、功能模块

系统共四大功能模块，与前端碳成本综合测算页面对齐。

| 模块 | 主要功能 | 对应接口 |
|---|---|---|
| 碳市场品种配置 | 切换碳市场品种，碳价自动同步 | GET/PUT `/api/carbon-market`、GET `/api/carbon-price` |
| 自产数据管理 | 维护自产单位完全成本 + 上传自产台账 | GET/PUT `/api/self-produced/config`、POST `/api/self-produced/upload` |
| 外购数据管理 | 上传外购台账 | POST `/api/purchased/upload` |
| 综合测算 | 执行测算，返回对比结论与优缺点 | POST `/api/calculation/run` |

### 4.1 碳市场品种配置

系统内置 8 个预设碳市场品种及默认碳价，切换品种后碳价自动同步，无需手工维护碳价字段。

| 品种 | 默认碳价（元/tCO₂） |
|---|---|
| CEA综合 | 86.5 |
| CEA北京 | 92.0 |
| CEA上海 | 85.0 |
| CEA广东 | 82.5 |
| CEA湖北 | 78.0 |
| CEA深圳 | 88.0 |
| CEA天津 | 80.0 |
| CEA福建 | 76.0 |

### 4.2 自产数据管理

- **配置**：自产生石灰单位完全成本（元/t），数值型输入，后端 `ge=0` 非负校验
- **台账**：Excel 批量导入，每批含批次号、生产日期、产量、CaO%、石灰石消耗、石灰石 CaCO₃%、燃料消耗、燃料低位发热量、燃料碳含量 9 个字段

### 4.3 外购数据管理

- **台账**：Excel 批量导入，每批含批次号、采购日期、供应商、采购数量、综合进厂单价、CaO% 6 个字段

### 4.4 综合测算

按上传会话隔离取数，输出：
- 自产/外购各自单位实物成本、单位碳成本、单位综合成本
- 各批次中间过程（分解排放、燃烧排放、有效 CaO 等）
- 对比结论：更优方案 + 每吨 CaO 节省金额 + 节省比例
- 优缺点分析：成本对比、CaO 品质对比、业务固有项动态拼接

## 五、会话隔离机制

为保证每个用户的计算结果基于其自己的台账数据，系统引入上传会话隔离。

### 5.1 生成规则

每次上传生成一个 `upload_session_id`：`YYYYMMDDHHMMSS-8位UUID短码`，例如 `20260804103000-a1b2c3d4`。

- 时间序列前缀：保证唯一且按时间有序
- UUID 短码后缀：避免同一秒并发上传冲突

### 5.2 工作流程

1. 上传自产/外购 Excel 时，系统生成 `upload_session_id`，写入本批所有记录
2. 上传响应中返回该 `upload_session_id`
3. 调用测算接口时，可通过 `self_session_id` / `purchased_session_id` 精确指定要计算的会话
4. 不传则自动取自产/外购各自最新一次上传的会话

### 5.3 数据归属保证

- 测算接口严格按 `upload_session_id` 过滤台账数据
- 不同用户、不同批次上传的数据互不串算
- 会话 ID 不存在或无数据时返回明确错误提示

## 六、API 接口

共 12 个业务接口（另含 2 个系统路径），前缀 `/api`，交互文档启动后访问 `/docs`。

**响应键名约定**：所有接口返回的 JSON 键名统一使用英文驼峰式（camelCase），例如 `marketType`、`carbonPrice`、`uploadSessionId`、`unitComprehensiveCost`、`prosAndCons`；入参同时兼容 camelCase 与 snake_case。

| 模块 | 方法 | 路径 | 功能 |
|---|---|---|---|
| 系统 | GET | `/api/health` | 健康检查 |
| 系统 | GET | `/` | 根路径提示 |
| 碳市场品种配置 | GET | `/api/carbon-market` | 查询当前碳市场品种与碳价 |
| 碳市场品种配置 | PUT | `/api/carbon-market` | 切换碳市场品种（碳价自动同步） |
| 碳市场品种配置 | GET | `/api/carbon-price` | 获取当前碳价 + 预设品种列表 |
| 自产数据管理 | GET | `/api/self-produced/config` | 查询自产配置（含单位完全成本） |
| 自产数据管理 | PUT | `/api/self-produced/config` | 数值型输入更新自产生石灰单位完全成本 |
| 自产数据管理 | POST | `/api/self-produced/upload` | Excel 批量导入自产台账 |
| 外购数据管理 | POST | `/api/purchased/upload` | Excel 批量导入外购台账 |
| 模板下载 | GET | `/api/template/self-produced` | 下载自产台账导入模板 |
| 模板下载 | GET | `/api/template/purchased` | 下载外购台账导入模板 |
| 上传文档管理 | GET | `/api/upload-documents` | 查询已上传文档列表（支持按类型筛选） |
| 测算 | POST | `/api/calculation/run` | 执行测算，返回结果含优缺点分析 |

### 6.1 切换碳市场品种

```http
PUT /api/carbon-market
Content-Type: application/json

{"marketType": "CEA北京"}
```

响应：

```json
{
  "marketType": "CEA北京",
  "carbonPrice": 92.0,
  "updatedAt": "2026-08-04T10:00:00"
}
```

### 6.2 上传自产台账

```http
POST /api/self-produced/upload
Content-Type: multipart/form-data

file: <自产台账.xlsx>
```

响应：

```json
{
  "success": true,
  "message": "成功导入 3 条自产台账记录（会话: 20260804103000-a1b2c3d4）",
  "document": {
    "id": 1,
    "uploadSessionId": "20260804103000-a1b2c3d4",
    "documentType": "self_produced",
    "originalFilename": "self_ledger.xlsx",
    "savedPath": "data/self_produced/self_produced_20260804103000-a1b2c3d4.xlsx",
    "fileSize": 5184,
    "importedCount": 3,
    "uploadedAt": "2026-08-04T10:30:00"
  },
  "batches": [
    {
      "batchNo": "SC-2026-0601",
      "productionDate": "2026-06-01",
      "output": 4200.0,
      "caoContent": 91.2,
      "limestoneConsumption": 7560.0,
      "limestoneCaco3": 96.5,
      "fuelConsumption": 520.0,
      "fuelCarbon": 52.0
    }
  ]
}
```

### 6.3 执行测算

```http
POST /api/calculation/run?self_session_id=20260804103000-a1b2c3d4&purchased_session_id=20260804103100-e5f6g7h8
```

**参数说明**：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `self_session_id` | string | 否 | 自产台账上传会话 ID，不传则取最新一次自产上传 |
| `purchased_session_id` | string | 否 | 外购台账上传会话 ID，不传则取最新一次外购上传 |
| `carbon_price` | float | 否 | 碳价覆盖（元/tCO₂），不传则取当前碳市场品种自动同步的碳价 |
| `unit_full_cost` | float | 否 | 自产单位完全成本覆盖（元/t），不传则取当前自产配置 |

**情景分析示例**：

```http
# 默认：使用全局配置的碳价和自产成本
POST /api/calculation/run

# 覆盖碳价为 100 元/tCO₂，自产成本沿用全局配置
POST /api/calculation/run?carbon_price=100

# 同时覆盖碳价和自产成本
POST /api/calculation/run?carbon_price=120&unit_full_cost=350
```

响应包含 `selfProduced`、`purchased`、`comparison`、`prosAndCons`、`session` 五个部分（均为 camelCase 键名）。

## 七、数据存储

### 7.1 存储方式

系统**不依赖任何外部数据库**，所有数据保存在进程内存中（`func/store.py` 中的 `_Store` 全局单例）：

- 使用 `dataclass` 定义数据模型
- 使用全局列表保存台账、文档、测算结果等数据
- 进程启动时可通过环境变量 `SEED_SAMPLE_DATA=1`（默认开启）写入示例数据
- 进程结束后数据丢失，适合演示、测试与轻量部署

### 7.2 数据结构

| 数据类型 | 说明 |
|---|---|
| `CarbonMarketConfig` | 碳市场品种配置（单例，碳价按品种自动同步不入库） |
| `SelfProducedConfig` | 自产单位完全成本配置（单例） |
| `SelfProducedLedger` | 自产生石灰台账记录列表 |
| `PurchasedLedger` | 外购石灰台账记录列表 |
| `UploadDocument` | 上传文档元数据列表（文件名/大小/类型/会话ID/导入条数/保存路径） |
| `CalculationResult` | 测算结果存档列表 |

### 7.3 关键字段

**SelfProducedLedger / PurchasedLedger** 均含 `upload_session_id` 字段，用于会话隔离。该字段在每次上传时由系统生成并写入本批所有记录。

**CarbonMarketConfig** 仅存 `market_type`，碳价不入库，由品种按预设映射实时同步。

## 八、测算模型

### 8.1 内置常量

| 常量 | 值 | 含义 |
|---|---|---|
| 碳氧化率 | 0.98 | 燃料燃烧时的碳氧化比例 |
| C→CO₂ 系数 | 3.667 | 碳到二氧化碳的分子量转换（44/12） |
| CaCO₃→CO₂ 系数 | 0.44 | 碳酸钙分解的 CO₂ 排放因子（44/100） |

精度规则：中间计算保留 4 位小数，最终展示保留 2 位小数，分母为 0 时抛出明确错误。

### 8.2 自产侧公式

```
加权平均CaO(%) = Σ(产量ᵢ × CaO%ᵢ) ÷ Σ(产量ᵢ)
单位实物成本(元/t-CaO) = 单位完全成本 ÷ (加权平均CaO ÷ 100)

分解排放ᵢ = 石灰石消耗ᵢ × CaCO₃%ᵢ ÷ 100 × 0.44
燃烧排放ᵢ = 燃料消耗ᵢ × 碳含量ᵢ ÷ 100 × 0.98 × 3.667
总CO₂(t) = Σ分解排放ᵢ + Σ燃烧排放ᵢ

总碳成本(元) = 总CO₂(t) × 碳价(元/tCO₂)
总有效CaO(t-CaO) = Σ(产量ᵢ × CaO%ᵢ ÷ 100)
单位碳成本(元/t-CaO) = 总碳成本 ÷ 总有效CaO

自产综合成本 = 单位实物成本 + 单位碳成本
```

### 8.3 外购侧公式

```
单批有效CaO(t-CaO) = 采购数量 × CaO% ÷ 100
单批单位成本(元/t-CaO) = 进厂单价 ÷ (CaO% ÷ 100)
外购单位实物成本 = Σ(单批单位成本ᵢ × 单批有效CaOᵢ) ÷ Σ(单批有效CaOᵢ)

外购碳成本 = 0   （排放发生在供应商厂区）
外购综合成本 = 外购单位实物成本
```

### 8.4 对比结论

```
差值 = 自产综合成本 − 外购综合成本
差值 > 0 → 外购更优
差值 < 0 → 自产更优
差值 = 0 → 两者持平

每吨CaO节省 = |差值|
节省比例(%) = 每吨CaO节省 ÷ max(自产综合, 外购综合) × 100
```

### 8.5 优缺点分析

测算结果额外返回 `prosAndCons` 字段，按实际数据动态生成：

- **成本对比**：根据更优方案，给优势方加 pros、劣势方加 cons（含节省金额与降幅）；两者持平时双方均加"与对方持平"
- **CaO 品质对比**：自产按产量加权、外购按采购量加权计算平均 CaO%，口径一致，对比高者加品质 pros
- **业务固有项**：自产 pros（自主可控/长期成本可控）、自产 cons（碳履约成本/固定资产投入/燃料碳价波动）；外购 pros（前期投入低/碳履约压力小/管理简单）、外购 cons（供应依赖/质量波动/价格不可控）

## 九、部署

### 9.1 方式一：Docker Compose（推荐）

```bash
docker-compose up -d --build
```

- 应用：http://localhost:8000
- Swagger：http://localhost:8000/docs
- 数据保存在内存中，启动时自动写入示例数据
- 上传文件与模板通过 `./data` 目录挂载持久化

### 9.2 方式二：本地开发

```bash
pip install -r requirements.txt
python main.py

# 或使用 uvicorn 热重载
uvicorn main:app --reload
```

数据保存在内存中，开箱即用，无需安装任何数据库。

## 十、配置

### 10.1 环境变量

| 变量 | 说明 | 示例 |
|---|---|---|
| `SEED_SAMPLE_DATA` | 是否写入示例数据 | `1`（默认）/ `0` |
| `APP_HOST` | 监听地址 | `0.0.0.0` |
| `APP_PORT` | 监听端口 | `8000` |

## 十一、使用流程示例

以系统内置示例数据（自产 3 批 + 外购 3 批，碳价 86.5 元/tCO₂，单位完全成本 269 元/t）为例：

| 指标 | 自产 | 外购 |
|---|---|---|
| 单位实物成本（元/t-CaO） | 294.80 | 337.51 |
| 单位碳成本（元/t-CaO） | 94.28 | 0 |
| **单位综合成本（元/t-CaO）** | **389.08** | **337.51** |

**结论：外购更优**，每吨 CaO 节省 51.57 元（13.25%）。

优缺点片段（实际返回为 JSON，键名为 camelCase）：

```
自产 pros：产品有效 CaO 含量较高（91.25%），质量稳定可控；
          生产过程自主可控，不依赖外部供应商，供应稳定性强 …
自产 cons：单位综合成本更高，相较外购高出 51.57 元/吨有效CaO；
          需承担碳排放履约成本（合计 1045209.83 元，CO₂ 排放 12083.35 t）…
外购 pros：单位综合成本更低，相较自产节省 51.57 元/吨有效CaO（降幅 13.25%）…
外购 cons：有效 CaO 加权含量（90.27%）低于自产（91.25%）；
          依赖外部供应商，供应稳定性受市场与运输影响 …
```

一键复现：运行 `python simulate.py` 可在内存中跑通 6 步全流程并打印上述结果。

## 十二、Python 版本兼容性

- 项目兼容 Python 3.8 及以上版本
- 类型注解使用 `Optional[str]`、`List[...]`、`Dict[...]` 等 typing 模块写法，未使用 Python 3.10+ 的 `str | None`、`list[]` 语法
- Dockerfile 基础镜像为 `python:3.8-slim`
- requirements.txt 显式标注 `Python >= 3.8`

## 十三、常见问题

| 问题 | 原因 | 解决 |
|---|---|---|
| 上传 Excel 报 400 | 仅支持 `.xlsx` | 用 openpyxl 另存为 `.xlsx`，不支持 `.xls` |
| 测算报"尚无台账数据" | 对应表无数据 | 先调用上传接口导入台账 |
| 测算结果串数据 | 未指定 session_id 且最新会话非本人 | 上传后保存 `upload_session_id`，测算时显式传入 |
| 优缺点金额为负 | 旧版本 bug | 已修复，自产 cons 使用 `self_cost - pur_cost` 保证为正 |
| 上传后表头不匹配 | 全角括号/字母/数字等 | 系统已内置 NFKC 归一化容错，自动转换全角字符为半角匹配 |

## 十四、测试与模拟

### 14.1 端到端测试

端到端测试位于 `tests/test_api.py`，覆盖全部接口共 26 项断言（含会话隔离、camelCase 契约、优缺点持平场景等）：

```bash
python tests/test_api.py
```

预期输出：

```
==================================================
测试结果: 26 通过, 0 失败
==================================================
```

**测试覆盖项**：

| # | 测试场景 | # | 测试场景 |
|---|---|---|---|
| 1 | 健康检查 | 11 | 上传自产台账 + 批次预览 |
| 2 | 根路径 | 12 | 上传外购台账 + 批次预览 |
| 3 | 碳市场默认配置 | 13 | 自产会话隔离 |
| 4 | 切换碳市场品种 | 14 | 外购会话隔离 |
| 5 | 未知品种 400 | 14b | 文档列表查询 |
| 6 | 碳价 + 预设列表 | 14c | 按类型筛选文档 |
| 7 | 自产配置查询 | 14d | 下载自产模板 |
| 8 | 自产配置更新 | 14e | 下载外购模板 |
| 9 | 自产配置负值 422 | 15 | 测算默认最新会话 |
| 10 | 重置碳市场 | 16 | 显式指定会话测算 |
| — | — | 17 | 两次测算结果不同 |
| — | — | 18 | 不存在会话 400 |
| — | — | 19 | 优缺点结构完整 |
| — | — | 20 | Swagger 文档 |
| — | — | 21 | 404 路径 |
| — | — | 22 | 持平场景优缺点逻辑 |

### 14.2 模拟演示

`simulate.py` 使用 FastAPI TestClient 在内存中跑通 8 步完整业务流程（健康检查 → 碳市场切换 → 配置更新 → 上传自产/外购台账 → 下载模板 → 查询文档列表 → 综合测算），无需启动真实服务器：

```bash
python simulate.py
```

**最近一次运行结果**（2026-08-06）：

| 指标 | 自产 | 外购 |
|---|---|---|
| 单位实物成本（元/t-CaO） | 294.80 | 337.51 |
| 单位碳成本（元/t-CaO） | 94.28 | 0 |
| **单位综合成本（元/t-CaO）** | **389.08** | **337.51** |

**结论：外购更优**，每吨 CaO 节省 51.57 元（降幅 13.25%）。

- 自产总产量 12150 t，总 CO₂ 排放 12083.35 t，总碳成本 1045209.83 元
- 外购总采购量 8500 t，总有效 CaO 7673 t
- 自产加权 CaO 91.25% 高于外购加权 90.27%（品质优势）
- 但自产综合成本受碳成本拖累，高于外购
