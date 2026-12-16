# Lytio AGENTS.md

## 项目目标
Lytio 是面向销售与经营团队的 AI Excel 业务分析平台。

## 技术栈
Next.js + TypeScript + Tailwind（frontend）；FastAPI/Python（backend）；PostgreSQL。

## 架构说明
- `frontend/src/app` 承载页面路由。
- `frontend/src/components` 承载可复用 UI 与业务卡片。
- `frontend/src/lib` 承载 i18n、locale/currency formatter、demo 快照与 API 工具。
- `backend` 承载 API、认证、分析引擎和迁移。
- 修改前端展示时优先复用现有 i18n 与 formatter，不引入重复翻译体系。

## 常用命令
- `cd frontend && npx.cmd tsc --noEmit`
- `cd frontend && npm.cmd run build`
- `cd frontend && npm.cmd run demo:check`
- `backend\.venv\Scripts\python.exe -X utf8 tests\regression\run_regression.py`

## 目录导航
- 页面：`frontend/src/app`
- 共享 UI：`frontend/src/components`
- i18n/formatter/demo：`frontend/src/lib`
- 后端：`backend`
- 回归：`tests/regression`

## 必须遵守
- 保持现有代码风格与目录约定。
- 修改前确认影响范围，避免跨页面副作用。
- 关键决策、进度与风险同步更新本文件。

## 成本控制原则
- 默认选择满足任务所需的最低成本模型；复杂架构决策、跨模块修复或多方案取舍才升级到更强模型。
- Codex 模型策略：Lytio 日常开发默认使用 GLM-4.7-Flash，优先承担范围明确、模块独立且可自动验证的任务。
- 仅在涉及复杂架构、安全边界、生产数据库、生产部署、复杂故障诊断或多次执行失败时，才升级 GLM-5.3-Flash；升级前整理当前状态、错误日志、已完成步骤和具体阻塞原因。
- 禁止因模型能力不足而无限重复执行相同命令或测试；禁止自动切换到其他付费模型。
- 不增加 API 充值、套餐、平台订阅或云端资源；优先使用免费额度、现有余额和本地工具。
- 生产数据库、备份、部署和安全验证的验收标准不得因更换模型而降低。
- 每个 Phase 结束时报告模型调用成本或可获得的用量统计；无法取得准确数据时明确标记 UNKNOWN，不得估算为实际支出。
- 单次任务开始前必须列出“最小验证清单”：预计读取的文件、预计执行的测试、预计浏览器/DB 演练和停止条件；没有清单不得开始昂贵操作。
- 对同一问题连续 3 次诊断/修复失败，或同一命令重复失败，必须停止并汇报；不得继续无计划试错。
- 不通读大文件、不粘贴长日志；优先使用精确搜索、接口定义、调用链和最小片段定位问题。
- 工具输出必须限定范围；避免重复读取相同文件、重复执行昂贵命令或让子代理重复完成同一工作。
- 回归按风险分级：小改动只跑受影响专项测试；完整 regression/build/E2E 只在阶段收尾或用户明确要求时执行。本条优先于阶段模板中的“全量验证”默认预期。
- 报告只保留结论、证据路径和下一步；完整证据写入既有报告文件，不在对话中重复展开。
- 检测到 token 或费用明显异常时，暂停非必要操作，汇报已完成、剩余风险和最小继续方案，等待确认。

## 禁止事项
- 禁止修改 lock 文件、`.github/`、env 配置，除非明确要求。
- 禁止删除类命令、部署操作、破坏性数据操作，除非明确要求。
- 禁止在未验证前描述完成状态。

## 输出要求
- 汇报时区分“已完成”“已验证”“待验证”和“存在风险”。
- 不夸大完成度。

