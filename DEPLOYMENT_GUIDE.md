# CloudCMDB V3.0 部署指南

## 📋 系统需求

### 必需的系统组件
- **Docker**: 20.10.0+ 
- **Docker Compose**: 2.0.0+
- **操作系统**: Linux / macOS / Windows (需要WSL2)
- **磁盘空间**: 至少 5GB
- **内存**: 至少 4GB（推荐 8GB）

### 网络要求
- 端口 80（HTTP） 或自定义 HTTP_PORT
- 端口 5432（PostgreSQL，仅容器内部）
- 端口 6379（Redis，仅容器内部）
- 需要互联网连接以拉取 Docker 镜像

## 🚀 快速部署

### 方式一：一键部署脚本（推荐）

```bash
# 进入项目目录
cd /work/my_cmdb/cloudcmdb

# 给脚本执行权限
chmod +x deploy_production.sh

# 执行部署
./deploy_production.sh
```

脚本将自动：
1. 检查 Docker 和 Docker Compose
2. 验证项目结构
3. 构建后端和前端镜像
4. 启动所有容器
5. 初始化数据库
6. 验证部署状态

### 方式二：手动部署

```bash
# 1. 进入项目目录
cd /work/my_cmdb/cloudcmdb

# 2. 配置环境变量（如需修改）
# 编辑 .env 文件

# 3. 构建镜像
docker-compose build

# 4. 启动容器
docker-compose up -d

# 5. 检查状态
docker-compose ps
```

## 📖 访问应用

部署完成后，可通过以下方式访问：

### 前端应用
- **URL**: http://localhost:80
- **默认用户**: admin
- **默认密码**: Admin@123456

### API 文档
- **Swagger UI**: http://localhost:80/api/docs
- **ReDoc**: http://localhost:80/api/redoc
- **API 基础 URL**: http://localhost:80/api

## 🔧 常用命令

```bash
# 查看容器状态
docker-compose ps

# 查看后端日志
docker-compose logs -f backend

# 查看前端日志
docker-compose logs -f frontend

# 查看数据库日志
docker-compose logs -f postgres

# 重启服务
docker-compose restart

# 停止服务
docker-compose down

# 完全清理（包括数据）
docker-compose down -v

# 进入后端容器
docker-compose exec backend bash

# 运行数据库迁移
docker-compose exec backend alembic upgrade head
```

## 📋 环境变量配置

编辑 `.env` 文件进行自定义配置：

```env
# 访问端口（默认80，改为8080避免冲突）
HTTP_PORT=8080

# PostgreSQL 数据库配置
POSTGRES_USER=opspilot
POSTGRES_PASSWORD=opspilot_pg_pass
POSTGRES_DB=opspilot

# Redis 配置
REDIS_PASSWORD=

# JWT 认证（生产环境建议修改）
JWT_SECRET_KEY=CHANGE_ME_jwt_key
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=720

# AES 加密密钥（生产环境建议修改）
AES_SECRET_KEY=CHANGE_ME_aes_key

# 默认管理员账户（部署前应修改密码）
ADMIN_USERNAME=admin
ADMIN_PASSWORD=Admin@123456

# 同步任务间隔（小时）
SYNC_INTERVAL_HOURS=6

# 调度器是否启用
SCHEDULER_ENABLED=true

# CORS 跨域配置
CORS_ORIGINS=*
```

## ⚙️ 生产环境建议

### 安全性增强

1. **修改默认密码**
   ```env
   ADMIN_PASSWORD=<strong_password>
   JWT_SECRET_KEY=<random_32_chars>
   AES_SECRET_KEY=<random_32_chars>
   ```

2. **限制 CORS**
   ```env
   CORS_ORIGINS=https://yourdomain.com
   ```

3. **配置 HTTPS**
   - 使用 Nginx 反向代理
   - 配置 SSL/TLS 证书
   - 强制 HTTPS 重定向

