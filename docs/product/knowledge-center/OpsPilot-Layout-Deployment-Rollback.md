# 生产发布与回滚

2026-12-14，生产前端根目录为 `/work/my_cmdb/cloudcmdb/frontend/dist`。已按生产发布授权完成入口切换，未启动隔离环境。未变更后端、数据库、权限或 Nginx 配置。

## 版本和校验

- Git 分支 `feature/knowledge-center-phase1`，HEAD `71ca470c72590e23224b4f0d5f801ff302d2344e`。原有工作区包含未发布变更。本次未新建分支或提交，未更改暂存区。10 个前端源文件的任务差异保留在独立补丁中，另有本次五份文档。
- 发布构建取自 `output/releases/knowledge-center-phase1-20261209/candidate/frontend`，其入口与原生产入口哈希相同。只在这份前端源代码上应用本轮布局变更。工作区与发布基线的 `DefaultLayout.vue` 移动端实现不同，各自保留原逻辑。产物和日志位于 `output/releases/layout-knowledge-20261214/`，包括 `dist/`、`build.log`、`publish.log`。构建与浏览器采集串行使用 `ops-diagnostics/run-guarded.sh`，完整构建使用 `--build`。
- 受主机内存限制，构建期间临时启用了 1536 MiB 交换文件，并通过内核回收 API 与调度器的冷页。已停用并移除该交换文件，未改启动配置。清理后原有交换空间接近满载，可用内存约 792 MiB。后续完整构建需留意资源门槛。API、调度器、Nginx 检查均为 active。
- 备份目录 `/work/my_cmdb/backups/layout-knowledge-20261214` 包含 `src/`、`dist/`、`before.sha256`、`candidate.sha256`、`after.sha256`、`source.patch`、`release.patch`、`git-before.txt`、`git-after.txt`。旧站点 5601 个文件与备份逐一匹配，候选 334 个文件，只有 `index.html` 与旧站点同名且不同内容。发布前通过 Nginx 读取 167 个新增文件并校验 SHA-256，随后在同目录原子替换入口，保留旧资源。发布后共 5768 个文件，候选清单复核通过。
- 原入口 SHA-256 为 `28c6c824f13ba7f3aaa0848a4b03fe970192703ade3282ddcc871b437c7b2556`。新入口为 `92a7659ec966cd4cf69bdf56ba88fce14ad4c983e61c3523c79fbffa0b7950ab`。已检查 `/`、`/login`、`/knowledge/overview` 和 `/api/health/ready`。登录后的验收缺口见[回归报告](OpsPilot-Layout-Regression-Test-Report.md)。

## 生产入口回退

下面的命令仅在需要回退本次版本时执行。入口哈希不同表示版本已变化，停止并重新核对。回退保留两版资源供已打开的页面使用。未实际回退线上版本。

```bash
set -eu
cd /work/my_cmdb/cloudcmdb
bash ../ops-diagnostics/run-guarded.sh bash -eu <<'ROLLBACK'
backup=/work/my_cmdb/backups/layout-knowledge-20261214
cd frontend/dist
old=28c6c824f13ba7f3aaa0848a4b03fe970192703ade3282ddcc871b437c7b2556
current=92a7659ec966cd4cf69bdf56ba88fce14ad4c983e61c3523c79fbffa0b7950ab
printf '%s  %s\n' "$old" "$backup/dist/index.html" | sha256sum -c -
grep -v '  index.html$' "$backup/before.sha256" | sha256sum --quiet -c -
temporary=$(mktemp .rollback.XXXXXXXX)
trap 'rm -f "$temporary"' EXIT
install -m 0644 "$backup/dist/index.html" "$temporary"
printf '%s  index.html\n' "$current" | sha256sum -c -
mv -f "$temporary" index.html
printf '%s  index.html\n' "$old" | sha256sum -c -
ROLLBACK
curl --noproxy '*' --connect-to 129.211.221.190:80:127.0.0.1:80 -fsS http://129.211.221.190/ | sha256sum
curl --noproxy '*' --connect-to 129.211.221.190:80:127.0.0.1:80 -fsS http://129.211.221.190/api/health/ready
```

核对 HTTP 入口哈希为原入口、就绪响应为 healthy，再打开登录页和知识库检查。若资源守护因内存压力延后，待可用内存恢复后执行。

## 工作区源码回退

以下步骤与生产切换独立。`source.patch` 相对任务开始时已有的脏工作区生成，包含未跟踪源码。`release.patch` 仅用于追溯原发布基线。已执行 `git apply --reverse --check`，未实际撤回。若文件之后又被编辑，停止并逐段合并。文档和截图保留作审计记录。

```bash
set -eu
cd /work/my_cmdb/cloudcmdb
backup=/work/my_cmdb/backups/layout-knowledge-20261214
sha256sum --check "$backup/source-changed.sha256"
git apply --reverse --check "$backup/source.patch"
git apply --reverse "$backup/source.patch"
git status --short
```