## 当前状态
- 已完成：2026-12-14 浏览器后退键丢语言修复（根仓库 main 工作区，未提交）。根因：落地页登录/注册链接无 locale、语言选择器切换不导航、无 locale 基础页后退时 Router Cache 恢复陈旧语言、HtmlLangSync 覆盖显式语言路径的 html lang。修复：i18n.ts 新增 isRoutedUiLang/localeHref/readStoredUiLang；WorkspacePage/LandingPage 链接 locale 感知 + 选择器 zh/en 路由间导航 + 陈旧语言重同步；登录/注册视图互链与成功跳转 locale 感知；HtmlLangSync 在 /zh、/en 路径不覆盖。验证：Edge headless 真实浏览器 CDP 流（本地 dev server）34/34 PASS（zh/en 路由流 10/10×2，ja/de 选择器流 7/7×2），`tsc --noEmit` PASS。证据：`_lang_back_verify_results.json`、`_lang_back_verify_shots/`、进度文件第 27 节。未验证：真实登录成功跳转（本地无后端）、登录失败场景浏览器实测；忘记密码页面不存在。未 commit/push/部署；生产仍运行旧前端代码。
- 已完成：2026-12-14 发布执行。PR #1 已合并（`merged_at=2026-12-14T08:21:13Z`，`merge_commit_sha=09fa895`）；Vercel 生产前端 `success`，`www.lytio.co/zh` 200。Railway lytio 后端部署 `failure`×2，服务 Crashed，根因=migration 014 未在生产执行（启动 fail-fast 校验缺 `project_file_cleanup_tasks` 表），生产 API 502。
- 已解决：Migration 014 生产执行与后端恢复（2026-12-15 用户生产确认）。生产 `schema_migrations` 中 014 状态 completed、checksum 与仓库一致，`project_file_cleanup_tasks` 表及索引存在；Railway lytio 已重新部署成功，`/health` 的 status/api/database 均 ok，中文主页正常，管理员登录成功。此前本机到 Railway 数据面 3 次失败（公网代理 TLS 挂起×2、SSH reset×1）的阻塞通过用户手动执行解除；过程记录见 `LYTIO_BETA_RELEASE_PROGRESS.md` 第 25/26/28 节与 `LYTIO_MIGRATION014_PRODUCTION_HANDOFF_20261214.md`。
- 已完成：2026-12-12 发布进度归档；本地候选 `28529ae` 含 Action/Outbox/Chat 三项安全修复；生产加密备份 SHA256 一致，本地恢复演练通过。PR #1 Open，远端 `2264572` 为文档清理提交；Vercel Preview Ready，Railway/生产实时状态未核验。基准文件：`LYTIO_BETA_RELEASE_PROGRESS.md`。
- 已完成：M2.14.5.x locale/currency consistency、Logo replacement、Logo size hotfix。
- 已完成：M2.14.5.x 四项 UI/Locale 精准修复并通过生产验证。
- 已完成：Phase 11 迁移状态表/advisory lock、action event outbox、最终浏览器回归；13/13 focused runners、regression、TypeScript、build、`git diff --check` 通过。
- 已完成：Phase 12 上线阻断项收敛；Feedback 浏览器断言修复，剩余阻断项归入用户/负责人决策。
- 已完成：Phase 8-G 本地 PostgreSQL 18 恢复与审计；恢复 PASS，但上传卷只读 SSH 无输出被阻断，文件一致性 NOT_VERIFIED。
- 已完成：Phase 10-A4 Cloudflare Worker 重新部署与生产验证；Worker Secret 已复用且未输出明文。
- 已完成：Phase 10-B-R2 Railway 官方隧道 + Docker PG18 pg_dump 逻辑备份；备份 PASS，`pg_restore --list` TOC 111，本地恢复尝试两次失败（挂载路径/I/O），最终状态 `PASS_LOGICAL_BACKUP_ONLY`。
- 已完成：Phase 10-B-R3 Railway 隧道进程链关闭（38776/36636/19540 全部退出，端口 56297 无监听），5 个含凭据临时文件全部删除并复核，最终状态 `PASS_PHASE10B_R3_SECURITY_CLEANUP`。
- 已完成：Phase 10-B-R4 凭据轮换只读审计与方案设计，最终状态 `PASS_WITH_UNKNOWN`。关键发现：lytio 的 DATABASE_URL 为本地硬编码（非 Railway 引用变量），推荐方案 A（原地修改 POSTGRES_PASSWORD 后同步更新 lytio 并重新部署）。
- 已完成：Phase 10-B-R4.1 轮换前只读核查，最终状态 `PASS_WITH_UNKNOWN`。lytio DATABASE_URL 为内网硬编码（无 SSL 参数），引用转换 SAFE；公网入口未启用；practical-happiness 也硬编码连接（当前未运行）；R4.1-F 数据变化核查 `UNKNOWN_NOT_CHECKED`（用户确认跳过）。
- 已完成：Phase 10-B-R5 DATABASE_URL 引用转换与 R5-F JWT 生产 commit 恢复，最终状态 `PASS_PHASE10B_R5_F_JWT_RESTORED`。lytio 恢复运行 `0b306640`（JWT 修复），部署 `ea603852`。关键发现：Railway CLI `variable set` 将 `${{Postgres.DATABASE_URL}}` 展开为具体 URL 存储（非模板引用），轮换时 lytio DATABASE_URL 不会自动同步；变量修改触发 Railway 从 main 最新构建曾导致 commit 意外漂移，已通过 worktree 精确上传恢复。
- 已完成：Phase 10-B-R6 生产 PostgreSQL 密码轮换，最终状态 `PASS_PHASE10B_R6_ROTATION_COMPLETE`。通过 Railway Dashboard 官方 Regenerate 执行（Postgres 新部署 `a82090eb`），Volume 保留，Railway 自动同步 lytio.DATABASE_URL 密码并自动重新部署 lytio（`6de23a05`），运行 commit 保持 `0b306640`，/health database ok，JWT 边界 5 项 401 全通过。重要发现：Railway 通过值指纹跟踪自动更新了展开值中的密码并重用上次部署快照（未从 main 构建）。
- 阻塞中：Phase 10-B-R7 轮换后新备份 `BLOCKED_PHASE10B_R7`。三次尝试均失败：第 1 次 pg_dump SSL EOF（遗漏 PGSSLMODE=disable，0 字节文件保留）；第 2 次 tunnel 90 秒未就绪；第 3 次（R7-FINAL 授权的最终尝试）tunnel 进程立即退出 code=1（错误文本未捕获），pg_dump 未执行，进程树已清理。官方 Backups 需 Pro 套餐（禁止升级）且当前无备份；tunnel+pg_dump 是 Hobby 下唯一完整逻辑备份路径但本机当前不稳定。恢复能力仍未验证，R2 备份仍是唯一可用逻辑备份（轮换前）。
- 已完成：Phase 11 Beta Release Gate 综合核验，最终状态 `PASS_PHASE11_BETA_GATE_READY_FOR_DECISION`（核验完成供决策，非部署授权）。生产运行 `0b306640` 健康。P0：Edge Origin 绕过缺口（Railway 默认域名实测 200 直连）+ Migration 013 未执行（候选部署前置）。P1：R6 后无备份+恢复未验证、生产无 rate limiting（候选中有）、retention 政策待批、AI Provider 未授权、生产配置扫尾。报告：PHASE_11_BETA_RELEASE_GATE_CONSOLIDATED_REPORT.md。
- 已完成：Beta Finalization 低成本执行。`LYTIO_BETA_FINALIZATION_REPORT.md` 状态 `READY_FOR_USER_LAUNCH_AUTHORIZATION`；Retention V2 仍为待批草案，双语告知稿 `BETA_USER_NOTICE_DRAFTS.md` 待审；管理员仍需用户提供 email 并单独授权 SQL。候选 worktree 中新增 `/zh`、`/en` 及对应 login/register 固定语言路由，本地 TypeScript/build PASS；线上实测这些 URL 仍 404，需未来前端部署生效。生产数据库、Railway、Cloudflare、Vercel 均未修改。
- 已完成：Beta Finalization 执行收尾。Retention 临时政策写入 `LYTIO_BETA_RETENTION_TEMPORARY_POLICY.md`（Feedback 180 天、错误 90 天、Growth 365 天、备份最新 3 份/90 天，全部人工授权执行），双语告知稿已按临时政策更新。管理员目标 `14899941@qq.com` 只读核验 UNKNOWN（本地 tunnel 未就绪且连接被拒，未再重试）；未执行管理员 SQL。语言入口本地 TypeScript/build PASS，但 Vercel CLI 登录连续 Unicode 错误，部署保持 BLOCKED，未 push/merge/link/部署。报告：LYTIO_BETA_FINALIZATION_EXECUTION_REPORT.md。
- 已完成：前端语言入口生产部署。Vercel 部署 `dpl_FdNU41U23Ak5TU91eXyjh9gDZQQS` READY 并绑定 `www.lytio.co`；六个 `/zh`、`/en` 路由全部 200，浏览器渲染语言正确。验证期间发现非致命 React hydration #418 console warning，页面仍正常渲染；保留为后续前端任务。报告：LYTIO_BETA_FRONTEND_DEPLOYMENT_REPORT.md。
- 只读阻塞：生产管理员账号核验 `14899941@qq.com` 保持 UNKNOWN。Railway 生产服务身份已确认，但本地 Railway tunnel 30 秒未就绪且未执行查询；未写库、未授权管理员。报告：LYTIO_PRODUCTION_ADMIN_ACCOUNT_READONLY_REPORT.md。
- 已完成：生产管理员账号只读核验最终为 `ADMIN_ACCOUNT_NOT_FOUND`。Railway Console 只读事务查询 `14899941@qq.com` 匹配 0 条；未写库、未授权管理员。报告：LYTIO_PRODUCTION_ADMIN_ACCOUNT_READONLY_REPORT.md。
- 已完成：Demo 货币本地化修复（未部署）。修复 Landing 5 处漏传 `demoCurrencyForLang` 的 Demo 调用，统一 zh=CNY、en=USD、ja=JPY、de=EUR，新增 `demo:currency:check` 和 formatter 回归测试。TypeScript、demo:check、build、本地中英文渲染检查全部 PASS；Demo 金额未转换或改写。报告：LYTIO_DEMO_CURRENCY_LOCALIZATION_AUDIT_REPORT.md。
- 已完成：生产管理员授权。Railway Console 事务确认用户 `14899941@qq.com` 唯一匹配且 ID=94，`is_admin` 从 false 更新为 true，`UPDATE 1` 后 COMMIT 成功，生产管理员数量为 1。仅修改该单一字段；未创建账号或变更其他权限。报告：LYTIO_PRODUCTION_ADMIN_PERMISSION_GRANT_REPORT.md。
- 已完成：全语言 Demo 货币修复（未部署）。Demo 货币改为显式 `DEMO_CURRENCY_BY_LANG`（zh=CNY、en=USD、ja=JPY、de=EUR），补齐 Business Memory 上一期金额货币，新增 `demo:currency:check` 与 `i18n:routes:check` 回归门禁；TypeScript、formatter 测试、build、demo:check、diff check 全 PASS。上传文件货币识别需求记录在 `docs/product/PRODUCT_OPTIMIZATION_BACKLOG.md`。报告：LYTIO_DEMO_CURRENCY_FIX_REPORT.md。
- 已完成：Demo 货币修复生产部署与验证。Vercel 部署 `dpl_6LsF14N5fbXCAsTCy9BHM8QQZQC6` READY 并绑定 `www.lytio.co`；六条 zh/en 路由全部 200；线上 Demo zh/en/ja/de 货币分别为 CNY/USD/JPY/EUR。原 React hydration #418 warning 仍存在，不是新回归。报告：LYTIO_DEMO_CURRENCY_DEPLOYMENT_REPORT.md。
- 已完成：轻量 UI 美化最终验证。生产构建 PASS；本地桌面/移动截图完成，导航、Hero、Demo 和四语言货币切换正常。遗留：移动端 Demo 数据表横向溢出。报告：LYTIO_LIGHTWEIGHT_UI_POLISH_REPORT.md。
- 已解决：Demo 移动端横向溢出。`demo/page.tsx` 中验证/Schema 表格改为容器内滚动，桌面无溢出，移动 375px 页面宽度与滚动宽度一致；截图保存在 `beta-operations/ui-polish-screenshots/mobile-overflow-fix/`。
- 已完成：UI 美化生产部署 `dpl_2S8vZ7wjVnLbex1eX267WTfgrMUi` READY 并绑定 `www.lytio.co`；7 个路由 200，四语言货币 PASS。遗留：移动 Demo Business Growth Record 卡片仍造成 22px 横向溢出。报告：LYTIO_UI_POLISH_PRODUCTION_DEPLOYMENT_REPORT.md。
- 已完成：Phase 12-A Edge Origin P0 修复预检，最终状态 `PASS_PHASE12A_READY_FOR_EXECUTION_DECISION`。EdgeOrigin middleware 审计：外层最先执行、fail-closed（无 secrets 全 403）、Host 严格规范化（大小写/尾随点/端口/userinfo/重复 header 全防）、恒时比较、exempt 仅 /health+/api/config/ai-policy+preflight。**关键发现：Worker fetch 覆盖 Host 为 lytio-production.up.railway.app，PUBLIC_API_HOSTS 必须配置 api.lytio.co,lytio-production.up.railway.app 双域名**；Cloudflare Secret 不可读→无中断顺序=先更新 Worker Secret（旧 backend 不校验 inert）→ Railway 变量 --skip-deploys → worktree 部署候选。Migration 013 纯新增幂等无锁业务表；runner 无单文件模式但 011/012 checksum 跳过等效；DB_BACKUP_CONFIRMED=true 安全门需用户决策（R2 恢复未验证 vs P0 修复优先）。Rate limiter process-local 单 replica 有效，auth/upload/workbook/AI 全覆盖。报告：PHASE_12A_EDGE_ORIGIN_P0_REMEDIATION_PREFLIGHT_REPORT.md。
- 已完成：Phase 12-B Cloudflare Origin Secret 轮换，最终状态 `PASS_PHASE12B_CLOUDFLARE_SECRET_UPDATED`。新 Secret（64 字符 base64url，CSPRNG）已存入 Windows Credential Manager（Target: Lytio/Production/EDGE_ORIGIN_AUTH_SECRET）并经用户在 Edge Dashboard 手动部署到 lytio-api-proxy 的 ORIGIN_AUTH_SECRET binding。验证：/health 200 database ok（Worker→Railway 新 Secret 链路正常）、Backend 6de23a05/0b306640 未变、Origin 未变、无异常错误。凭据处理全程无明文输出/落盘/剪贴板。in-app browser 无法完成 Cloudflare 登录（OAuth/Turnstile 被内嵌浏览器拦截），改用用户 Edge 会话手动操作。
- 已完成：Phase 12-C~F Edge Origin P0 修复连续执行，最终状态 `PASS_PHASE12_EDGE_ORIGIN_P0_REMEDIATED`。**Phase 11 P0 全部关闭**：Migration 007-013 已执行（12-C 发现 007-012 从未生产应用、首次 013 事务因缺 schema_migrations 表干净回滚，修正序列单事务完成全部迁移+状态记录）；Railway EDGE_ORIGIN_AUTH_SECRETS+PUBLIC_API_HOSTS 双域名已设置（stdin+CredMan，--skip-deploys 无漂移）；候选 1a86156 已部署（b7b2a1a0，git archive 干净导出规避脏文件，启动失败经迁移补全后 redeploy 恢复）；验证矩阵全通过：直连 Railway 域名 403 阻断（P0 缺口关闭）、Cloudflare 正常入口 200、JWT 边界 5 项 401、上传边界 401、AI fail-closed、限流单副本生效。当前生产：b7b2a1a0 运行 1a86156，/health 200 database ok。遗留：R6 后无备份（R7 阻塞）、恢复未验证、schema_migrations 000-006 为对象存在性证据回填、rate limiting process-local 单副本限制。
- 已完成：Phase 13 低成本备份与恢复路径只读调查，最终状态 `PASS_PHASE13_READ_ONLY_ASSESSMENT`。**关键发现：Railway Console Files 面板支持容器文件 Download（实测 8.7 KB 文件下载至本地 Downloads，SHA256/大小/首尾行校验通过）+ Upload 上传**——浏览器 WebSocket 通道稳定（12-C 已证明），完全绕过 R7 不稳定的 CLI tunnel。Docker 数据根 /var/lib/docker（WSL2 C 盘），named volume 可规避 D 盘 bind-mount initdb I/O 失败。D 盘 45.73 GB 充足，本地无 PG 客户端（恢复用容器内 pg_restore 18）。最优方案：容器内 pg_dump → Console Download → 本地 D 盘 → 本地 Docker named volume pg_restore 隔离恢复。Railway 原生 Backups 需 Pro（禁止）。报告：PHASE_13_READ_ONLY_BACKUP_AND_RECOVERY_OPTIONS_REPORT.md。
- 已完成：Phase 13-B 生产 PostgreSQL 18 逻辑备份，最终状态 `PASS_PHASE13B_PRODUCTION_BACKUP_VERIFIED`。Console 容器内 pg_dump（退出码 0）→ Files Download（用户手动）→ D 盘 `phase13b_backup_20261123T215458`。**备份 525,355 字节，MD5 71B48822AD304F26E7A9DCCFDD774D5B、SHA256 BCAC42938656B5F7BC872A820FE436208417ED6C15E8A603AF06E3B6541BC4FE 容器与本地三重一致**。TOC 199 项（R2 111→+88），007-013 全部对象（ai_usage/outbox/growth/feedback/err_rep/release/schema_mig/users TABLE+DATA+CONSTRAINT）TOC 覆盖确认。**R6 轮换后首次有效备份**，覆盖完整当前 schema。恢复能力仍待 R8 验证。报告：PHASE_13B_PRODUCTION_POSTGRES_BACKUP_REPORT.md。
- 已完成：Phase R8 隔离恢复演练，最终状态 `PASS_PHASE_R8_ISOLATED_RESTORE_VERIFIED`。**Phase 13-B 备份实际可恢复性已证明，端到端恢复能力缺口关闭**。流程：named volume `lytio_restore_pgdata` + 容器 `lytio-r8-restore-db`（PG18+ 挂载点约定为 /var/lib/postgresql；首名容器因挂载点失败按无 docker rm 规则保留为证据，功能容器用 -db 后缀）→ docker cp + SHA256 一致 → pg_restore --exit-on-error 退出码 0 → 16 表全部还原（schema_migrations 011/012/013 completed 与生产一致、users 93 行真实数据、projects 85、analysis_runs 105、索引 74、FK/PK 确认）→ 生产隔离证明（无 Railway 引用，/health 全程 200）。资源保留：容器/Volume/dump 均保留为证据（增量 <10 MB）。报告：PHASE_R8_ISOLATED_POSTGRES_RESTORE_REPORT.md。
- 已完成：Phase 14 最终 Beta Release Gate（A-G 七个子阶段），最终状态 `PASS_PHASE14_BETA_GATE_READY_FOR_USER_DECISION`。**全部技术 P0 关闭，生产可开放真实用户自助注册（注册 API 已在线可用，无开关变量，无需部署）**。14-B 上传快照：**Upload Volume 为空（仅 lost+found，无用户文件），97 条 stale DB 引用对应的文件确认不存在**（Phase 9 审计风险成为事实）；归档 141 字节下载验证（MD5 fe56269a... 一致）。14-C 限流：代码+测试验证通过，生产动态触发 NOT_LIVE_VERIFIED（无安全测试路径）。14-D Retention 草案：清理 CLI 已实现（3 类 dry-run），天数待用户决策，**账户自删端点未实现**（合规决策项）。14-E AI：关闭 fail-closed，Provider 配置完整，保持关闭。14-F 配置扫尾：JWT_SECRET 86 字符强、CORS 默认覆盖生产前端、**ADMIN_EMAILS 无代码实现（is_admin 指派=手动 SQL）**。剩余：Retention 天数/账户删除策略/AI 启用时机=用户决策；rate limit 实测/账户自删实现/Outbox 调度器=上线后迭代。报告：PHASE_14A~14G 五份 + PHASE_14G_FINAL_BETA_RELEASE_GATE_REPORT.md。
- 已完成：最后运营准备 Read-only Phase，最终状态 `READY_FOR_USER_LAUNCH_AUTHORIZATION`。任务 A 现状核对（生产 b7b2a1a0/1a86156 健康、注册接口 422 验证错误=在线可用）；任务 B Retention Policy V2 草案（8 类数据全覆盖：账户删除=管理员代删 5 工作日方案、上传文件随项目级联已实现、feedback 180d/error 90d/growth 365d 草案、备份滚动 3 份 90d、无自动调度 Beta 手动足够）；任务 C 管理员核验：**admin_count=0/93 用户**（ADMIN_EMAILS 无代码实现，is_admin 指派=手动 SQL）、Feedback 管理 API 403 权限校验确认普通用户不可访问；任务 D 用户告知草案（如实说明 Beta 状态/AI 关闭/删除申请方式/未实现限制，不承诺不存在的能力）；任务 E 汇总：**技术门槛全过，剩余=用户决策（Retention 天数/管理员 email/告知稿审阅/账户删除方式）**。最小授权需求：一条 SQL 指派管理员。报告：LYTIO_BETA_LAUNCH_OPERATIONS_READY_REPORT.md。
- 已解决：Phase 10-B/R1 备份阻塞已通过 Phase 13-B（Console pg_dump + Files Download，R6 后 525,355 字节有效备份）和 Phase R8（隔离恢复演练 PASS）关闭；原 R7 Tunnel 路线废弃，Console 路线为当前标准备份方法。
- 已解决：Phase 10-B 生产部署阻塞已通过 Phase 12-C~F 关闭（Migration 007-013 已应用、EdgeOrigin 变量已配置、候选 1a86156 已部署并验证、恢复能力已证明）。当前生产运行候选版本，Origin Protection 生效。
- 已知问题：根目录存在大量历史未跟踪报告与调试文件，未纳入功能提交。
- 已知问题：生产数据库密码曾在 Phase 10-B-R2 工具转录和临时文件中出现；临时文件已删除，但工具转录不可逆，密码应视为可能暴露，建议生产切换前轮换凭据。
- 已知问题：真实 AI Provider、生产备份恢复、限流拓扑、Retention 审批和生产配置仍未关闭，生产部署保持 FALSE。