4. **数据库备份**
   ```bash
   # 定期备份数据库
   docker-compose exec postgres pg_dump -U opspilot opspilot > backup.sql
   
   # 恢复数据库
   docker-compose exec -T postgres psql -U opspilot opspilot < backup.sql
   ```

### 性能优化

1. **增加 Redis 内存**
   ```yaml
   redis:
     command: redis-server --maxmemory 2gb
   ```

2. **调整 PostgreSQL 配置**
   ```yaml
   postgres:
     environment:
       POSTGRES_INITDB_ARGS: "-c shared_buffers=256MB -c max_connections=200"
   ```

3. **配置日志级别**
   ```env
   LOG_LEVEL=INFO
   ```

### 监控和日志

1. **使用 Docker 日志驱动**
   ```yaml
   services:
     backend:
       logging:
         driver: "json-file"
         options:
           max-size: "10m"
           max-file: "3"
   ```

2. **定期检查容器健康状态**
   ```bash
   watch docker-compose ps
   ```

3. **收集应用日志**
   ```bash
   docker-compose logs --tail 100 backend > app.log
   ```

## 🐛 常见问题排查

### 问题1：端口已被占用
```bash
# 检查哪个进程占用了端口
lsof -i :8080

# 修改 .env 中的 HTTP_PORT 为其他端口
HTTP_PORT=8888
```

### 问题2：容器无法启动
```bash
# 查看容器日志
docker-compose logs backend

# 检查磁盘空间
df -h

# 检查 Docker 信息
docker info
```

### 问题3：数据库连接失败
```bash
# 检查 PostgreSQL 容器状态
docker-compose logs postgres

# 重启数据库
docker-compose restart postgres

# 等待数据库启动完成
docker-compose ps postgres
```

### 问题4：API 返回 502 Bad Gateway
```bash
# 检查后端服务是否运行
docker-compose ps backend

# 查看后端日志
docker-compose logs -f backend

# 重启后端
docker-compose restart backend
```

### 问题5：前端无法加载
```bash
# 检查前端容器日志
docker-compose logs frontend

# 清理浏览器缓存
# 或使用无痕窗口

# 检查网络连接
curl http://localhost:80
```

## 🔐 安全加固检查清单

- [ ] 已修改默认管理员密码
- [ ] 已修改 JWT_SECRET_KEY
- [ ] 已修改 AES_SECRET_KEY
- [ ] 已配置 CORS_ORIGINS 为具体域名
- [ ] 已启用 HTTPS/TLS
- [ ] 已配置数据库备份策略
- [ ] 已启用审计日志
- [ ] 已配置定期安全更新
- [ ] 已配置防火墙规则
- [ ] 已配置容器资源限制

## 📈 扩展和升级

### 向外扩展（水平扩展）

1. **负载均衡器**
   ```yaml
   nginx:
     image: nginx:alpine
     ports:
       - "80:80"
     depends_on:
       - frontend
       - backend
   ```

2. **多副本后端**
   ```bash
   docker-compose up -d --scale backend=3
   ```

### 升级镜像

```bash
# 更新镜像
docker-compose pull

# 重启服务
docker-compose up -d
```

## 📞 技术支持

- 查看项目 README: `/work/my_cmdb/cloudcmdb/README.md`
- 查看 API 文档: http://localhost:80/api/docs
- 检查服务器日志: `docker-compose logs`

## 📝 部署检查清单

部署完成后，请按照以下清单验证：

- [ ] 前端应用可访问 (http://localhost:80)
- [ ] 能够使用默认账户登录
- [ ] API 端点可以访问 (/api/users, /api/resources 等)
- [ ] 数据库已初始化
- [ ] Redis 缓存正常工作
- [ ] 容器日志无错误信息
- [ ] 数据库备份已配置
- [ ] 监控告警已配置
- [ ] SSL/TLS 已配置（生产环境）

---

**部署完成！CloudCMDB V3.0 现已上线。** 🎉
