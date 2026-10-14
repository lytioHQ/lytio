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
- 已验证：Plan A、Git 历史源码重建的 Plan B、浏览器 E1–E8、11 个 focused backend runners、TypeScript、Next build、demo:check、Growth identity API 测试、JWT fail-closed 测试。
- 已知问题：commit/push/merge/deploy 未授权；真实容器 live API smoke 因 Docker daemon 不可用未重跑；pytest/Ruff 未安装。

## 维护规则
- 新决策、新坑、进度变化时更新本文件。
