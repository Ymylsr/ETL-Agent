# ETL Agent · 日志数据集成平台

对应《项目实战》2.8，选择第二个场景。使用真实百炼、LangGraph、双人独立审批、Celery 和 SeaTunnel 完成 CSV 日志导入、质量分流、原子发布、超限中断和受管回滚。

![平台总览](screenshots/01-home.png)

## 1. 在本机打开

- 工作台为 http://127.0.0.1:8028/ ，接口文档为 http://127.0.0.1:8028/docs ，服务状态为 http://127.0.0.1:8028/api/health/ready 。
- 初次查看推荐使用 `maker`，先打开运行中心，点“格式漂移日志”查看最近的超限快照和回滚结果。
- 五个账号各有独立随机密码。在项目根目录的 PowerShell 执行 `.\scripts\accounts.ps1`，仅在自己的电脑上查看。也可查看本机 `.env` 的五个 `INIT_` 项。不要将输出、配置文件或本地存储目录发给其他人。

| 账号 | 角色 | 可完成的操作 |
|---|---|---|
| maker | 数据工程师 | 探查文件和数据源、描述任务、澄清、生成、冻结、提交与定时准备 |
| checker | 数据审批人 | 核对字段、数据质量与业务含义，批准或驳回 |
| security | 安全审批人 | 核对影响、预算、回滚，独立审批，管理成员、运行评测和调整策略 |
| operator | 操作员 | 执行、暂停写入、恢复、停止、回滚、申请恢复备份、轮换入库凭据 |
| auditor | 审计人员 | 查看运行指标、审批、证据账本与评测，导出记录 |

换角色时先点左下角退出。多个普通浏览器标签会共享登录会话，现场演示建议使用独立浏览器配置或逐个登录。

## 2. 启动、关闭与环境

本机采用 Windows、Python 3.13.3、uv、Node 22.14.0、npm、Docker Desktop Linux 引擎。FastAPI 在 8028 端口同时提供前端页面和 API，Worker、Beat 分别用本机进程运行，PostgreSQL 16、Redis 7、SeaTunnel Zeta 3.0.0、Vault 1.18、可选 MySQL 8 在独立 Docker Compose 项目内运行。Worker 在本机采用 solo 单进程，适合单机课程演示。

```powershell
# 在 ETL-Agent 目录中运行。包含独立 MySQL 探查样例
.\start.ps1 -WithMySQL

# 仅查看首次生成的五个登录账号
.\scripts\accounts.ps1

# 演示结束后，在没有作业执行时关闭应用进程和本项目的容器
.\stop.ps1
```

- 启动脚本先用 `npm.cmd run build` 生成 `frontend/dist`，再启动 FastAPI。前端改动后在 `frontend` 目录重新构建，刷新 8028 页面即可。仅在需要热更新时单独运行 `npm.cmd run dev`，开发预览使用 5174，API 请求转发到 8028。
- 启动命令可重复运行。去掉 `-WithMySQL` 可只启动主链路。首次在新电脑运行需要安装 Python 3.13、uv、Node 22、Docker Desktop 和 curl，并能访问包源。启动脚本使用 `uv sync --frozen`、`npm ci` 和本项目的镜像构建器。已安装依赖和镜像时优先复用。
- 本次因镜像仓库限流，实际启动采用 `compose.yaml` 叠加 `compose.local.yaml`。`scripts/images.py` 按 `docker/artifacts.json` 下载和校验组件并构建本地镜像。PostgreSQL 使用 Linux x64 版 PostgreSQL 16.16 二进制包。Redis 来自 Debian 包，JRE 为 Zulu 17。请用启动脚本保持镜像、初始化与数据卷一致。
- 端口只绑定回环地址。数据库控制库 `etl_control` 和演示目标库 `etl_demo` 共用 PostgreSQL 15432，分别授权。Redis 16379，Zeta 18080，Vault 18200，可选的只读 MySQL 样例 13306。无需更改本机现有的 3306、3308 或 8000 服务。
- 本机百炼从系统环境读取 `DASHSCOPE_API_KEY`。默认使用 `qwen-plus`。模型不可用时页面标明“本地规则 · 百炼未连接”，此时不能计入在线模型验收。合成需求调用百炼会使用账号额度。
- 配置和口令首次生成到本机 `.env`。保留该文件和 `storage`，删掉后重新生成会与已有数据卷中的账号不匹配。Vault 使用开发模式，重启时脚本根据本机受管副本恢复凭据。应用令牌有效期 24 小时，过期后重新运行启动脚本即可。
- 排查时先看 `/api/health/ready` 六项，再检查 `logs/api.stderr.log`、`logs/worker.stderr.log` 和 `logs/beat.stderr.log`。PyCharm 打开项目根目录，选择 `.venv\Scripts\python.exe`。调试 `main.py` 时先避免重复占用 8028 端口。

## 3. 五分钟演示

