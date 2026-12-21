# OpsPilot 主题切换和登录页动画发布记录

2026-12-15 正式前端由 [viewer-ui-20261215](OpsPilot-Viewer-UI-Release-20261215.md) 更新至 `login-flow-20261215`。隔离构建仅改动 `AppearanceButton.vue`、`DefaultLayout.vue`、`Login.vue` 和 `LoginFlow.vue`。原登录逻辑和后端保持不变。

工作台在左侧导航底部保留单个主题图标，折叠和滚动菜单时位置固定。用户菜单已移除外观与密度选项，既有表格密度偏好继续生效。登录页图标位于 RBAC 右侧，窄屏保留整行标签。全屏画布按主题重绘，系统减少动态效果或页面隐藏时暂停。

## 验收

- [候选登录页](../../../output/releases/login-flow-20261215/evidence/candidate/checks.json)和[正式登录页](../../../output/releases/login-flow-20261215/evidence/live/checks.json)各通过 16 组检查。覆盖 320、350、390、812、901、1024、1440、1920 px 两套主题，检查图标对齐与可点击性、全屏范围、动画像素变化、静态降级、键盘操作、跨标签同步和未登录跳转。截图可查看[深色](../../../output/releases/login-flow-20261215/evidence/live/dark-1440.png)、[浅色](../../../output/releases/login-flow-20261215/evidence/live/light-1440.png)和[窄屏](../../../output/releases/login-flow-20261215/evidence/live/light-320.png)。验收依据为自动化测量，未人工审图。
- [工作台模拟数据测试](../../../output/releases/login-flow-20261215/evidence/viewer/checks.json)通过侧栏展开、折叠和一键切换检查，9 页共 126 组。未使用生产账号。工作区登录字段和移动导航组件测试均通过。

## 发布与回退

先备份正式目录并生成文件指纹，再校验 130 个新增文件，原子切换入口。335 个候选文件均匹配，旧资源保留。正式入口 SHA-256 为 `a3500a904f25a2374465450350f7457209e21935a264d5df4dd2ae379df5013c`，上一版为 `58ccf64c69d4efb21aab405c50f539d68dd7c3b12795eeed24d45b84256db702`。API 就绪状态为 `healthy`，Nginx、API 和调度服务均正常运行。临时交换区已停用。

备份和三份清单位于 `/work/my_cmdb/backups/login-flow-20261215/`。如需回退，从 `/work/my_cmdb/cloudcmdb` 运行 `python3 output/releases/login-flow-20261215/rollback.py`。脚本核对当前入口和备份指纹后恢复上一版入口。随后复查正式登录页、静态资源、API 就绪和调度服务。
