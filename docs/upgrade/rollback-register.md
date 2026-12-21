# 回退登记

## 2026-12-01：历史静态产物隔离演练

`cloud-product-catalog-ui-20261119` → `public-access-hardening-20261123` → 恢复前者：两版各 287 个文件（含入口），按各自清单核对 SHA-256；恢复入口后两版共 404 个不同路径的静态资源仍保留。恢复的入口 SHA-256 为 `646bf81f2e0ca4e25e9e71cb928022f4d02e1270ff926ec1bfeb547223b49072`。演练先暂存并验证资源，再用 `os.replace` 切换入口。所有写操作限于临时目录，未调用发布脚本、HTTP 服务或真实业务接口。

从 `/work/my_cmdb` 复跑：

```bash
bash ops-diagnostics/run-guarded.sh python3 -B cloudcmdb/docs/upgrade/tools/rehearse_static.py \
  backups/public-access-hardening-20261123/previous-ui-release.json \
  cloudcmdb/output/releases/latest-ui-release.json \
  backups/public-access-hardening-20261123/frontend-dist-before/index.html \
  cloudcmdb/frontend/dist/index.html cloudcmdb/frontend/dist
bash ops-diagnostics/run-guarded.sh python3 -B cloudcmdb/docs/upgrade/tools/test_rehearse_static.py
```

5 项负例通过：内容损坏、缺失资源、入口依赖不在清单、同 URL 不同内容、版本链错误。本次不证明本轮候选能发布或回退，不覆盖浏览器会话、后端兼容或数据库。须在确定候选提交并生成经验证产物后，对“现行 → 候选 → 现行”重新执行。完整构建本次在编译前退出 75，无新产物。

2026-12-01 第三轮：`k8s-event-evidence-current.patch` 与 `work-motion-current.patch` 在运行源码通过 `git apply -R --check`，未反向写入。前者含前端行为与隔离测试，后者涉及动效和全局样式；均无后端运行时或数据库迁移。回退后分别复验事件作用域和工作模式加载反馈，未演练产物切换。

`9bf1d8d`：`patches/cockpit-drilldowns-current.patch` 已通过 `git apply -R --check`。包含前后端查询条件、页面和定向测试，无数据库迁移。回退时先撤前端使用新参数的入口，再撤后端可选参数。确认恢复原告警、发布、自动化、云操作和账期查询；没有执行实际产物回退。

2026-12-01：`41e6238` delivery-log-current.patch、`ab52c20` audit-evidence-current.patch、`afa1825` desktop-identity-current.patch 为三份独立增量。最新审计及表格补丁已包含先前对应版本，不要叠加。三份已在运行源码反向检查，未反向写入。交付项先回退前端日志入口，再回退后端可选 `build_id`；没有数据库迁移。复验同号不同流水线、无匹配构建、审计角色切换和宽窄表格。没有生成或切换产物，不能视为生产回退演练。

2026-11-30 新增四份源码精确补丁：`68aa152` asset-applications-current.patch、`e2d02b7` mobile-navigation-current.patch、`3ea60c4` trend-buckets-current.patch、`95ca546` pod-diagnosis-current.patch。均在 `cloudcmdb` 对 `docs/upgrade/patches/` 相应文件执行了 `git apply -R --check`，没有反向写入。应用归属功能上线顺序为先后端后前端，回退顺序相反；另外三项均不改 API。回退前再次核对后续变更并分别复验应用范围、八视口导航、趋势图表和 Pod 详情；未验证产物回退。

当前开发工作区为 `cloudcmdb`，原分支与原暂存区不动。`vnext` 仅登记独立版本，不启动服务、不测试。切勿对原脏工作区盲目 revert、reset、checkout 文件或整分支合并。回退前先确认没有新的同文件编辑，备份当前版本，然后检查精确反向补丁；本轮只做只读 `--check`，不表示已做生产演练。