## 维护规则
- 新决策、新坑、进度变化时更新本文件。

- 已完成：2026-12-15 管理员后台简体中文改造（分支 codex/admin-console-chinese-only，待审 PR）。网站访问分析与反馈管理固定使用简体中文，不再读取/切换用户端语言；移除语言选择器；后台返回链接指向 /zh；分析指标标题、统计口径提示、来源/阶段/不可用原因映射为中文；反馈优先级映射为紧急/高/中/低；不再向管理员展示匿名 IP 哈希值，只显示序号。未改后端 API、数据库、统计口径、鉴权或用户端四语言；未合并、部署或操作生产。代码已推送到独立分支，TypeScript/build 尚待 CI 或本地验证。仓库 main 未找到 LYTIO_BETA_RELEASE_PROGRESS.md（该文档为用户本地 D: 路径文件），因此本次未能同步更新本地进度文档。


- 进行中：PR #3 AI 费用保护与管理员监控修正（2026-12-16）。PR 分支同步最新 main；管理员 AI 用量页固定简体中文，告警代码映射为业务中文；用量报表将 Provider 已返回的 Token 与处理中预留 Token 分开统计，并排除被拒绝请求对实际调用量的虚增。预算保护内部仍将有效预留计入预算占用。PR 保持 Open，未合并、未执行 Migration 015、未修改生产变量、未开启 AI；待专项测试与 CI/Preview 核验。
