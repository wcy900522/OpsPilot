# InfraControlHub 全站深色主题升级

2026-12-15 发布。基线为 `cmdb-zh-20261215`，工作区中已有的导航和动效差异保留。共改动 12 个文件，范围包括全局令牌、组件库样式、知识库浅色兼容、导航、公共标题与指标条、驾驶舱与成本看板。保留路由、接口、权限和数据口径。

[截图对照](compare.html) · [原版测量](before.json) · [候选测量](candidate.json) · [正式版测量](live.json) · [浏览器检查](check.cjs)

Chromium 使用固定示例数据和模拟登录。正式版从本机 Nginx 加载静态资源，实际 API 另做就绪检查。对比度以浏览器计算的文字与逐层合成的纯色背景估算，忽略渐变、图片、阴影和字体抗锯齿。按钮样本在独立测试容器中使用 Element Plus 的类名。已检查驾驶舱趋势图画布像素、页面级滚动宽度、菜单检索、输入焦点、详情抽屉和控制台。未人工目检所有截图，未覆盖全部路由和角色。

1440×900 覆盖登录、资产、抽屉、检索、驾驶舱、监控、成本、阅读。390×844 覆盖资产、驾驶舱、监控、成本和阅读。资产页额外检查导航折叠、1280×800 和 1920×1080。浅色仅检查原有知识库局部样式。

## 回退

备份目录 `/work/my_cmdb/backups/theme-20261215` 保存原工作区文件、本轮差异 `theme.patch`、原版前端 `dist` 和三份文件指纹。正式版保留旧静态资源。需要回退时从 `cloudcmdb` 目录运行以下命令，入口若已改变则中止。未在正式环境执行回退。

```bash
bash ../ops-diagnostics/run-guarded.sh bash -euc '
backup=/work/my_cmdb/backups/theme-20261215/dist/index.html
old=e32efb439abd27d28925ab8bd45fe99028645a318691a237d95289784c8131df
new=3c0b5ac270b0852f98febc7f4098752edb04267d39f6c14aa2567a52e92401e9
cd frontend/dist
printf "%s  %s\n" "$old" "$backup" | sha256sum -c -
temp=$(mktemp .theme-rollback.XXXXXX)
install -m 644 "$backup" "$temp"
printf "%s  %s\n" "$new" index.html | sha256sum -c -
mv -T "$temp" index.html
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/ | sha256sum | grep -F "$old"
curl -fsS -H "Host: 129.211.221.190" http://127.0.0.1/api/health/ready
'
```