1. **设计**　用 maker 选择 A · 正常访问日志，输入“将访问日志导入分析库，错误超过 20% 就停止”。系统会询问写入模式、单位和唯一键。刷新后可从最近设计恢复。确认整表快照、毫秒、event_id 唯一，检查字段、DAG、EtlPlan 和 HOCON。
2. **冻结**　点击冻结当前版本，在版本区选择 checker 和 security，提交审批。若使用定时审批，系统立即生成首张准备单，以后按分钟间隔新建，仍需每次独立审批。演示完停用计划。
3. **审批**　各自登录 checker、security，分别核对范围、字段、预算和回滚计划。两人均通过后 operator 才能执行。驳回后需另建准备单。
4. **发布**　operator 提交执行。运行中心显示真实 jobId、平均吞吐、错误率和分流数。A 批应写入 9,800 行并隔离 200 行。重复提交相同幂等键返回原运行号。
5. **超限**　重复上述流程，使用 B · 格式漂移日志。首次超过 20% 的采样会触发中断，等待“已停止”后点击受管回滚。检查原表仍为 A 批。首次触发、停止时读入以及完成分类的数量会因采样和缓冲不同而变化。
6. **审计**　security 在安全治理运行 Benchmark，auditor 查看签名链、执行时间线和导出文件。C · 阈值边界日志的错误率正好 20%，应放行。
7. **恢复已发布表**　operator 在当前最新成功作业详情申请恢复备份。必须再次通过双人审批并提交，目标库将当前表保留为归档。若已有更新发布，系统阻止旧版本覆盖新表。

## 4. 代码阅读路线

| 位置 | 阅读重点 |
|---|---|
| `main.py`、`api`、`models` | FastAPI 入口、会话、Pydantic 请求模型和 PostgreSQL 表约束 |
| `common/config`、`common/logging`、`common/prompt` | 配置、Loguru 节点计时装饰器、独立提示词文件 |
| `utils/lm`、`utils/clients` | 百炼调用、数据库封装、远程探查、受管凭据和 Zeta REST 客户端 |
| `processor/etl_processor` | TypedDict 状态、节点和 StateGraph，使用 PostgreSQL Checkpoint 恢复中断 |
| `harness`、`processor/approval_processor` | 门禁、SHA-256 摘要、具名双人审批、5 分钟单次 Ed25519 授权、事务 Outbox |
| `workers/tasks.py`、`processor/execution_processor` | Beat 驱动投递和监督、Worker 验签、目标端分流与发布 |
| `frontend/src` | Vue 3、TypeScript、Element Plus、ECharts 及七个业务页面 |
| `benchmark`、`test`、`doc`、`screenshots` | 静态与故障用例、真实演示脚本、运行证据和截图 |

借鉴掌柜项目的工具分层、状态、日志与提示词组织。跨进程作业状态以 PostgreSQL 为准，控制台轮询。原掌柜项目和它的密钥文件均不需要参与启动。

## 5. 测试与交付

```powershell
# 在启动后执行，第一组不会发布数据
.\.venv\Scripts\python.exe -m pytest -q test/test_pipeline.py
.\.venv\Scripts\python.exe -m test.mysql_profile

# 以下两项会实际调用模型、发起审批和替换演示表，仅用于独立演示库
.\.venv\Scripts\python.exe -m test.acceptance
.\.venv\Scripts\python.exe -m test.lifecycle

# 前端类型检查和打包，随后用本机 Edge 做浏览器验收
Set-Location frontend
npm.cmd run build
node check.mjs
Set-Location ..
.\.venv\Scripts\python.exe -m scripts.package
```

`test.acceptance` 依次运行 C、A、B。`test.lifecycle` 要求这一顺序已完成，会真实轮换本项目入库凭据并使原有未执行版本失效。`scripts.package` 在上一级生成源码与截图包，不包含依赖、镜像、用户上传数据和密钥。提交前按课程要求将解压目录改为 `组名_姓名_ETL-Agent数据集成平台_数据工程`。

## 6. 实施范围

演示任务使用单一受管目标 `analytics.logs_day`。真实搬运由 SeaTunnel LocalFile 和 JDBC 完成，质量路由放在 PostgreSQL 入口触发器内，主键冲突会阻止发布。暂停功能暂停目标写入，运行预算继续计时。每次作业在受管模板中填入运行编号和凭据，冻结摘要对应模板及计划。样例为方便观察加入小幅写入延迟，吞吐值不代表生产容量。

已实测 CSV、PostgreSQL 和 MySQL 只读样例。Excel、JSON、Parquet、Oracle、Doris、ClickHouse、对象存储、HTTPS API 提供探查适配器，未全部进行真实外部联调。当前生成器限于日志快照，未实现任意数据源组合搬运或 MySQL 到 Doris 的宽表场景。

本地课程项目使用一套项目空间和一套目标库。数据库查询按项目授权，尚未完成多租户独立部署、跨主机故障切换、外部不可变存证和生产密钥托管。开发模式的初始密码和恢复凭据保存在本机，Zeta 与 Vault 管理端口仅供本机测试。避免使用真实敏感数据或直接公开部署。详见 [验收记录](doc/验收记录.md)。
