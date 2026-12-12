# Lytio Hydration #418 修复报告

## 1. 结论

React hydration #418 已修复。

根本原因是服务端首屏语言默认为 `zh`，而客户端在 hydration 前通过 `resolveInitialUiLang()` 读取 `navigator.language`。非中文浏览器会把首屏语言解析为 `en`，导致服务端与客户端首屏文本不一致。

修复后，服务端从现有语言 cookie 解析首屏语言，并通过 `InitialUiLangProvider` 传递给客户端；客户端 hydration 前只使用服务端传入的语言，不再读取 `navigator.language`。

## 2. 修复方案

### 首屏初始化流程

1. `RootLayout` 读取 `excelpilot_ui_lang_detect` cookie。
2. 有效 cookie 值作为 `htmlLang` 写入 `<html lang>`。
3. 同一 `htmlLang` 通过 `InitialUiLangProvider` 传入客户端。
4. 客户端首屏通过 `useInitialUiLang()` 使用相同语言。
5. `/zh`、`/en` 等强制语言路由继续通过 `forcedLang` 覆盖。
6. 用户手动切换语言仍通过 `persistUiLang()` 写入 localStorage、cookie 和 `<html lang>`。

### 语言解析优先级

hydration 前的 `resolveInitialUiLang()` 只使用：

1. 服务端写入的 `<html lang>`
2. 语言 cookie
3. 默认 `zh`

不再读取 `navigator.language`，避免 hydration 前引入客户端独有状态。

## 3. 修改文件

以下为本轮 hydration 修复涉及文件：

| 文件 | 修改目的 |
|---|---|
| `frontend/src/lib/InitialUiLangContext.tsx` | 新增最小 UI 语言上下文，把服务端 cookie 语言传入客户端 |
| `frontend/src/app/layout.tsx` | 从 cookie 解析语言，写入 `<html lang>`，并包覆 `InitialUiLangProvider` |
| `frontend/src/lib/i18n.ts` | `resolveInitialUiLang()` 改为 hydration-safe 逻辑，不再读取 `navigator.language` |
| `frontend/src/lib/useUiLang.ts` | 首屏语言改用上下文传入值 |
| `frontend/src/lib/useAnalysisPipeline.ts` | 同上 |
| `frontend/src/components/FeedbackWidget.tsx` | 首屏语言改用上下文传入值，消除 hydration 不一致 |
| `frontend/src/components/HtmlLangSync.tsx` | hydration 后使用上下文语言同步 `<html lang>` |
| `frontend/src/components/workspace/WorkspacePage.tsx` | 未强制语言时首屏使用上下文传入值 |

## 4. 验证结果

| 检查项 | 结果 |
|---|---|
| TypeScript | PASS |
| Production Build | PASS，23 页 |
| `demo:check` | PASS |
| `demo:currency:check` | PASS |
| `i18n:routes:check` | PASS |

### 浏览器 hydration 验证

使用本地生产构建 `http://127.0.0.1:3102` 对以下 8 个路由创建独立浏览器标签页并检查控制台：

- `/zh`
- `/en`
- `/demo`
- `/workspace`
- `/zh/login`
- `/zh/register`
- `/en/login`
- `/en/register`

结果：

| Route | Errors | Hydration #418 |
|---|---:|---:|
| `/zh` | 0 | 0 |
| `/en` | 0 | 0 |
| `/demo` | 0 | 0 |
| `/workspace` | 0 | 0 |
| `/zh/login` | 0 | 0 |
| `/zh/register` | 0 | 0 |
| `/en/login` | 0 | 0 |
| `/en/register` | 0 | 0 |

### Cookie 语言验证

通过 HTTP 请求检查服务端 HTML 输出：

| Cookie | `<html lang>` |
|---|---|
| `excelpilot_ui_lang_detect=en` | `en` |
| `excelpilot_ui_lang_detect=zh` | `zh` |
| 无 cookie | `zh` |

服务端与客户端首屏语言通过同一个 `InitialUiLangProvider` 值保持一致。

## 5. 当前工作区状态

- 工作区：`D:\Users\徐捷\Documents\lytio\.worktrees\lytio-visual-unification-20261129`
- 分支：`codex/lytio-visual-unification-20261129`
- HEAD：`010b819c3c45ab990204500b4f7eff31fdaa5333`
- 当前修改：31 个已修改文件 + 2 个未跟踪文件
- 未提交、未 Push、未 Merge、未 Rebase、未部署

### 修改组成

1. 全站视觉统一修改：保留
2. 登录/注册 Logo 修复：保留
3. Hydration #418 修复：新增

## 6. 恢复检查点

| 检查点 | 分支 | Commit | 用途 |
|---|---|---|---|
| A | `codex/backup/pre-visual-unification-20261129` | `010b819c3c45ab990204500b4f7eff31fdaa5333` | 全站视觉统一前基线 |
| B | `codex/checkpoint-b/visual-unification-20261129` | `46eca5fcbd3adf23214ace6cb2f1b69364341ff1` | 全站视觉统一后、hydration 修复前 |

检查点 A 和 B 均未覆盖。

## 7. 未解决事项

- 当前 31 个文件修改未提交，等待用户验收后再决定是否提交。
- Mock API 仍只在本地使用，未接入真实认证或数据库。
- 全站视觉统一和 hydration 修复均未部署。
