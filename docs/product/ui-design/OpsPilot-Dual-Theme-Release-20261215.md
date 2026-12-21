# OpsPilot 双主题阶段发布记录

2026-12-15 正式环境已切换至 `dual-theme-20261215`。本次完成主题基础和公共组件阶段，登录后的全站业务验收仍待授权。

同日后续发布已更新正式入口。新指纹、回退步骤和只读角色验收范围见 [viewer-ui-20261215 发布记录](OpsPilot-Viewer-UI-Release-20261215.md)。下文保留本阶段发布时的记录。

## 使用和范围

首次使用默认 Dark Intelligence。登录和改密页可从主题按钮切换，工作台通过用户菜单的“外观与密度”选择 Enterprise Slate、标准或紧凑表格。主题和密度保存在当前浏览器，支持同源标签页同步。两套主题保留深色主导航和终端工作面。停用偏好存储时，仅验证了主题键读写异常的降级。

候选源码位于 `output/releases/dual-theme-20261215/frontend`，相对 `refinement-20261215` 变动 43 个文件。基于原正式前端隔离合并，未带入工作区其他业务更新。未更改接口、数据库、路由、权限、认证流程或生产安全策略。开发工作区已有的窄屏抽屉导航未随本批发布，正式版窄屏仍使用原折叠导航。

| 范围 | 本次变更 |
|---|---|
| 首绘和偏好 | `index.html`、`public/assets/theme-init-v1.js`、`useUiPreferences.ts`、`ThemeControl.vue`、`AppearanceButton.vue` |
| 框架和控件 | `DefaultLayout.vue`、`MenuItemRenderer.vue`、登录和改密视图、主题变量、Element Plus 映射、列表和知识库样式、页头、指标栏、空状态 |
| 可视化 | `chart-policy.ts`、`BaseChart.vue`、地图、关系图、驾驶舱事件和拓扑、云资源概览和拓扑、成本覆盖率、运维统计 |
| 专项 | FinOps 页头、资产管理、应用架构、监控、运维和日志审计、知识编辑器及阅读页。其他页面继承公共主题，未逐页确认业务数据渲染 |

## 验证记录

完整 Vite 构建成功。第一次发布后发现正式站 CSP 阻止内联首绘脚本，已回退，改为同步同源文件，并在预览中加入相同 CSP 复测。第二次发布后，335 个候选文件的 SHA-256 与正式目录一致。Nginx、调度服务和 API 就绪检查正常。临时交换文件已关闭并删除，保留原有 `/swap.img`。

| 范围 | 结果与证据 |
|---|---|
| 正式入口 | [Chromium 记录](../../../output/releases/dual-theme-20261215/evidence/live/checks.json)覆盖 320、390、1024、1280、1366、1440、1920 七档宽度、双主题共 14 张截图。无横向溢出、页面错误或控制台错误。抽测文字最低对比度为深色 6.31∶1、浅色 4.76∶1。刷新、键盘、跨标签页同步、非法偏好和主题键读写失败均通过。五个受保护入口均跳转登录 |
| 组件验证 | [独立组件记录](../../../output/releases/dual-theme-20261215/evidence/components/checks.json)直接挂载布局、表格、图表和编辑器。表格及图表使用实际主题变量测量值。1440px 下折叠让主区由 1216px 增至 1376px，表格行高由 48px 降至约 40px。连续五次切换后图例选择、缩放、单图表实例和草稿保留，无业务请求 |
| 阅读页 | [编译样式测量](../../../output/releases/dual-theme-20261215/evidence/reader.json)共 24 组。四档桌面宽度下主导航到知识栏为 24px，正文宽度 784 至 920px，标题偏移和内容横向溢出均为 0。可用容器宽度不足 1144px 时右栏移到下方。该项仅测结构几何 |

截图包括[正式深色](../../../output/releases/dual-theme-20261215/evidence/live/dark-1440.png)、[正式浅色](../../../output/releases/dual-theme-20261215/evidence/live/light-1440.png)、[组件设置](../../../output/releases/dual-theme-20261215/evidence/components/preferences.png)和[折叠状态](../../../output/releases/dual-theme-20261215/evidence/components/compact.png)。本环境无法人工查看截图，验证依据为浏览器 DOM、计算样式、合成色和画布像素。

缺少授权登录会话。按[路由清单](evidence/routes.csv)仍需用授权角色和真实数据检查业务页面、菜单显隐、复杂浮层、长文滚动、图表及拓扑交互，另需在授权隔离环境验证写操作和远程会话。尚未判定整站 WCAG AA 合规。

## 回滚

当前入口 SHA-256 为 `89cf70e5ee213bad80350a2b94f4a4b1c3f3cb89edde07ca1931b463de89d337`，原入口为 `ff7cf0803aa8a32081e452933dd4e4104bf362d43efbb878934041ab3b5343ff`。备份和三份清单位于 `/work/my_cmdb/backups/dual-theme-20261215/`。需要回退时从 `cloudcmdb` 执行 `python3 output/releases/dual-theme-20261215/rollback.py`。脚本检查当前版本和备份指纹后原子恢复旧入口，保留静态资源。随后复查正式入口、登录、API 就绪和调度服务。无需数据库回退。