| 版本 | 检查及回退范围 | 回退后复验 |
|---|---|---|
| 98a91c3 | 文档提交反向检查通过；后续台账引用该基线，不单独撤掉依据 | 路由表、30 条映射 |
| 4d011db | `git show 4d011db --format= | git apply -R --check` 已在当前源码通过。确认后仅反转其组件与测试 | 多模块状态、work/demo/reduce |
| 5264c7a | 两版本路由相邻行不同；仅将 CloudResources 的 meta 恢复到原有 hidden:true，不动其角色、守卫与类型路由；分支补丁通过放宽上下文的匹配检查，不作为自动应用依据 | 菜单搜索、直达、各资源类型、无权角色 |
| 51d213e | **不能把分支的旧 Vue 导入恢复到当前文件**：当前文件原来就使用 watch。使用 `git apply -R --check docs/upgrade/patches/alerts-current-view.patch` 已验证。后端仅恢复 list_alerts 的单状态条件。在确认维护窗口中先回退列表前端，再回退后端；精确撤掉对应测试 | Dashboard→告警、单状态过滤、分页、空结果；恢复后组合下钻不再受支持 |
| f67df80 | 在当前源码执行 `git apply -R --check docs/upgrade/patches/login-current-source.patch` 已通过，实际撤销时用同文件 `git apply -R`。仅撤销本轮标签/反馈；不可用旧 HEAD 登录页覆盖现有 MFA | 用户名/密码/OTP、空提交、品牌、自动填充与返回 |

未生成可发布构建、未切换前端产物、无数据库或配置迁移。将来若有部署，产物回退独立于源码回退，优先恢复上个经验证版本并核对告警查询契约。

新增精确补丁均在对应增量完成时执行 `git -C cloudcmdb apply -R --check docs/upgrade/patches/<文件>` 通过。以下是顺序要求，不是在生产执行过回退：

| 版本 | 补丁与依赖 | 回退复验 |
|---|---|---|
| ba9e258 | sync-window-current-source.patch；Dashboard 后续改动先退，前后端须配套，旧客户端可省略参数 | Dashboard→同步任务，直接打开、取消筛选、账号、24h 上下界、分页 |
| 012cf1f | dashboard-partitions-current.patch；先退 d4f0eff 的 Dashboard 改动 | 六分区、自动刷新、趋势切页、离开页面 |
| d4f0eff | dashboard-executions-current.patch；与分区共用 Dashboard；保留后续账单测试依赖的编译辅助函数 | 两个失败入口，云操作/自动化/发布，零与未知 |
| fb39b1b | billing-pagination-current.patch；仅账单读取行为，只移除该版测试 | 账单、对账、分摊、比较、后台任务及错误提示；回退后旧版 1000 条上限恢复 |

维护窗口先用同一精确补丁重新 `--check`，核对无其他新改动后才能在选定候选源码上反向应用。源码检验不替代上一个已验证构建产物的恢复演练。

`d2174ed` 的精确补丁、组件依赖与回退复验见 [列表试点](list-identity-pilot.md)。`cdc30b6` 修改 FinOps 总览，不依赖账单分页；`git -C cloudcmdb apply -R --check docs/upgrade/patches/finops-summary-current.patch` 通过。回退前重新核对同文件后续改动；反向应用后复验失败摘要、真实零、预算与归属，不涉及数据或配置回退。

`002c5e1`：`git -C cloudcmdb apply -R --check docs/upgrade/patches/finops-context-current.patch` 已通过。先恢复前端（包含查询编码、总览、分析和账单），再恢复后端；上线顺序相反。旧版服务器可能忽略币种或仅解释最后一个厂商参数，不可单发新前端。新工具模块只在全部引用已撤销后移除。无数据库迁移；重验单厂商兼容、多厂商 USD 的总数和翻页、导出权限、浏览器返回。依赖 fb39b1b 与 cdc30b6 的运行源码，不要用归档分支直接部署。
### 512cf25 · CMDB 引用

`git -C cloudcmdb apply --reverse --check docs/upgrade/patches/cmdb-reference-current.patch` 已通过，未实际切换产物。该增量依赖 d2174ed 和 002c5e1，维护窗口先撤销后续共用详情的增量，再核对精确补丁并反向应用；确认无引用后撤掉 AssetReference.vue 及专属测试。复验普通资产行详情、告警、账单、库存详情及变更历史；回退不会写入数据。运行源树仍有既有六项暂存删除，未触碰。
