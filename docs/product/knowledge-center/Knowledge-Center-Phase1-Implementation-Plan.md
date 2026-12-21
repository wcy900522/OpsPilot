# Phase 1 实施计划

**最终状态：1A–1F 已完成并正式发布。** 版本 `knowledge-center-phase1-20261209`。最终验收、证据、验证边界及回退见 [验收报告](Knowledge-Center-Phase1-Acceptance-Report.md)。下方未完成项为本轮早期历史记录，不代表当前状态。

1. 1A：代码审计、基线、数据/API/权限/UI设计，授权范围直接实施。
2. 1B：增量迁移 0013，空间/成员/目录/文档/草稿/版本/附件，服务级授权、审计。
3. 1C：菜单路由、首页/空间/列表/阅读/编辑/版本/回收站，真实 API。
4. 1D：正文倒排检索、应用/资源双向关联、模板/标签、收藏/访问/治理。
5. 1E：生命周期、权限/IDOR/XSS/附件/并发测试；隔离PG迁移与性能；浏览器验收及核心回归，失败整改。
6. 1F：真实证据、未完成项、部署和保留数据回滚。

串行执行。用户于 2026-12-09 后续明确授权完成开发后更新线上正式环境；已按新授权完成生产迁移和发布。禁止用未测试项目充当通过。


## 2026-12-09 历史续办状态（已被最终验收结论取代）

第一阶段主体实现已经存在，当前处于 **1E 整改后的复验 / 1F 交付整理**。尚不能标记第一阶段完成；生产迁移与部署未执行。

本次通过新增专项用例复现了四类缺陷，首轮结果为 12 passed / 4 failed：

- 归档空间内的文档从治理列表消失；已改为同时列出有管理权限的活动与归档空间。归档空间内的文档恢复返回明确的 409，页面指引先解除空间归档。归档后再删除的文档也统一恢复成草稿，不自动发布。
- 复制草稿丢失类型，复制文档丢失标签；已按可读草稿或已发布投影复制类型、环境、标签及正文，保留附件重新分配 ID 的逻辑。
- 目录允许第 31 层，移动只检查父链；已限制最多 30 层，移动时检查整棵子树。
- 自定义模板去除了 Markdown 开头缩进与尾部换行；已仅清理元数据空白，保留 Markdown 原文。

第二轮专项为 14 passed / 2 failed；两项剩余失败是归档列表仅选归档空间、恢复错误码仍为 404，均已修正，**修正后尚未运行成功复验**。

前端另增加跨文档过期保存响应隔离、保存中的最新输入继续保存后才允许发布、历史版本响应排序保护，以及归档空间操作提示。新增 `frontend/tests/components/knowledge-document-state.cjs` 验证异步状态场景，尚待执行。

现有完整后端回归证据为 1338 passed / 6 failed / 5 skipped；六项失败涉及资源状态筛选，与知识功能专项分开记录。已撤回本轮对三个无关测试文件的临时样本修改，未通过改变这些测试来宣称整站回归通过。

### 已有证据与边界

| 验证 | 已有结果 | 当前适用范围 |
|---|---|---|
| `output/knowledge-center/backend-integration.log` | 135 passed | 本次修复之前的核心回归；不能代表最新代码 |
| `output/knowledge-center/backend-tests.log` | 14 passed / 2 failed | 第二轮整改；已定位并修正，待重跑 |
| `output/playwright/knowledge-phase1/results.json` | 7 个流程通过，控制台无错误 | 本次修复之前的隔离 PG / 真实 API 浏览器验收 |
| `output/playwright/knowledge-phase1/security-results.json` | 5 个流程通过 | 修复前图片、XSS、并发冲突、离开保护及响应式验证 |
| `output/knowledge-center/migration-check.json` | head 0013、15 张表、1 个快照触发器 | 既有隔离 PostgreSQL 迁移证据 |
| `output/knowledge-center/postgres-validation.json` | 快照修改/删除拒绝、过期会话拒绝；1000 篇检索 | 合成数据，p50 32.6 ms / p95 2412.46 ms；不是生产性能达标证明 |
| 最新前端完整构建 | 未完成 | 没有本轮可发布的构建产物 |

### 继续验证

仓库 `AGENTS.md` 要求测试、构建和浏览器通过 `/work/my_cmdb/ops-diagnostics/run-guarded.sh` 串行运行。续办期间保护器连续退出 75；采样可用内存约 940 MiB，低于测试门槛 1024 MiB，构建门槛为 1792 MiB。只读核对的主要 Python 进程属于正式 API 和调度器，未停止这些服务，也未降低资源门槛。

已将本轮复验入口保存到仓库，资源达到门槛后在仓库根目录依次执行：

```bash
bash /work/my_cmdb/ops-diagnostics/run-guarded.sh bash backend/scripts/knowledge_verify.sh backend
bash /work/my_cmdb/ops-diagnostics/run-guarded.sh bash backend/scripts/knowledge_verify.sh components
bash /work/my_cmdb/ops-diagnostics/run-guarded.sh --build bash backend/scripts/knowledge_verify.sh build
bash /work/my_cmdb/ops-diagnostics/run-guarded.sh bash backend/scripts/knowledge_browser_acceptance.sh
bash /work/my_cmdb/ops-diagnostics/run-guarded.sh env KNOWLEDGE_SUPPLEMENTAL=1 bash backend/scripts/knowledge_browser_acceptance.sh
```

浏览器入口只重建专用的 `127.0.0.1:55439/knowledge_phase1_test` 合成验收库，依赖本机已存在的 `knowledge-phase1-pg` / `knowledge-phase1-redis` 容器及 `/tmp/knowledge-runtime-venv`（可由 `KNOWLEDGE_RUNTIME_PYTHON` 指定兼容环境）。脚本退出会关闭自身前后端与测试容器；补充浏览器验收紧接主流程执行。上述入口已做 shell 语法检查，尚未在本轮完成运行。

剩余交付：最新后端与前端状态回归、完整构建、最新浏览器复验、真实并发与部署代理验证范围说明、最终产物指纹及验收结论。当前不应提交“全部通过”或可部署结论。
