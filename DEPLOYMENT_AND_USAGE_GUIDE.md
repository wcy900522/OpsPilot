# CloudCMDB V3.0 完整部署和使用指南

## 📋 目录
1. [系统要求](#系统要求)
2. [快速开始](#快速开始)
3. [配置说明](#配置说明)
4. [API 文档](#api-文档)
5. [故障排除](#故障排除)
6. [性能优化](#性能优化)

## 系统要求

### 硬件需求
- **CPU**: 2核或以上
- **内存**: 4GB 或以上
- **存储**: 20GB 或以上

### 软件需求
- **操作系统**: Linux (Ubuntu 20.04+) / macOS / Windows (WSL2)
- **Python**: 3.10+
- **Node.js**: 16.0+
- **PostgreSQL**: 13+
- **Redis**: 6.0+ (可选，用于缓存)
- **Docker**: 20.10+ (可选，用于容器部署)

## 快速开始

### 1. 本地开发环境设置

```bash
# 克隆项目
cd /work/my_cmdb/cloudcmdb

# 后端环境配置
cd backend
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 配置数据库
cp .env.example .env
# 编辑 .env 文件，配置数据库连接

# 运行数据库迁移
python -m alembic upgrade head

# 启动后端服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. 前端环境配置

```bash
cd ../frontend
npm install
npm run dev  # 开发模式
# 访问 http://localhost:5173
```

### 3. 使用默认账户登录
- **用户名**: admin
- **密码**: Admin@123456
- **角色**: 超级管理员

## 配置说明

### 后端环境变量 (.env)

```env
# 数据库配置
DATABASE_URL=postgresql://user:password@localhost:5432/cloudcmdb

# Redis 配置（可选）
REDIS_URL=redis://localhost:6379/0

# JWT 配置
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=480

# CORS 配置
CORS_ORIGINS=http://localhost:5173,http://localhost:3000

# 应用配置
APP_NAME=CloudCMDB
APP_ENV=development
API_PREFIX=/api
```

### 前端环境变量 (.env.local)

```env
VITE_API_BASE_URL=http://localhost:8000
VITE_API_PREFIX=/api
VITE_PROXY_TARGET=http://localhost:8000
```

## API 文档

### 核心端点

#### 认证相关
```
POST   /api/auth/login              登录
POST   /api/auth/logout             登出
POST   /api/auth/refresh            刷新令牌
GET    /api/auth/me                 获取当前用户信息
```

#### 应用管理
```
GET    /api/applications/           应用列表
POST   /api/applications/           创建应用
GET    /api/applications/{id}       应用详情
PUT    /api/applications/{id}       更新应用
DELETE /api/applications/{id}       删除应用
GET    /api/applications/{id}/environments  获取应用环境
```

#### CI/CD 平台
```
GET    /api/ci-platforms/           CI平台列表
POST   /api/ci-platforms/           创建CI平台
GET    /api/ci-platforms/{id}       CI平台详情
POST   /api/ci-platforms/{id}/test  测试连接
DELETE /api/ci-platforms/{id}       删除CI平台
```

#### 发布管理
```
GET    /api/releases/               发布列表
POST   /api/releases/               创建发布
GET    /api/releases/{id}           发布详情
POST   /api/releases/{id}/approve   批准发布
POST   /api/releases/{id}/reject    拒绝发布
POST   /api/releases/{id}/execute   执行发布
POST   /api/releases/{id}/rollback  回滚发布
```

#### K8s 集群管理
```
GET    /api/k8s-clusters/           集群列表
POST   /api/k8s-clusters/           创建集群
GET    /api/k8s-clusters/{id}       集群详情
GET    /api/k8s-clusters/{id}/deployments  部署列表
POST   /api/helm-releases/          Helm发布列表
GET    /api/argocd-apps/            ArgoCD应用列表
```

### 完整 API 文档
访问 http://localhost:8000/docs 查看 Swagger UI 文档

## 故障排除

### 常见问题

#### 1. 数据库连接失败
```
错误: psycopg2.OperationalError: could not translate host name "localhost"

解决方案:
- 确保 PostgreSQL 服务正在运行
- 检查 DATABASE_URL 配置是否正确
- 验证数据库用户名和密码
```

#### 2. 后端启动失败
```
错误: ModuleNotFoundError: No module named 'app'

解决方案:
- 确保在后端目录运行: cd cloudcmdb/backend
- 激活虚拟环境: source .venv/bin/activate
- 重新安装依赖: pip install -r requirements.txt
```

#### 3. 前端连接后端失败
```
错误: CORS 错误或连接超时

解决方案:
- 检查后端是否在运行: curl http://localhost:8000/
- 检查 CORS 配置是否包含前端地址
- 检查防火墙设置
```

#### 4. 登录失败
```
错误: Invalid credentials

解决方案:
- 确保使用正确的默认账户 (admin/Admin@123456)
- 检查数据库中用户是否存在
- 运行初始化脚本: python app/database/init_db.py
```

## 性能优化

### 1. 数据库优化

```python
# 添加查询索引
# 已在迁移脚本中自动创建关键字段索引

# 使用连接池
SQLALCHEMY_POOL_SIZE=20
SQLALCHEMY_MAX_OVERFLOW=40
```

### 2. API 缓存

```python
# 使用 Redis 缓存
from functools import lru_cache
from app.core.cache import cached

@cached(ttl=300)
async def get_applications():
    # 缓存5分钟
    pass
```

### 3. 前端性能

```javascript
// 虚拟滚动（大列表）
import { VirtualScroller } from 'element-plus'

// 代码分割
const ApplicationList = () => import('@/views/applications/ApplicationList.vue')

// 预加载关键资源
<link rel="prefetch" href="/api/applications/">
```

### 4. 数据库查询优化

```python
# 使用 SQLAlchemy relationships 预加载
applications = db.query(Application)\
    .options(joinedload(Application.environments))\
    .all()

# 只查询必要的字段
query.with_entities(Application.id, Application.name)
```

## 监控和日志

### 查看日志

```bash
# 后端日志
tail -f /tmp/cloudcmdb_backend.log

# 前端日志
tail -f /tmp/cloudcmdb_frontend.log

# 访问日志
tail -f /var/log/cloudcmdb/access.log
```

### 健康检查

```bash
# 后端健康检查
curl http://localhost:8000/api/health

# 前端状态
curl http://localhost:5173/
```

## 生产部署

### Docker 部署

```bash
# 构建镜像
docker build -t cloudcmdb:v3.0 .

# 运行容器
docker run -d \
  -p 8000:8000 \
  -e DATABASE_URL=postgresql://... \
  --name cloudcmdb \
  cloudcmdb:v3.0
```

### Docker Compose 部署

```bash
# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

## 支持和反馈

- **文档**: http://localhost:8000/docs
- **问题追踪**: GitHub Issues
- **讨论区**: GitHub Discussions

---

**CloudCMDB V3.0** - 企业级多云运维管理平台
**版本**: 3.0.0 | **发布日期**: 2026-06-30
