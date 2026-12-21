# 资产管理名称更新

2026-12-15，基于 `reader-20261215` 正式前端更新模块名称和相关文案。路由与业务接口不变。完整构建通过，发布前备份 6159 个文件，新增 137 个静态资源，发布后核对 334 个候选文件，正式 API 就绪检查通过。

候选版与正式版均通过 Chromium 检查。正式检查使用 Nginx 返回的静态文件，登录和业务请求使用模拟数据。已核对[登录页](live-login.png)、[菜单与面包屑](live-assets.png)、[旧名称检索](live-search.png)及控制台。未使用真实业务账号。

## 回退

备份目录为 `/work/my_cmdb/backups/cmdb-zh-20261215`，含原工作区文案文件、原正式 `dist` 和各阶段指纹。切回入口时保留所有静态资源。仅在当前入口仍为本次发布版本时，从 `cloudcmdb` 目录运行以下命令。未在生产执行回退。

```bash
bash ../ops-diagnostics/run-guarded.sh bash -euc '
backup=/work/my_cmdb/backups/cmdb-zh-20261215/dist/index.html
old=640f30a84e0f5e0f5a4a58690f74eb47f6e92ff3b0badcb801b4e0dffec93000
new=e32efb439abd27d28925ab8bd45fe99028645a318691a237d95289784c8131df
cd frontend/dist
printf "%s  %s\n" "$old" "$backup" | sha256sum -c -
temp=$(mktemp .asset-rollback.XXXXXX)
install -m 644 "$backup" "$temp"
printf "%s  %s\n" "$new" index.html | sha256sum -c -
mv -T "$temp" index.html
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/ | sha256sum | grep -F "$old"
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/api/health/ready
'
```
