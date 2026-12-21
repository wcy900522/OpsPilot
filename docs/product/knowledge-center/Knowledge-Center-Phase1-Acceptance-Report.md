# OpsPilot 知识中心第一阶段验收与正式发布

**状态：已完成开发、候选验收与正式发布。** 用户于 2026-12-09 明确授权“全部开发完成后更新线上正式环境”，本轮生产迁移和发布以此为依据。此前记录中的未授权和资源阻塞状态为历史状态。

- 版本：`knowledge-center-phase1-20261209`；正式发布时间：**2026-12-09 06:44:08 EST**（用户时区 America/New_York）。
- 正式入口：`http://129.211.221.190/knowledge/overview`，沿用现有登录。
- 数据库：`0012_shared_ssh_credentials` → `0013_knowledge_center_phase1`，新增 15 张知识表及快照触发器。
- 前端入口 SHA-256：`28c6c824f13ba7f3aaa0848a4b03fe970192703ade3282ddcc871b437c7b2556`；334 个静态文件经正式 nginx HTTP 逐个核对。
- API 与调度器均运行在隔离的冻结发布目录，正式静态目录仍为 `frontend/dist`。

## 功能与整改

已交付知识空间、成员角色、目录、文档草稿与 Markdown/可视化编辑、自动保存、发布与不可变版本、差异和版本恢复、私有附件、标签模板、中文/技术词检索、收藏最近访问、治理复核、归档回收站、应用/CMDB 关联与双向入口。

本次补齐：归档空间内容的管理与恢复；复制草稿及发布内容的类型/环境/标签；目录 30 层限制及子树移动校验；模板原文缩进；跨文档过期保存响应隔离；发布等待最新内容落盘；历史版本响应顺序；Vditor 同源图标脚本与正式 CSP 兼容；账号切换后的菜单展开保护；应用旧 `application` 权限与 `app:*` 接口的精确兼容。应用阅读权限不会因此获得创建/删除权限。

发布前端以最近已发布 `resource-status-visible-20261208` 源码归档为底本，叠加知识中心与必要集成、菜单修复。没有把工作区其他页面重设计一起发布。后端采用通过全量回归的当前依赖组合；旧发布清单中的个别历史文件不能与后续依赖单独混用。

## 验证证据

| 验证 | 结果 | 证据 |
|---|---|---|
| 工作区核心后端回归 | 141 passed（后续完整套件覆盖最终 RBAC 修复） | `output/knowledge-center/backend-integration.log` |
| 最终候选全部后端测试 | **1349 passed / 5 skipped / 0 failed** | `output/releases/knowledge-center-phase1-20261209/candidate/output/knowledge-center/full-backend-regression.log` |
| Vue 组件及异步状态 | 14 个组件编译；过期响应、排队保存、最新输入及版本排序通过 | 候选 `output/knowledge-center/vue-components.log`、`frontend-state.log` |
| 完整前端构建 | 通过，256 个 JS/CSS 文件串行压缩 | `output/knowledge-center/frontend-build.log` |
| 压缩产物主浏览器流程 | **7/7**，真实隔离 PG/FastAPI、与生产同等 CSP，控制台无错误 | 候选 `output/playwright/knowledge-phase1/results.json` |
| 补充浏览器流程 | **5/5**，图片/表格/任务列表/代码往返、XSS、冲突、离开保护、浅色与移动端 | 候选 `output/playwright/knowledge-phase1/security-results.json` |
| PostgreSQL 并发 | 两连接同时保存及同时发布均一成功一冲突；快照 UPDATE/DELETE 拒绝 | 候选 `output/knowledge-center/postgres-validation.json` |
| 备份恢复与迁移 | 正式库备份恢复至隔离库成功；139 张原有业务表计数保持一致；15 张新表列匹配模型 | `output/knowledge-center/backup-rehearsal.json` |
| 正式站点真实登录 | **5/5**，只读角色页面、4 模板、空空间、移动端、写入 403、注销后 401 | `output/releases/knowledge-center-phase1-20261209/live-browser.json` |
| 正式入口/资产/健康 | 334 文件指纹一致；知识入口匿名 401；API 和调度器 active | `output/releases/knowledge-center-phase1-20261209/release.json` |
| 跨域与匿名写入 | 非允许源 OPTIONS 400、无令牌写入 401 | 正式 nginx/API 上线后探测，已记入 release.json |

此前全量回归的六项资源测试使用未提供运行状态的合成样本，与已经上线的“未上报状态不可见”规则冲突。修正这些样本为显式 `Running`，保留资源可见性专项对空/Unreported 排除的断言；没有改变线上资源筛选规则。此前“14 passed / 2 failed”、候选依赖导入错误、848 MiB Node 堆失败及 CSP/菜单异常均已定位并复验，不能作为最终结果引用。

测试、浏览器及构建均串行通过仓库资源保护器。队列空闲后短暂停止调度器进行测试，完整构建窗口停止 API 和调度器，并在每次结束时自动恢复。最终 Node 堆设为 1000 MiB，仍在原有 1280 MiB 构建服务上限内，没有降低主机资源门槛。

## 数据、依赖和运行方式

生产只加入知识表、权限与四类模板。上线只读复核：知识空间 0、知识文档 0、内置模板 4、知识权限 7；未导入合成验收数据。临时只读用户/角色已删除并撤销会话，计数均为 0。

Pillow 13.0.0 从本轮验收依赖中单独提供，140 个文件按安装 RECORD 摘要核验；没有改写共享生产 venv。systemd 覆盖配置将 API/调度器的工作目录指向：

`/work/my_cmdb/cloudcmdb/output/releases/knowledge-center-phase1-20261209/candidate/backend`

并将 `output/releases/knowledge-center-phase1-20261209/python-deps` 加入 PYTHONPATH。附件实际存放于 `backend/data/knowledge-attachments`，服务账号权限 0700，不经 nginx 静态映射。运行目录中的 `.env` 不进入源码指纹清单和公开资料。

后续代码修改不会自动部署到该冻结目录。后续发布应从正式 `latest-ui-release.json` 核对版本、准备新候选并验证，不在现行冻结目录上直接开发。

## 备份与回退

备份位置：`/work/my_cmdb/backups/knowledge-center-phase1-20261209`。`database/pre-knowledge.dump` 已恢复演练，`database/release-before.dump` 是切换前再次获取的逻辑备份，权限 0600。保留旧入口与旧静态资源，旧应用运行目录已核验能接受保留后的 schema 0013。

需要应用回退时显式执行：

```bash
python3 /work/my_cmdb/cloudcmdb/output/releases/knowledge-center-phase1-20261209/rollback_release.py
```

该脚本恢复旧 API/调度器运行目录及旧前端入口，**保留 schema 0013、全部知识数据及附件**；禁止 downgrade 或删表。脚本已做语法检查及旧应用 schema guard 验证，本轮未在成功发布后故意执行生产回退。若回退已执行，`rollback-receipt.json` 为最新状态依据，下一次发布需重新核对。

## 验证边界

5 项后端测试按自身环境条件跳过，不计为通过。浏览器为 Chromium 桌面与 390px 移动视口，不代表所有浏览器。生产验证使用只读临时角色，完整文档写入生命周期在隔离环境验证。

1000 篇合成语料检索 p50 27.45 ms、p95 2417.64 ms、最大 2577.53 ms，运行时受单核测试与容器 CPU 配额约束；当前没有把它认定为生产延迟 SLO。上线入口沿用原 IP HTTP 和现有 CSP，本任务未扩展到域名/TLS 改造。
