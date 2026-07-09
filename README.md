# OpsPilot — 企业级多云资源管理平台

> 统一管理阿里云、腾讯云的 ECS / RDS / Redis / 负载均衡 / EIP / OSS / VPC / 安全组 / K8S 等资源，支持自动发现、实时同步、可视化仪表盘。

完整部署指南见：[DEPLOYMENT_FULL_GUIDE.md](DEPLOYMENT_FULL_GUIDE.md)，覆盖 Docker、Kubernetes、Linux Server、Windows Server 部署。

---

## 目录

- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [环境要求](#环境要求)
- [一键部署](#一键部署)
- [手动部署](#手动部署)
- [环境变量说明](#环境变量说明)
- [日常运维](#日常运维)
- [数据备份与恢复](#数据备份与恢复)
- [升级指南](#升级指南)
- [故障排查](#故障排查)

---

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                     宿主机 :80                          │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │          opspilot_frontend (nginx)                   │   │
│  │  Vue3 SPA  /          静态文件                   │   │
│  │  API 代理  /api/*  →  opspilot_backend:8000          │   │
│  └──────────────────────────────────────────────────┘   │
│                       │ 内部网络 opspilot_network            │
│  ┌─────────────┐  ┌───────────────┐  ┌──────────────┐   │
│  │opspilot_backend │  │ opspilot_postgres │  │  opspilot_redis  │   │
│  │  FastAPI    │  │  PostgreSQL16 │  │  Redis 7     │   │
│  │  port:8000  │  │  port:5432    │  │  port:6379   │   │
│  └─────────────┘  └───────────────┘  └──────────────┘   │
│       ↕ 外部云 API（阿里云 / 腾讯云）                   │
└─────────────────────────────────────────────────────────┘
```

**数据流：**
1. 用户访问 `http://HOST:80` → nginx 返回 Vue3 SPA
2. 前端调用 `/api/*` → nginx 代理到 FastAPI
3. FastAPI 连接 PostgreSQL（资产数据）和 Redis（缓存/锁）
4. APScheduler 定时调用云厂商 API，同步资源到数据库

---

## 技术栈

| 层       | 技术                                        |
|----------|---------------------------------------------|
| 前端     | Vue 3 + Vite + Element Plus + ECharts       |
| 后端     | FastAPI + SQLAlchemy + Alembic + APScheduler|
| 数据库   | PostgreSQL 16                               |
| 缓存     | Redis 7                                     |
| 容器化   | Docker + Docker Compose                     |
| 反向代理 | nginx 1.27                                  |
| 云 SDK   | 阿里云 SDK（Darabonba + BSS）、腾讯云 SDK   |

---

## 环境要求

| 项目          | 最低要求                          |
|---------------|-----------------------------------|
| 操作系统      | Linux (推荐 Ubuntu 22.04 / CentOS 8+) / macOS |
| CPU           | 2 核                              |
| 内存          | 4 GB                              |
| 磁盘          | 20 GB（镜像 + 数据库数据）        |
| Docker        | 24.0+                             |
| Docker Compose | v2.20+（或 v1.29+）              |
| 网络          | 出口可达阿里云/腾讯云 API         |

**安装 Docker（Ubuntu）：**

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker
```

---

## 一键部署

```bash
# 1. 克隆仓库
git clone <仓库地址> opspilot && cd opspilot

# 2. 执行一键部署（自动生成密钥、构建镜像、启动服务）
bash deploy.sh
```

首次运行约需 **5-10 分钟**（下载基础镜像 + 编译前端 + 安装 Python 依赖）。

完成后访问：**http://服务器IP:80**  
管理员用户名默认为 `admin`，初始密码由 `deploy.sh` 自动生成，并会在部署完成页展示；也可以在 `.env` 的 `ADMIN_PASSWORD` 中查看。

### 常用部署选项

```bash
# 指定端口（非 80 时使用）
bash deploy.sh --port 8080

# 更新部署（重新拉取基础镜像）
bash deploy.sh --pull

# 仅重启（不重新构建）
bash deploy.sh --no-build
```

---

## 手动部署

如需更精细控制，可手动执行各步骤：

### 1. 准备配置

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑配置（必须修改密钥！）
vim .env
```

**至少修改以下项：**

```dotenv
POSTGRES_PASSWORD=<强密码>
JWT_SECRET_KEY=<openssl rand -hex 32 的输出>
AES_SECRET_KEY=<openssl rand -hex 32 的输出>
ADMIN_PASSWORD=<初始管理员密码>
```

### 2. 构建镜像

```bash
docker compose build
```

### 3. 启动服务

```bash
# 前台启动（查看日志）
docker compose up

# 后台启动
docker compose up -d
```

### 4. 验证服务

```bash
# 查看所有容器状态
docker compose ps

# 后端健康检查
curl http://localhost/api/health

# 数据库连接测试
docker exec opspilot_postgres pg_isready -U opspilot
```

---

## 环境变量说明

所有配置通过项目根目录的 `.env` 文件控制：

| 变量名                            | 默认值           | 说明                                    |
|-----------------------------------|------------------|-----------------------------------------|
| `HTTP_PORT`                       | `80`             | 前端对外暴露的 HTTP 端口                |
| `POSTGRES_USER`                   | `opspilot`      | PostgreSQL 用户名                       |
| `POSTGRES_PASSWORD`               | —                | **必须修改**，数据库密码                |
| `POSTGRES_DB`                     | `opspilot`      | 数据库名                                |
| `REDIS_PASSWORD`                  | （空）           | Redis 密码，留空则无认证               |
| `JWT_SECRET_KEY`                  | —                | **必须修改**，JWT 签名密钥             |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `720`            | Token 有效期（分钟，默认 12 小时）     |
| `AES_SECRET_KEY`                  | —                | **必须修改**，云账号 AK/SK 加密密钥    |
| `CREDENTIAL_MASTER_KEY`           | —                | **必须修改**，运维凭据加密主密钥       |
| `ADMIN_USERNAME`                  | `admin`          | 初始管理员用户名（仅首次生效）         |
| `ADMIN_PASSWORD`                  | —                | **必须修改**，初始管理员密码（仅首次生效） |
| `SYNC_INTERVAL_HOURS`             | `6`              | 自动同步间隔（小时）                   |
| `SCHEDULER_ENABLED`               | `true`           | 是否启用定时同步                        |
| `CORS_ORIGINS`                    | —                | 允许的跨域来源，生产环境必须设置实际域名 |

> **安全提示：** 请妥善保管部署脚本生成的管理员密码，并确保 `.env` 文件权限为 `600`：
> ```bash
> chmod 600 .env
> ```

---

## 日常运维

### 服务管理

```bash
# 查看所有容器状态和健康情况
docker compose ps

# 查看实时日志（所有服务）
docker compose logs -f

# 查看指定服务日志
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f postgres

# 重启指定服务
docker compose restart backend

# 停止所有服务（保留数据卷）
docker compose down

# 完全清除（包括数据卷！不可恢复）
docker compose down -v
```

### 进入容器调试

```bash
# 进入后端容器
docker exec -it opspilot_backend bash

# 进入数据库
docker exec -it opspilot_postgres psql -U opspilot -d opspilot

# 进入 Redis
docker exec -it opspilot_redis redis-cli
```

### 查看资源占用

```bash
docker stats opspilot_backend opspilot_postgres opspilot_redis opspilot_frontend
```

---

## 数据备份与恢复

### 备份数据库

```bash
# 方式一：使用 pg_dump（推荐，可读 SQL 格式）
docker exec opspilot_postgres pg_dump -U opspilot opspilot \
    | gzip > "backup_$(date +%Y%m%d_%H%M%S).sql.gz"

# 方式二：备份 Docker 数据卷（二进制，快速）
docker run --rm \
    -v opspilot_postgres_data:/data \
    -v $(pwd)/backup:/backup \
    alpine tar czf /backup/postgres_data_$(date +%Y%m%d).tar.gz -C /data .
```

### 恢复数据库

```bash
# 从 SQL 备份恢复
gunzip -c backup_20240101_120000.sql.gz \
    | docker exec -i opspilot_postgres psql -U opspilot opspilot

# 从数据卷备份恢复（服务需停止）
docker compose down
docker run --rm \
    -v opspilot_postgres_data:/data \
    -v $(pwd)/backup:/backup \
    alpine tar xzf /backup/postgres_data_20240101.tar.gz -C /data
docker compose up -d
```

### 自动备份（crontab）

```bash
# 每天凌晨 2 点备份，保留 7 天
crontab -e
```

添加：
```cron
0 2 * * * cd /path/to/opspilot && docker exec opspilot_postgres pg_dump -U opspilot opspilot | gzip > /backup/cmdb_$(date +\%Y\%m\%d).sql.gz && find /backup -name "cmdb_*.sql.gz" -mtime +7 -delete
```

---

## 升级指南

```bash
# 1. 拉取最新代码
git pull

# 2. 重新构建并重启（下载最新基础镜像）
bash deploy.sh --pull

# 数据库 schema 迁移（如有）由 entrypoint.sh 自动执行
# 如需手动执行 Alembic 迁移：
docker exec opspilot_backend alembic upgrade head
```

> **注意：** 升级前务必先备份数据库。如跨越大版本，请阅读 CHANGELOG。

---

## 故障排查

### 容器启动失败

```bash
# 查看详细错误
docker compose logs backend --tail=50
docker compose logs postgres --tail=30

# 检查端口占用
ss -tlnp | grep :80
ss -tlnp | grep :5432
```

### 后端无法连接数据库

```bash
# 确认 postgres 容器健康
docker inspect opspilot_postgres --format='{{.State.Health.Status}}'

# 手动测试连接
docker exec opspilot_backend python -c "
from app.database.session import engine
with engine.connect() as c:
    print('DB OK:', c.execute(__import__('sqlalchemy').text('SELECT 1')).scalar())
"
```

### 前端 API 请求 502/504

```bash
# 检查 backend 是否健康
curl http://localhost/api/health

# 检查 nginx 日志
docker exec opspilot_frontend cat /var/log/nginx/error.log | tail -20
```

### 云账号同步失败

1. 进入 **云账号管理** 页面，点击「测试连接」确认凭据有效
2. 检查 AK/SK 对应的 RAM 权限（需要 `ReadOnly` 或对应资源的 `Describe` 权限）
3. 查看同步日志：`docker compose logs backend | grep -i "sync\|error"`

### SDK 未安装导致"凭据失效"

```bash
# 进入后端容器检查
docker exec opspilot_backend pip list | grep -i "alibabacloud\|tencentcloud"

# 如缺少，重新构建
docker compose build backend --no-cache
docker compose up -d backend
```

### 重置管理员密码

```bash
docker exec -it opspilot_postgres psql -U opspilot -d opspilot -c "
UPDATE users
SET password_hash = '\$2b\$12\$新的bcrypt哈希'
WHERE username = 'admin';
"
```

或通过后端接口（需要已知旧密码）修改。

### 端口冲突

```bash
# 修改 .env 中的端口
vim .env  # 修改 HTTP_PORT=8080

# 重启前端容器
docker compose up -d --no-deps frontend
```

---

## 目录结构

```
opspilot/
├── docker-compose.yml      # 服务编排
├── .env.example            # 环境变量模板
├── .env                    # 实际配置（勿提交）
├── deploy.sh               # 一键部署脚本
├── README.md               # 本文档
├── backend/
│   ├── Dockerfile
│   ├── entrypoint.sh       # 等待DB、执行迁移、启动
│   ├── requirements.txt
│   ├── alembic/            # 数据库迁移
│   └── app/
│       ├── api/            # FastAPI 路由
│       ├── core/           # 配置、安全、加密
│       ├── models/         # SQLAlchemy 模型
│       ├── services/       # 业务逻辑 + 云 Provider
│       └── tasks/          # APScheduler 定时任务
└── frontend/
    ├── Dockerfile
    ├── nginx.conf          # nginx 反向代理配置
    ├── src/
    │   ├── views/          # 页面组件
    │   ├── components/     # 公共组件
    │   ├── api/            # API 调用封装
    │   └── stores/         # Pinia 状态管理
    └── vite.config.js
```

---

## License

MIT
