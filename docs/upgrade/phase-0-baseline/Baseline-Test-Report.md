# 基线测试

| 检查 | 结果 |
|---|---|
| Git、11 份原始审计与 5 份项目技能 | 已定位；不读取 .env、登录 token 或云凭据 |
| 构建 | `bash ops-diagnostics/run-guarded.sh --build npm run build -- --logLevel warn` 退出 75；保护脚本未放行，非编译错误。本轮不降低内存/IO 门槛 |
| 现有入口 | `curl http://127.0.0.1/login` 返回 nginx 403；受保护脚本托管的单个 Chromium 会话仅放行该 GET，HTTP 403，input 数 0。未启动新服务或切换 Host |
| 浏览器边界 | 当前未获可访问的应用入口及只读业务会话；A–F、8 视口、弹层、首次可读耗时均未验收。旧报告中的 163 个匿名地址与截图仅供历史参考 |
| 工程脚本 | frontend/package.json 只有 dev/build/preview/test:e2e，无 lint/typecheck/unit。默认 E2E 指向本机 80，不能在共享服务直接运行整套写入测试 |
| 生产保护 | 不操作现有监听服务，不运行数据库初始化、同步、集群操作、流水线、审批，不重写 dist。未推送及部署 |
