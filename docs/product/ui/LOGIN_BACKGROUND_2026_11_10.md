# 登录页基础设施科技背景

已发布版本：`login-background-20261110`。

原背景只有较淡的光晕，大屏四周空旷。本次增加原生 SVG 基础设施拓扑，包含多云、Kubernetes 集群、服务器阵列和可观测链路，以系统原有深色、青色和绿色组织画面。背景连接线采用缓慢流光，支持系统减少动画设置；装饰层不参与鼠标和辅助技术交互。小屏保持表单优先，小高度窗口可纵向滚动。

修改文件：

- `frontend/src/components/login/LoginBackdrop.vue`：本地 SVG/CSS 背景，无外部图片请求和新增依赖。
- `frontend/src/views/Login.vue`：挂载背景，左侧品牌区增加淡网格，使用 `min-height: 100dvh`。登录、权限和路由逻辑不变。

验证：

- Vite 构建成功；冻结源文件相对上次发布只变化上述两个文件。
- 32 项本地浏览器检查通过：1920×1080、1440×900、1366×768、980×720、820×720、390×844、375×667、844×390；检查横向溢出、按钮交互、背景层叠、空密码校验、键盘聚焦及减少动画设置。
- 正式环境 10 项浏览器检查通过；未出现脚本异常或资源请求失败。检查登录表单和未登录路由守卫，未使用真实账号验证成功登录流程。
- 277 项静态资源哈希、6 项 HTTP 检查通过，API 健康正常。
- 仅发布前端；已备份旧版并保留旧资源，未重启后端或修改数据库。

证据位于 `output/playwright/login-background-20261110/` 与 `output/releases/login-background-20261110/`。前端回退脚本：`output/releases/login-background-20261110/rollback.py`；备份：`/work/my_cmdb/backups/login-background-20261110`。
