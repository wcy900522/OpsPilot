# OpsPilot 全局布局审计

2026-12-14，分支 `feature/knowledge-center-phase1`，HEAD `71ca470c72590e23224b4f0d5f801ff302d2344e`。开始时 Git 有 540 条状态记录，包含 254 个修改、216 个未跟踪项、6 个暂存删除和 64 个未暂存删除。保留分支与暂存区。以 12 月 9 日线上前端为基线，工作区单独备份。

## 导航和内容宽度

`frontend/src/router/index.ts` 使用 `frontend/src/layouts/DefaultLayout.vue`。Chromium 挂载该布局与知识库首页，测量 `.default-layout > .sidebar + .main-container`、`.topbar`、`.breadcrumb`、`#workspace-content` 及 RouterView 输出的 `.knowledge-page > .kc-header`。完整样式见[浏览器证据](OpsPilot-Knowledge-UI-Browser-Evidence.md)。

1920px 展开时，Flex 根容器宽 1920px，侧栏 `position:static`、`flex-shrink:0`、宽 224px。右侧 `flex:1`、`min-width:0`，实际宽 1696px。顶部高 56px，左右内边距 24px。内容从 x=224 开始，内边距 0，`overflow:auto`。折叠后侧栏缩至 64px，右侧增至 1856px。没有额外的二级导航节点、重复偏移或固定定位占位。

`frontend/src/views/knowledge/KnowledgeHome.vue` 原先给 `.knowledge-page` 设置 `max-width:1460px`、`margin:0 auto` 和 `padding:2px 2px 36px`。展开时浏览器分配左右各 118px 外边距，正文距导航 120px。折叠时外边距增至 198px，正文距导航 200px。两次标题宽度都是 1456px。2560px 时空隙增至 440/520px。较窄屏幕仅有 2px 间距，正文与顶部基线错开。

## 修复范围

- `frontend/src/styles/index.css` 统一 `.page-container`、`.content > .page`、`.cloud-page`、`.monitoring-page`、`.knowledge-page`、`.kc-workspace` 的工作区尺寸。移除管理容器自动居中和固定上限。旧 `.content > *` 的层叠优先级曾使部分页面不受上限影响。
- `frontend/src/styles/tokens.css` 移除旧的 `--content-max:1840px`。沿用 `--content-pad-x`、`--content-pad-y`，桌面 24/20px，900px 以下横向 16px，640px 以下 12px。
- `DefaultLayout.vue` 顶栏沿用同一水平间距，桌面折叠偏好存在 `opspilot.sidebar.collapsed`。浏览器禁用存储时保留内存状态。工作区已有移动端抽屉，线上保留原移动端窄侧栏，未发布工作区其他导航修改。
- `frontend/src/views/knowledge/` 下 `KnowledgeSpaces.vue`、`KnowledgeSpace.vue`、`KnowledgeDocuments.vue`、`KnowledgeTemplates.vue` 使用 `.kc-workspace`，移除各自 1280/1500/1440/1300px 居中上限。`frontend/src/styles/knowledge.css` 分离亮色主题与管理页间距。`KnowledgeDocument.vue` 保留阅读宽度与目录。

## 实测尺寸

各列均为展开 / 折叠，单位为 CSS 像素。有效宽度取 `.kc-header` 的边界框。

| 分辨率 | 原左间距 | 新左右间距 | 原有效宽度 | 新有效宽度 | 新横向溢出 |
|---|---|---|---|---|---|
| 1280×800 | 2 / 2 | 24 / 24 | 1052 / 1212 | 1008 / 1168 | 0 / 0 |
| 1366×768 | 2 / 2 | 24 / 24 | 1138 / 1298 | 1094 / 1254 | 0 / 0 |
| 1440×900 | 2 / 2 | 24 / 24 | 1212 / 1372 | 1168 / 1328 | 0 / 0 |
| 1920×1080 | 120 / 200 | 24 / 24 | 1456 / 1456 | 1648 / 1808 | 0 / 0 |
| 2560×1440 | 440 / 520 | 24 / 24 | 1456 / 1456 | 2288 / 2448 | 0 / 0 |

每档折叠均释放 160px。较窄桌面为对齐顶栏比原来少 44px 正文宽度。1920px 下修复后的页面实际宽 1696/1856px，左右外边距为 0，标题起点为 x=248/88。
