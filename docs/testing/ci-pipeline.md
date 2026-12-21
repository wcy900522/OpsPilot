# CI 执行与发布边界

更新：2026-09-14。配置文件为 [ci.yml](../../.github/workflows/ci.yml)。本轮未访问远端运行记录，因此本地通过不代表 GitHub Actions 已成功执行。

| Job | 当前行为 |
|---|---|
| `lint` | 编译后端并执行 Ruff E9/F63/F7/F82 错误检查 |
| `backend-postgres` | PostgreSQL 16、Redis 7 服务；设置专用测试库 URL 与 Redis DB 15；运行全部 pytest 并上传 `pytest-postgres.xml` |
| `backend-sqlite` | 不设置测试库 URL 的本地夹具路径；运行全部 pytest |
| `frontend` | Node 20、`npm ci`、`npm run build`；上传 `frontend-dist`，保留 7 天 |
| `images` | 后端测试和前端构建完成后构建镜像；`push:false`、`load:false`，只验证镜像构建 |

触发条件：`main`、`audit-fixes`、`release/**` 的 push，pull request，以及手动 workflow dispatch。同一分支的新运行会取消旧运行。

PostgreSQL job 中仍有旧测试自行创建 SQLite，不能用 job 名称代替逐测试的数据源核查。使用共享 fixture 的安全用例已能接入真实 PostgreSQL/Redis；最新本地结果见 [2026-09-14 报告](../security/phase-0/Continuation-2026-09-14.md)。

自动发布与回滚尚未接线。接入前需确定镜像仓库、部署目标和 GitHub Environment 的访问权限；凭据只从受控 secrets 注入。需要可追溯的镜像 SHA、现网 Schema Diff/迁移审核、部署后健康检查及明确的上一版本恢复流程。应用回滚不等于数据库可自动降级。

现有代码已引用 `users.must_change_password`，发布前需核对 `0004` 对应的字段。不得仅因 CI 通过就启动受限生产迁移、清洗 Git 历史或宣告 Phase 0 签署完成。
