# TASK-02 / TASK-10 列表试点 · PARTIAL

`d2174ed`。路径：云资源列表、`/monitoring/alerts`。运行源码两处接线保存在 `patches/list-pilot-current.patch`；新增 `frontend/src/components/common/RecordIdentifier.vue`、`frontend/tests/components/list-identity.cjs`。资源沿用原详情读取；告警仅投影已返回的 AlertOut 字段，不呈现未筛选的 labels/annotations，不补造应用关系。API、授权、批量操作、数据库均无变更。

在当前 frontend 经原保护脚本执行 `node tests/components/list-identity.cjs` 和 `node tests/components/alert-drilldown.cjs`，2/2 脚本通过。前者编译两列表并以合成同名告警检查稳定身份，再在 Chromium 375px 验证长串、键盘复制、被拒后的选择、44px 按钮及零网络请求。后者验证 URL 三状态及首次分页。不是登录后业务截图，不证明实际表格八视口合格。

只读 `git apply -R --check docs/upgrade/patches/list-pilot-current.patch` 已通过。回退前须再查同文件后续改动，先撤销两列表接线，再移除独立组件和测试（仅在无其他引用时）；不要恢复整个工作树文件。复验告警组合查询、资源详情与批量选择。未做产物切换。
