# Lytio AGENTS.md

## 项目目标
Lytio 是面向销售与经营团队的 AI Excel 业务分析平台。

## 技术栈
Next.js + TypeScript + Tailwind（frontend）；FastAPI/Python + SQLAlchemy/asyncpg（backend）；PostgreSQL。

## 架构说明
- `frontend/src/app` 承载页面路由；`frontend/src/components` 承载共享 UI。
- `frontend/src/lib` 承载 i18n、locale/currency formatter、demo、auth 和 growth tracking。
- `backend/app/api` 承载 REST API；`backend/app/services` 承载业务服务；`backend/app/models` 承载 ORM。
- `backend/migrations/*.sql` 为显式、幂等迁移；`backend/tests/run_*.py` 为 pytest-free runner。
- Growth/Feedback 数据采用第一方持久化；外部分析和监控默认关闭。
- AI 付费调用必须通过 `AiSpendGuard` 在 PostgreSQL 中共享预留和计量；`AI_ENABLED` 默认 fail-closed。
- 生产 Schema 只能由 Migration Runner 管理；生产启动只做只读 Schema 验证并 fail-closed。
- Rate Limit 通过 `app/core/client_ip.py` 统一解析来源，`TRUSTED_PROXY_CIDRS` 默认零信任。
- Action Outbox 由单进程内 worker 持续处理，使用 PostgreSQL 行锁、幂等事件和有界退避重试。

## 常用命令
- `cd frontend && npx.cmd tsc --noEmit`
- `cd frontend && npm.cmd run build`
- `cd frontend && npm.cmd run demo:check`
- `backend\.venv\Scripts\python.exe -X utf8 tests\regression\run_regression.py`
- Focused tests: `backend\.venv\Scripts\python.exe -X utf8 backend\tests\run_growth_events.py`
- Migrations: `cd backend && .venv\Scripts\python.exe migrations\migrate.py`（必须先确认隔离 DB 与备份授权）

## 目录导航
- 页面：`frontend/src/app`
- 共享 UI：`frontend/src/components`
- i18n/formatter/demo/growth：`frontend/src/lib`
- 后端 API：`backend/app/api`
- 后端服务：`backend/app/services`
- 模型与迁移：`backend/app/models`、`backend/migrations`
- 回归：`tests/regression`

## 必须遵守
- 修改前端展示时复用 i18n 与 formatter；新用户可见文案必须覆盖 zh/en/ja/de。
- Growth 事件必须 client_event_id 去重、失败降级，不得阻塞核心产品路径。
- Feedback 后台、Analytics、Release 记录必须通过 `require_admin` 服务端授权。
- 错误报告不得保存 stack trace、原始工作簿内容或完整秘密。
- 数据库修改必须走幂等 SQL 迁移并先在隔离环境验证。
- 所有会调用付费模型的入口必须接入同一 AI 额度和预算门禁；Usage 缺失时不得伪造成本。

## 成本控制原则
- 默认选择满足任务所需的最低成本模型；复杂架构决策、跨模块修复或多方案取舍才升级到更强模型。
- 单次任务开始前必须列出“最小验证清单”：预计读取的文件、预计执行的测试、预计浏览器/DB 演练和停止条件；没有清单不得开始昂贵操作。
- 对同一问题连续 3 次诊断/修复失败，或同一命令重复失败，必须停止并汇报；不得继续无计划试错。
- 不通读大文件、不粘贴长日志；优先使用精确搜索、接口定义、调用链和最小片段定位问题。
- 工具输出必须限定范围；避免重复读取相同文件、重复执行昂贵命令或让子代理重复完成同一工作。
- 回归按风险分级：小改动只跑受影响专项测试；完整 regression/build/E2E 只在阶段收尾或用户明确要求时执行。本条优先于阶段模板中的“全量验证”默认预期。
- 报告只保留结论、证据路径和下一步；完整证据写入既有报告文件，不在对话中重复展开。
- 检测到 token 或费用明显异常时，暂停非必要操作，汇报已完成、剩余风险和最小继续方案，等待确认。

## 禁止事项
- 禁止修改 lock 文件、`.github/`、env 配置，除非明确要求。
- 禁止删除类命令、部署操作、生产数据库操作，除非明确要求。
- 禁止把外部分析和监控默认开启。
- 禁止在未验证前描述完成状态。

## 输出要求
- 汇报时区分“已完成”“已验证”“待验证”和“存在风险”。
- 不夸大完成度。

