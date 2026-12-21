# InfraControlHub 全站视觉与动效升级

2026-12-15 从 `theme-20261215` 独立构建并更新正式前端。27 个源文件涉及导航、页头、列表、状态反馈、图表、监控指标及七个模块的表单。工作区内额外的趋势采样与路由等改动未合入。保留旧静态资源，新增 146 个资源经 HTTP 校验，候选版本共 334 个文件已校验。

[动效录屏](preview.webm) · [30 组前后对照](compare.html) · [原版](before.json) · [候选](candidate.json) · [正式版](live.json) · [检查脚本](check.cjs)

Chromium 使用示例业务数据和模拟登录。正式版静态资源走本机 Nginx，API 单独检查就绪状态。覆盖登录、导航折叠与搜索、资产、云资源筛选重置、云账号校验、集群与应用长表单、驾驶舱、监控、成本和知识库。桌面基准为 1440×900，附测 390×844、1366×768、1280×800、1920×1080，各分辨率覆盖的页面见截图。默认模式确认入场事件，模拟系统减少动态效果后复查指标动画停用。检查画布像素、表单尺寸、页面宽度、控制台和文字对比度。纯色合成估算对比度忽略渐变和阴影。未逐图人工目检，未执行真实保存或全量权限回归。

## 回退

在 `/work/my_cmdb/cloudcmdb` 运行以下命令可恢复上一版入口。旧资源和备份已保留，回退命令未在正式环境执行。若当前指纹发生变化，应核对后续版本。

```bash
bash ../ops-diagnostics/run-guarded.sh bash -euc '
backup=/work/my_cmdb/backups/refinement-20261215/dist/index.html
old=3c0b5ac270b0852f98febc7f4098752edb04267d39f6c14aa2567a52e92401e9
new=ff7cf0803aa8a32081e452933dd4e4104bf362d43efbb878934041ab3b5343ff
cd frontend/dist
printf "%s  %s\n" "$old" "$backup" | sha256sum -c -
temp=$(mktemp .refinement-rollback.XXXXXX)
install -m 644 "$backup" "$temp"
printf "%s  %s\n" "$new" index.html | sha256sum -c -
mv -T "$temp" index.html
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/ | sha256sum | grep -F "$old"
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/api/health/ready
'
```
