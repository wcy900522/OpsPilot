# 文档阅读页验收与回滚

2026-12-15，正式前端已更新。业务源码仅修改 [KnowledgeDocument.vue](../../../frontend/src/views/knowledge/KnowledgeDocument.vue)。工作区有未发布的复核、附件与移动导航改动，正式候选以 `site-viewer-data-20261214` 为基线，仅合入阅读页变更。没有更新全局布局、路由定义、API、数据库或权限策略。

## 空白来源

Chromium 中 `.sidebar` 宽 224px，折叠后 64px。`.main-container` 与 `.content` 均从导航右边界起排，`.topbar` 的内边距仅影响顶栏。`.content` 直接包含 `.kc-page`，没有空列节点。1920px 下 `.kc-page` 被 `max-width:1600px;margin:auto` 限制，单侧分别空出 48px 和 128px。`.kc-reading-layout` 的旧轨道与间隔共 1271px，`justify-content:center` 继续在左侧留下 164.5px。两项合计 212.5px 和 292.5px。

阅读模式改用全宽容器和自适应网格。桌面面包屑与知识栏同起点，文档标题与正文对齐。1920px 展开导航时三栏为 272 / 1024 / 296px，正文文本限制在 920px。侧栏吸顶，长列表独立滚动。可用宽度不超过 959px 时右栏下移，不超过 719px 时改成单列。阅读模式跳转锚点时保留当前文档。编辑、复核和历史模式沿用原来的宽度约束。

## 截图与测量

宽度单位为 CSS 像素，正文数据按修改前、修改后排列。所有桌面样本的知识栏距导航 24px，标题与正文左边界偏差 0px，未发现页面水平溢出。

| 分辨率 | 展开正文 | 折叠正文 | 展开截图 | 折叠截图 |
|---|---:|---:|---|---|
| 1280 × 800 | 585 → 624 | 745 → 784 | [前](before-1280-open.png) / [后](live-1280-open.png) | [前](before-1280-closed.png) / [后](live-1280-closed.png) |
| 1366 × 768 | 671 → 710 | 800 → 847 | [前](before-1366-open.png) / [后](live-1366-open.png) | [前](before-1366-closed.png) / [后](live-1366-closed.png) |
| 1440 × 900 | 745 → 784 | 800 → 868 | [前](before-1440-open.png) / [后](live-1440-open.png) | [前](before-1440-closed.png) / [后](live-1440-closed.png) |
| 1920 × 1080 | 800 → 920 | 800 → 920 | [前](before-1920-open.png) / [后](live-1920-open.png) | [前](before-1920-closed.png) / [后](live-1920-closed.png) |
| 2560 × 1200 | 800 → 920 | 800 → 920 | [前](before-2560-open.png) / [后](live-2560-open.png) | [前](before-2560-closed.png) / [后](live-2560-closed.png) |

[1024 双栏](live-1024-narrow.png) · [390 单列](live-390-mobile.png) · [长文](live-1280-long.png) · [锚点跳转](live-anchor.png) · [只读与空目录](live-1366-empty.png) · [登录保护](live-guard.png)

[采集脚本](check.cjs) · [旧版测量](before.json) · [工作区测量](dev.json) · [构建产物测量](after.json) · [发布后测量](live.json) · [构建日志](../../releases/reader-20261215/build.log)

Playwright 使用 Chromium 和同一组示例数据。发布后从本机 Nginx 的正式虚拟主机读取入口和静态资源，核对登录跳转、收藏与取消、导出 Markdown、版本历史与返回、文档切换、治理弹窗、只读操作可见性、长代码与列表滚动。点击目录后内容区滚动 913px。构建产物与正式站点测量结果一致，控制台和页面错误均为空。工作区 14 个组件编译和文档状态测试通过。截图已采集，验收依据为 DOM、计算样式和交互断言，未逐图人工审阅。登录及业务接口采用模拟响应，未使用真实用户登录，未验证真实写入或服务端权限。

## 发布和回退

构建转换 2691 个模块。备份校验 6030 个文件，经 HTTP 校验新增的 129 个资源后原子切换入口，发布后核对 334 个候选文件。API 就绪检查正常。为满足主机内存门槛，临时启用 1536 MiB 交换文件并通过内核回收冷页，结束后已停用并删除。API、调度器及 Nginx 均在运行。

备份位于 `/work/my_cmdb/backups/reader-20261215/`。如需回退本次发布，从 `cloudcmdb` 目录执行下列命令，保留两版静态资源。保护脚本会检查主机可用内存。入口指纹变化时命令会中止，以免覆盖后续版本。回退命令未在生产执行。

```bash
bash ../ops-diagnostics/run-guarded.sh bash -euc '
backup=/work/my_cmdb/backups/reader-20261215
old=b11c1e0a26274239e62c2cd20b2c9349ebf7ed4e884a57bcd9e01ae5eb15c282
new=640f30a84e0f5e0f5a4a58690f74eb47f6e92ff3b0badcb801b4e0dffec93000
cd frontend/dist
printf "%s  %s\n" "$old" "$backup/dist/index.html" "$new" index.html | sha256sum -c -
temp=$(mktemp .reader-rollback.XXXXXX)
install -m 644 "$backup/dist/index.html" "$temp"
printf "%s  %s\n" "$new" index.html | sha256sum -c -
mv -T "$temp" index.html
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/ | sha256sum | grep -F "$old"
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/api/health/ready
'
```

源码回退独立于线上入口。工作区文件原本未跟踪，先确认当前源码 SHA-256 仍为 `be4e13443bfa20aac6064f3a2717ed5d1f2a3480135b5981b2f518a93d344d68`，再用备份目录下的 `KnowledgeDocument.vue` 恢复同名文件。若有后续变更，请先合并差异。