## 当前状态
- 已完成：Phase 3C-A/B/B.1 集成回滚点。
- 已完成：Growth attribution/core events、Feedback persistence/admin inbox、Analytics、Error monitoring、Feature flags、Release records。
- 已完成：action_items Schema 漂移修复、Growth event 身份归属修复、生产 JWT secret fail-closed 修复。
- 已完成：Phase 20B Schema 启动安全、可信代理 Rate Limit、Outbox 持续处理/退避/监控。
- 已验证：18 个 focused backend runners、完整 backend regression、Python compileall、TypeScript、Next build、demo:check、`git diff --check`。
- 已完成：Phase 9 AI spend protection 与 Cloudflare Origin Protection 代码及非生产验证；生产部署/配置未授权。
- 已完成：Phase 9.1 生产只读核查与发布顺序方案；推荐 Worker 先行、迁移随后、Railway 严格模式最后。
- 已完成：Phase 10-A 预检；PostgreSQL 备份哈希 PASS，但上传备份未验证且 Cloudflare Transform Rules 仍 UNKNOWN，按规则阻断 Worker 部署。
- 已完成：Phase 10-A2-R1 Railway Volume 只读递归 list 和部分导出；发现 0 个普通文件，但根目录整包下载中断，状态 PARTIAL_UPLOAD_EXPORT。
- 已完成：Phase 10-A2-R2 上传路径与本地恢复数据库引用核对；发现 81 个项目级有效对象键和 23 个任务级引用，远程清单隐藏文件覆盖未证明，状态 BLOCKED_UPLOAD_STORAGE_RECONCILIATION。
- 已完成：Phase 10-A2-R3 历史上传引用核对；97 个唯一路径全部 OWNER_DIRECTORY_MISSING，0 个匹配文件，0 个孤立文件，状态 PASS_HISTORICAL_UPLOAD_REFERENCES_VERIFIED。
- 已完成：Phase 10-A 恢复执行；用户接受上传 Volume 残余风险，但 Cloudflare Transform Rules 只读检查因 ReadOnlyToken 缺少 Rulesets 授权失败，状态 BLOCKED_HEADER_TRANSFORM_RULES_UNKNOWN。
- 已完成：Phase 10-A 用户确认无冲突 Transform Rules 后尝试 Worker-first 部署；新 Worker 造成 522，已回滚恢复 200/401/CORS，状态 ROLLED_BACK_WORKER_DEPLOYMENT。
- 已完成：Phase 10-A3 Worker 显式源站转发修复；本地 Node 模拟测试 6/6 PASS，生产部署 NOT_RUN，状态 PASS_PHASE10A3_LOCAL_VALIDATION。
- 已完成：Phase 10-A4 Worker 生产重部署并保留 Secret binding；生产 200/401/CORS PASS，Phase 10-B 只读准备完成，状态 PASS_PHASE10A4_AND_PHASE10B_PREPARATION。
- 已完成：Phase 10-B 候选固化，commit `1a8615635df36b6d1fe5f69593ab0d7c88095f79`；生产备份两次尝试均未通过完整性验证，状态 BLOCKED_PRODUCTION_BACKUP。
- 已完成：Phase 10-B-R1 Railway 官方隧道备份尝试；三次隧道未就绪、一次 SSL EOF，平台手动备份不可用，状态 BLOCKED_RAILWAY_TUNNEL。
- 已验证：Railway 正式服务/部署/域名/Volume、Cloudflare Custom Domain、当前 Worker 无认证逻辑、生产 `ai_usage_events` 不存在、公开 health/CORS/auth 状态。
- 已验证：本地 PostgreSQL 18 迁移、AI 默认关闭/预算边界/共享并发预留、EdgeOrigin 单元与集成、Rate Limit、JWT security、Upload API。
- 已知问题：Cloudflare→Railway 代理拓扑和生产 `TRUSTED_PROXY_CIDRS` 尚未线上核验；Docker/PostgreSQL 并发与数据库 E2E 仍阻塞；commit/push/merge/deploy 未授权。
- 已知问题：生产 Worker 当前脚本备份、线上 Cloudflare/Railway 变量和部署核验仍未执行；生产迁移和配置需单独授权。
- 已知问题：Phase 9 变量与 `ai_usage_events` 均未上线；生产 Header Transform Rules 状态 UNKNOWN；AI 启用前仍需输入大小限制与过期预留清理。
- 已知问题：生产上传文件仍无完整可验证备份；Cloudflare ReadOnlyToken 缺少 Rulesets Read 权限。
- 已知问题：Railway 官方 Volume Files CLI 对根目录整包下载未完成；目前仅确认递归 list 未发现普通文件且唯一系统目录可下载。
- 已知问题：本地恢复数据库仍存在有效上传对象引用；不能把 Volume 当前 0 个普通文件视为“无用户上传文件需备份”的证明。
- 已知问题：Cloudflare ReadOnlyToken 不能读取 Request Header Transform Rules；Worker 部署仍被 Transform Rules UNKNOWN 阻断。
- 已知问题：Phase 9 Worker 候选缺少显式 Railway 源站转发，生产部署导致 522；需先做最小代码修正。
- 已验证：Phase 10-A3 Worker 本地 Node 模拟测试覆盖固定 Railway origin、Header 覆盖、Host 剥离、GET/HEAD/POST/OPTIONS、CORS 和 fail-closed；真实 Cloudflare Runtime 仍待重新部署后验证。

## 维护规则
- 新决策、新坑、进度变化时更新本文件。
