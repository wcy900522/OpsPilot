# InfraControlHub（ICH）Frontend

企业级多云资源管理平台前端，基于 **Vue 3 + Vite + Element Plus + Pinia + ECharts**。
InfraControlHub（ICH）是企业级云与 IT 基础设施统一运营平台，对接现有 FastAPI 接口（统一响应 `{code, message, data}`，JWT Bearer 鉴权）。

产品主域名：`ichctl.com`；英文定位：Unified Cloud & Infrastructure Operations Platform。

## 功能

| 页面 | 路由 | 说明 |
| --- | --- | --- |
| 登录 | `/login` | 用户名密码登录，默认 `admin / Admin@123456` |
| 资源总览 | `/dashboard` | 统计卡片 + 云厂商占比/资源类型/地域/增长趋势 ECharts |
| 资产中心 | `/resources` | 资源搜索、筛选、分页、排序、详情抽屉（含 raw_data） |
| 云账号 | `/accounts` | 新增/编辑/删除、测试连接、立即同步 |
| 同步日志 | `/sync-tasks` | 同步任务记录，按账号筛选、分页 |

## 开发

```bash
npm install
cp .env.example .env        # 默认 VITE_PROXY_TARGET=http://localhost
npm run dev                 # http://localhost:5173  （/api 代理到 80 端口环境）
```

开发时不再直连新的后端端口，`/api` 统一走现有 `http://localhost` 入口，由 80 端口环境转发到后端服务。

## 构建 / 部署

```bash
npm run build               # 产物输出到 dist/
```

生产镜像（多阶段构建 + nginx，静态托管并反向代理 `/api` 到后端 `backend:8000`）：

```bash
docker build -t infracontrolhub-frontend .
docker run -p 80:80 infracontrolhub-frontend
```

> `nginx.conf` 中 `proxy_pass http://backend:8000;` 的 `backend` 为
> docker-compose 中后端服务名，按实际部署调整。

## 目录结构

```
src/
  api/          # 各业务接口模块 + axios 封装（request.js）
  components/   # BaseChart.vue（ECharts 封装）
  constants/    # 与后端枚举对应的标签/颜色映射
  layouts/      # MainLayout.vue（侧边栏 + 顶栏）
  router/       # 路由与登录守卫
  stores/       # Pinia（auth）
  utils/        # 时间/时长格式化
  views/        # 5 个页面
```
