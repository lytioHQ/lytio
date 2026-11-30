# Lytio 全站视觉统一 — ChatGPT 交接报告

## 任务目标

将 Demo、登录、注册、已登录项目主页和独立 `/workspace` 分析工作台统一到已确认的首页视觉体系（深海军蓝 `#0A1834` / 暖白 `#FBF8F1` / 浅蓝 `#E8EFF3` / 柔和绿 `#E2EAE3` / 古铜 `#B48A57`），保持业务逻辑、API、数据库和认证不变。

## 受保护基线

* 分支：`codex/lytio-visual-unification-20261129`
* 基线 HEAD：`010b819c3c45ab990204500b4f7eff31fdaa5333`
* 备份分支：`codex/backup/pre-visual-unification-20261129`
* 源工作区：`.worktrees/lytio-growth-feedback-integration`（未改动）
* 开发工作区：`.worktrees/lytio-visual-unification-20261129`
* 快照与源工作区逐文件哈希比对 52/52 一致

## 修改文件清单（26 个文件）

### 全局样式与设计系统

1. `frontend/src/app/globals.css` — 新增 `editorial-page` 设计系统、CSS 变量、编辑式章节 band（warm/blue/green/paper/navy）、卡片/输入框/表格/状态标签样式
2. `frontend/src/components/ui/Button.tsx` — 新增 `editorial`、`editorial-soft`、`editorial-outline` 三种按钮变体
3. `frontend/src/components/ui/Card.tsx` — 新增 `editorial`、`editorial-dark`、`editorial-blue`、`editorial-green` 四种卡片变体
4. `frontend/src/components/BetaBanner.tsx` — 改为浅蓝底色 + 古铜徽章
5. `frontend/src/components/LanguageSelector.tsx` — 改为编辑式浅色风格
6. `frontend/src/components/FeedbackWidget.tsx` — 改为深蓝按钮 + 暖白卡片
7. `frontend/src/components/security/SecurityNotice.tsx` — 改为 editorial-card

### Demo 页面

8. `frontend/src/app/demo/page.tsx` — 完整重构为编辑式分章节布局：暖白/浅蓝/柔和绿/报告纸交替章节；健康度卡使用深海军蓝焦点样式；表格容器滚动
9. `frontend/src/components/business/BusinessHealthCard.tsx` — 新增 `tone="editorial"` 深蓝焦点变体
10. `frontend/src/components/business/ExecutiveSummaryCard.tsx` — 新增 `tone="editorial"` 变体

### 登录与注册

11. `frontend/src/components/auth/LoginPageView.tsx` — 重构为桌面分屏（左侧深蓝品牌区 + 右侧暖白表单），移动端纵向堆叠；新增 Logo、古铜分隔线、编辑式输入框
12. `frontend/src/components/auth/RegisterPageView.tsx` — 同上结构，保留密码校验和认证逻辑

### 已登录项目主页

13. `frontend/src/components/workspace/WorkspacePage.tsx` — 主容器使用 `editorial-page`；Header 改为暖白编辑式；项目卡片改为 editorial-card；Modal 改为暖白编辑式

### 独立 `/workspace` 分析工作台

14. `frontend/src/app/workspace/page.tsx` — 主容器使用 `editorial-page`
15. `frontend/src/components/workspace/WorkspaceHeader.tsx` — 改为暖白编辑式 header
16. `frontend/src/components/workspace/SectionCard.tsx` — 改为 `editorial-card`
17. `frontend/src/components/workspace/SummaryCards.tsx` — `MetricCard variant="editorial"`
18. `frontend/src/components/workspace/ActionPlaceholderCard.tsx` — `Card variant="editorial"`
19. `frontend/src/components/PipelineTimeline.tsx` — `Card variant="editorial"`
20. `frontend/src/components/BusinessInsightJourney.tsx` — `Card variant="editorial"`
21. `frontend/src/components/ContinueAnalysisPanel.tsx` — `Card variant="editorial"`
22. `frontend/src/components/AnalysisHistoryPanel.tsx` — `Card variant="editorial"`
23. `frontend/src/components/RecommendedActionCards.tsx` — `Card variant="editorial"`
24. `frontend/src/components/AnalysisReport.tsx` — 报告头部改为深蓝编辑式；健康度/摘要卡传入 `tone="editorial"`
25. `frontend/src/components/ChatPanel.tsx` — 对话区域改为编辑式暖白卡片和深蓝按钮
26. `frontend/src/components/RecommendationCards.tsx` — 改为编辑式圆角风格

## 验证结果

| 检查项 | 结果 |
|--------|------|
| TypeScript (`tsc --noEmit`) | **PASS** |
| Production Build (`npm run build`) | **PASS**（23 页） |
| `demo:check` | **PASS** |
| `demo:currency:check` | **PASS** |
| `i18n:routes:check` | **PASS** |

## 截图

**状态：未完成**。实施和验证通过后，准备截取 14 张截图（7 页 × 桌面/移动）时任务被中断。

已建立本地生产预览：`http://127.0.0.1:3102`。

已登录项目主页需要 Mock API（本地端口 8000）；已尝试启动但进程立即退出，截图未生成。

## 当前 Git 状态

```
分支: codex/lytio-visual-unification-20261129
HEAD: 010b819c3c45ab990204500b4f7eff31fdaa5333
状态: 26 个文件已修改（未暂存，未提交）
新增: 0 个文件
删除: 0 个文件
```

## 未解决问题

1. 14 张截图未生成（任务在截图阶段中断）
2. 已登录项目主页需要 Mock API 或真实后端；Mock API 启动尝试失败（进程立即退出）
3. 独立 `/workspace` 分析工作台的 AnalysisReport 内部深层子组件在 CSS 覆盖下可能出现 Tailwind utility 优先级冲突，需要浏览器实际验证
4. `BusinessActions.tsx` 内部执行记录表单/目标绑定等深层状态 UI 的编辑式覆盖可能需要微调
5. 基线快照 commit `010b819` 仍可通过备份分支 `codex/backup/pre-visual-unification-20261129` 完整恢复

## 恢复路径

如需完整恢复到视觉统一前的状态：

```bash
git checkout codex/backup/pre-visual-unification-20261129
```

或在新的 worktree 中检出：

```bash
git worktree add .worktrees/restore-baseline codex/backup/pre-visual-unification-20261129
```

## 约束确认

* 未增加付费依赖
* 未执行 Push、Merge、Rebase、部署
* 未修改 API、数据库、生产变量或认证逻辑
* 未修改原始源工作区 `.worktrees/lytio-growth-feedback-integration`
