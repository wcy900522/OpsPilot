# InfraControlHub（ICH）完整部署文档

本文档用于将 InfraControlHub 部署到 Docker、Kubernetes、Linux Server、Windows Server 环境，并完成启动、验证和基本使用。产品主域名为 `ichctl.com`。

适用项目结构：

```text
cloudcmdb/
├── backend/                # FastAPI 后端
├── frontend/               # Vue3 前端，构建后由 nginx 托管
├── docker-compose.yml      # Docker Compose 部署编排
├── .env.example            # 环境变量模板
└── deploy.sh               # Docker 一键部署脚本
```

## 1. 系统组件

| 组件 | 说明 | 默认端口 |
|---|---|---:|
| Frontend nginx | Vue3 静态页面 + `/api` 反向代理 | 80 |
| Backend FastAPI | API、WebSocket、调度任务、运维中心 | 8000 |
| PostgreSQL | 主数据库 | 5432 |
| Redis | 缓存/预留队列组件 | 6379 |

默认访问路径：

```text
http://服务器IP/
```

健康检查：

```text
http://服务器IP/api/health
```

## 2. 部署前准备

### 2.1 推荐资源

小规模测试：

| 资源 | 建议 |
|---|---:|
| CPU | 2 核 |
| 内存 | 4 GB |
| 磁盘 | 40 GB |

生产建议，1 万资源以内：

| 资源 | 建议 |
|---|---:|
| CPU | 4-8 核 |
| 内存 | 8-16 GB |
| 磁盘 | 100 GB+ SSD |
| PostgreSQL | 建议独立磁盘或独立数据库实例 |

### 2.2 必须准备的密钥

生产环境不能使用模板里的 `CHANGEME` 或默认管理员密码。

Linux/macOS 生成命令：

```bash
openssl rand -hex 32
```

Windows PowerShell 生成命令：

```powershell
[System.BitConverter]::ToString((1..32 | ForEach-Object { Get-Random -Maximum 256 })).Replace("-", "").ToLower()
```

必须设置：

| 变量 | 用途 |
|---|---|
| `POSTGRES_PASSWORD` | PostgreSQL 密码 |
| `JWT_SECRET_KEY` | 登录 Token 签名密钥 |
| `AES_SECRET_KEY` | 云账号 AK/SK 加密密钥 |
| `CREDENTIAL_MASTER_KEY` | SSH、Windows 凭据加密密钥 |
| `ADMIN_PASSWORD` | 初始管理员密码 |
| `CORS_ORIGINS` | 允许访问的前端域名 |

## 3. Docker 环境部署

这是推荐部署方式，适合测试、单机生产、演示环境。

### 3.1 安装依赖

Ubuntu / Debian：

```bash
sudo apt update
sudo apt install -y ca-certificates curl git openssl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
docker compose version
```

CentOS / Rocky / AlmaLinux：

```bash
sudo yum install -y yum-utils git openssl
curl -fsSL https://get.docker.com | sudo sh
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
newgrp docker
docker compose version
```

### 3.2 获取代码

```bash
git clone <你的仓库地址> cloudcmdb
cd cloudcmdb
```

### 3.3 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`：

```bash
vim .env
```

生产示例：

```env
HTTP_PORT=80

POSTGRES_USER=opspilot
POSTGRES_PASSWORD=替换为强密码
POSTGRES_DB=opspilot

REDIS_PASSWORD=替换为强密码或内网留空

JWT_SECRET_KEY=替换为 openssl rand -hex 32
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=720

AES_SECRET_KEY=替换为 openssl rand -hex 32
CREDENTIAL_MASTER_KEY=替换为 openssl rand -hex 32

ADMIN_USERNAME=admin
ADMIN_PASSWORD=替换为强密码

SYNC_INTERVAL_HOURS=6
SCHEDULER_ENABLED=true
FINOPS_SCHEDULER_ACTOR_ID=123
# 运维 SFTP 上传/下载单次最大字节数；按 API worker 可用内存保守设置。
SFTP_MAX_TRANSFER_BYTES=104857600
OPERATION_AUDIT_ENABLED=true

API_DOCS_ENABLED=false
CORS_ORIGINS=http://你的服务器IP,https://你的域名
```

检查是否还有占位符：

```bash
grep -n "CHANGEME\|CHANGE_ME" .env
```

如果有输出，继续修改。

### 3.4 启动服务

```bash
docker compose build
docker compose up -d
```

查看状态：

```bash
docker compose ps
```

执行数据库迁移：

```bash
docker compose exec backend alembic upgrade head
```

检查数据库就绪状态：

```bash
curl http://127.0.0.1/api/health/ready
```

期望返回：

```json
{"code":0,"message":"ok","data":{"status":"healthy"}}
```

### 3.5 一键脚本部署

项目提供 `deploy.sh`，但生产前仍建议人工检查 `.env`。

```bash
bash deploy.sh --port 80
```

部署后建议执行：

```bash
docker compose exec backend alembic upgrade head
docker compose ps
```

### 3.6 Docker 常用命令

查看日志：

```bash
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f postgres
```

重启：

```bash
docker compose restart
```

停止：

```bash
docker compose down
```

停止并删除数据卷，慎用：

```bash
docker compose down -v
```

备份数据库：

```bash
mkdir -p backups
docker exec opspilot_postgres pg_dump -U opspilot -d opspilot -Fc > backups/opspilot_$(date +%F_%H%M%S).dump
```

恢复数据库：

```bash
cat backups/opspilot_xxx.dump | docker exec -i opspilot_postgres pg_restore -U opspilot -d opspilot --clean --if-exists
```

## 4. Kubernetes 环境部署

适合生产集群部署。以下示例使用同一 namespace 内的 PostgreSQL、Redis、Backend、Frontend。生产环境也可以把 PostgreSQL 替换为云 RDS。

### 4.1 前置条件

需要：

```bash
kubectl version --client
docker version
```

需要可用的镜像仓库，例如：

```text
registry.example.com/opspilot/backend:1.0.0
registry.example.com/opspilot/frontend:1.0.0
```

### 4.2 构建并推送镜像

```bash
cd cloudcmdb

docker build -t registry.example.com/opspilot/backend:1.0.0 ./backend
docker build -t registry.example.com/opspilot/frontend:1.0.0 ./frontend

docker push registry.example.com/opspilot/backend:1.0.0
docker push registry.example.com/opspilot/frontend:1.0.0
```

### 4.3 创建 namespace

```bash
kubectl create namespace opspilot
```

### 4.4 创建 Secret

替换以下变量值后执行：

```bash
kubectl -n opspilot create secret generic opspilot-secret \
  --from-literal=POSTGRES_PASSWORD='替换为强密码' \
  --from-literal=REDIS_PASSWORD='替换为Redis密码或留空' \
  --from-literal=JWT_SECRET_KEY='替换为随机密钥' \
  --from-literal=AES_SECRET_KEY='替换为随机密钥' \
  --from-literal=CREDENTIAL_MASTER_KEY='替换为随机密钥' \
  --from-literal=ADMIN_PASSWORD='替换为管理员强密码'
```

### 4.5 创建 ConfigMap

```bash
cat > k8s-config.yaml <<'EOF'
apiVersion: v1
kind: ConfigMap
metadata:
  name: opspilot-config
  namespace: opspilot
data:
  POSTGRES_HOST: postgres
  POSTGRES_PORT: "5432"
  POSTGRES_USER: opspilot
  POSTGRES_DB: opspilot
  REDIS_HOST: redis
  REDIS_PORT: "6379"
  ADMIN_USERNAME: admin
  JWT_ACCESS_TOKEN_EXPIRE_MINUTES: "720"
  SYNC_INTERVAL_HOURS: "6"
  SCHEDULER_ENABLED: "true"
  OPERATION_AUDIT_ENABLED: "true"
  API_DOCS_ENABLED: "false"
  CORS_ORIGINS: "https://cmdb.example.com"
EOF

kubectl apply -f k8s-config.yaml
```

### 4.6 部署 PostgreSQL 和 Redis

```bash
cat > k8s-data.yaml <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: postgres-data
  namespace: opspilot
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 50Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: postgres
  namespace: opspilot
spec:
  replicas: 1
  selector:
    matchLabels:
      app: postgres
  template:
    metadata:
      labels:
        app: postgres
    spec:
      containers:
        - name: postgres
          image: postgres:16-alpine
          ports:
            - containerPort: 5432
          env:
            - name: POSTGRES_USER
              valueFrom:
                configMapKeyRef:
                  name: opspilot-config
                  key: POSTGRES_USER
            - name: POSTGRES_DB
              valueFrom:
                configMapKeyRef:
                  name: opspilot-config
                  key: POSTGRES_DB
            - name: POSTGRES_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: opspilot-secret
                  key: POSTGRES_PASSWORD
          volumeMounts:
            - name: data
              mountPath: /var/lib/postgresql/data
          readinessProbe:
            exec:
              command: ["pg_isready", "-U", "opspilot", "-d", "opspilot"]
            initialDelaySeconds: 10
            periodSeconds: 10
      volumes:
        - name: data
          persistentVolumeClaim:
            claimName: postgres-data
---
apiVersion: v1
kind: Service
metadata:
  name: postgres
  namespace: opspilot
spec:
  selector:
    app: postgres
  ports:
    - port: 5432
      targetPort: 5432
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: opspilot
spec:
  replicas: 1
  selector:
    matchLabels:
      app: redis
  template:
    metadata:
      labels:
        app: redis
    spec:
      containers:
        - name: redis
          image: redis:7-alpine
          ports:
            - containerPort: 6379
          command: ["sh", "-c"]
          args:
            - |
              if [ -n "$REDIS_PASSWORD" ]; then
                redis-server --appendonly yes --requirepass "$REDIS_PASSWORD"
              else
                redis-server --appendonly yes
              fi
          env:
            - name: REDIS_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: opspilot-secret
                  key: REDIS_PASSWORD
                  optional: true
---
apiVersion: v1
kind: Service
metadata:
  name: redis
  namespace: opspilot
spec:
  selector:
    app: redis
  ports:
    - port: 6379
      targetPort: 6379
EOF

kubectl apply -f k8s-data.yaml
```

### 4.7 部署 Backend 和 Frontend

把镜像地址替换为自己的仓库地址：

```bash
cat > k8s-app.yaml <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: backend
  namespace: opspilot
spec:
  # 当前自动同步调度器运行在后端进程内。
  # 未拆独立 worker 前建议保持 1 副本，避免多副本重复自动同步。
  replicas: 1
  selector:
    matchLabels:
      app: backend
  template:
    metadata:
      labels:
        app: backend
    spec:
      containers:
        - name: backend
          image: registry.example.com/opspilot/backend:1.0.0
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 8000
          envFrom:
            - configMapRef:
                name: opspilot-config
            - secretRef:
                name: opspilot-secret
          readinessProbe:
            httpGet:
              path: /api/health/ready
              port: 8000
            initialDelaySeconds: 20
            periodSeconds: 10
          livenessProbe:
            httpGet:
              path: /api/health/live
              port: 8000
            initialDelaySeconds: 60
            periodSeconds: 30
          resources:
            requests:
              cpu: 250m
              memory: 512Mi
            limits:
              cpu: "2"
              memory: 2Gi
---
apiVersion: v1
kind: Service
metadata:
  name: backend
  namespace: opspilot
spec:
  selector:
    app: backend
  ports:
    - port: 8000
      targetPort: 8000
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: frontend
  namespace: opspilot
spec:
  replicas: 2
  selector:
    matchLabels:
      app: frontend
  template:
    metadata:
      labels:
        app: frontend
    spec:
      containers:
        - name: frontend
          image: registry.example.com/opspilot/frontend:1.0.0
          imagePullPolicy: IfNotPresent
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
            initialDelaySeconds: 10
            periodSeconds: 10
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
---
apiVersion: v1
kind: Service
metadata:
  name: frontend
  namespace: opspilot
spec:
  selector:
    app: frontend
  ports:
    - port: 80
      targetPort: 80
EOF

kubectl apply -f k8s-app.yaml
```

### 4.8 执行数据库迁移

```bash
kubectl -n opspilot rollout status deploy/backend
kubectl -n opspilot exec deploy/backend -- alembic upgrade head
```

如果需要把 Backend 扩到多副本，建议先将 `SCHEDULER_ENABLED=false`，并单独运行一个只负责同步调度的 worker/实例；否则每个 Backend 副本都会启动自己的自动同步调度器。

### 4.9 暴露访问

#### 方式 A：NodePort

```bash
kubectl -n opspilot patch svc frontend -p '{"spec":{"type":"NodePort"}}'
kubectl -n opspilot get svc frontend
```

访问：

```text
http://任意节点IP:NodePort
```

#### 方式 B：Ingress

需要集群已安装 Ingress Controller。

```bash
cat > k8s-ingress.yaml <<'EOF'
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: opspilot
  namespace: opspilot
  annotations:
    nginx.ingress.kubernetes.io/proxy-read-timeout: "3600"
    nginx.ingress.kubernetes.io/proxy-send-timeout: "3600"
    nginx.ingress.kubernetes.io/proxy-body-size: "100m"
spec:
  ingressClassName: nginx
  rules:
    - host: cmdb.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: frontend
                port:
                  number: 80
EOF

kubectl apply -f k8s-ingress.yaml
```

访问：

```text
https://cmdb.example.com
```

### 4.10 K8s 常用运维命令

```bash
kubectl -n opspilot get pods
kubectl -n opspilot logs -f deploy/backend
kubectl -n opspilot logs -f deploy/frontend
kubectl -n opspilot exec deploy/backend -- alembic current
kubectl -n opspilot exec deploy/backend -- alembic upgrade head
```

数据库备份：

```bash
kubectl -n opspilot exec deploy/postgres -- pg_dump -U opspilot -d opspilot -Fc > opspilot.dump
```

## 5. Linux Server 裸机部署

适合不使用 Docker 的服务器。以下以 Ubuntu 22.04 / 24.04 为例。

### 5.1 安装系统依赖

```bash
sudo apt update
sudo apt install -y git curl build-essential openssl nginx redis-server postgresql postgresql-contrib python3.12 python3.12-venv python3-pip
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

检查版本：

```bash
python3.12 --version
node -v
npm -v
psql --version
redis-server --version
nginx -v
```

### 5.2 创建数据库

```bash
sudo systemctl enable --now postgresql
sudo -u postgres psql
```

在 psql 中执行：

```sql
CREATE USER opspilot WITH PASSWORD '替换为强密码';
CREATE DATABASE opspilot OWNER opspilot;
GRANT ALL PRIVILEGES ON DATABASE opspilot TO opspilot;
\q
```

### 5.3 准备项目目录

```bash
sudo mkdir -p /opt/opspilot
sudo chown -R $USER:$USER /opt/opspilot
git clone <你的仓库地址> /opt/opspilot/cloudcmdb
cd /opt/opspilot/cloudcmdb
```

### 5.4 配置后端环境变量

```bash
cp backend/.env.example backend/.env
vim backend/.env
```

Linux 裸机示例：

```env
APP_ENV=production
APP_DEBUG=false
API_DOCS_ENABLED=false

POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=opspilot
POSTGRES_PASSWORD=替换为数据库密码
POSTGRES_DB=opspilot

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_PASSWORD=

JWT_SECRET_KEY=替换为随机密钥
AES_SECRET_KEY=替换为随机密钥
CREDENTIAL_MASTER_KEY=替换为随机密钥

ADMIN_USERNAME=admin
ADMIN_PASSWORD=替换为强密码

SYNC_INTERVAL_HOURS=6
SCHEDULER_ENABLED=true
OPERATION_AUDIT_ENABLED=true
CORS_ORIGINS=http://你的服务器IP,https://你的域名
```

### 5.5 安装后端依赖并迁移数据库

```bash
cd /opt/opspilot/cloudcmdb/backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

alembic upgrade head
python -m app.database.init_db
```

测试后端：

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

另开终端：

```bash
curl http://127.0.0.1:8000/api/health
```

### 5.6 创建 systemd 服务

```bash
sudo tee /etc/systemd/system/opspilot-backend.service >/dev/null <<'EOF'
[Unit]
Description=OpsPilot Backend API
After=network.target postgresql.service redis-server.service

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/opspilot/cloudcmdb/backend
Environment=PATH=/opt/opspilot/cloudcmdb/backend/.venv/bin
ExecStart=/opt/opspilot/cloudcmdb/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo chown -R www-data:www-data /opt/opspilot/cloudcmdb
sudo systemctl daemon-reload
sudo systemctl enable --now opspilot-backend
sudo systemctl status opspilot-backend
```

### 5.7 构建前端

```bash
cd /opt/opspilot/cloudcmdb/frontend
npm install
npm run build
```

部署静态文件：

```bash
sudo mkdir -p /var/www/opspilot
sudo rsync -av --delete dist/ /var/www/opspilot/
sudo chown -R www-data:www-data /var/www/opspilot
```

### 5.8 配置 nginx

```bash
sudo tee /etc/nginx/sites-available/opspilot >/dev/null <<'EOF'
server {
    listen 80;
    server_name _;

    root /var/www/opspilot;
    index index.html;

    client_max_body_size 100m;

    location /assets/ {
        expires 30d;
        add_header Cache-Control "public, immutable";
        try_files $uri =404;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }

    location / {
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-store, no-cache, must-revalidate";
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/opspilot /etc/nginx/sites-enabled/opspilot
sudo nginx -t
sudo systemctl reload nginx
```

访问：

```text
http://服务器IP/
```

### 5.9 Linux 升级流程

```bash
cd /opt/opspilot/cloudcmdb
git pull

cd backend
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
sudo systemctl restart opspilot-backend

cd ../frontend
npm install
npm run build
sudo rsync -av --delete dist/ /var/www/opspilot/
sudo systemctl reload nginx
```

## 6. Windows Server 裸机部署

Windows Server 推荐优先使用 Docker 部署。如果必须裸机部署，可按本节执行。

### 6.1 软件准备

安装：

| 软件 | 建议版本 |
|---|---|
| Python | 3.12 x64 |
| Node.js | 20 LTS |
| PostgreSQL | 16 |
| Redis 兼容服务 | Memurai 或 Redis on Windows 兼容版本 |
| nginx for Windows | 1.27+ |
| Git for Windows | 最新版 |
| NSSM | 用于注册 Windows 服务 |

建议安装路径：

```text
C:\opspilot\cloudcmdb
C:\nginx
C:\nssm
```

### 6.2 获取代码

以管理员 PowerShell 执行：

```powershell
mkdir C:\opspilot
git clone <你的仓库地址> C:\opspilot\cloudcmdb
cd C:\opspilot\cloudcmdb
```

### 6.3 创建 PostgreSQL 数据库

打开 PostgreSQL SQL Shell 或使用 `psql`：

```powershell
psql -U postgres
```

执行：

```sql
CREATE USER opspilot WITH PASSWORD '替换为强密码';
CREATE DATABASE opspilot OWNER opspilot;
GRANT ALL PRIVILEGES ON DATABASE opspilot TO opspilot;
\q
```

### 6.4 配置后端 `.env`

```powershell
Copy-Item backend\.env.example backend\.env
notepad backend\.env
```

Windows 示例：

```env
APP_ENV=production
APP_DEBUG=false
API_DOCS_ENABLED=false

POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=opspilot
POSTGRES_PASSWORD=替换为数据库密码
POSTGRES_DB=opspilot

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_PASSWORD=

JWT_SECRET_KEY=替换为随机密钥
AES_SECRET_KEY=替换为随机密钥
CREDENTIAL_MASTER_KEY=替换为随机密钥

ADMIN_USERNAME=admin
ADMIN_PASSWORD=替换为强密码

SYNC_INTERVAL_HOURS=6
SCHEDULER_ENABLED=true
OPERATION_AUDIT_ENABLED=true
CORS_ORIGINS=http://服务器IP,http://localhost
```

### 6.5 安装后端依赖并初始化

```powershell
cd C:\opspilot\cloudcmdb\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

alembic upgrade head
python -m app.database.init_db
```

测试：

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

另开 PowerShell：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

### 6.6 注册后端为 Windows 服务

下载 NSSM 后，假设路径为 `C:\nssm\nssm.exe`：

```powershell
C:\nssm\nssm.exe install OpsPilotBackend
```

图形界面中填写：

| 项 | 值 |
|---|---|
| Path | `C:\opspilot\cloudcmdb\backend\.venv\Scripts\uvicorn.exe` |
| Startup directory | `C:\opspilot\cloudcmdb\backend` |
| Arguments | `app.main:app --host 127.0.0.1 --port 8000` |

也可以使用命令行完整安装：

```powershell
C:\nssm\nssm.exe install OpsPilotBackend C:\opspilot\cloudcmdb\backend\.venv\Scripts\uvicorn.exe "app.main:app --host 127.0.0.1 --port 8000"
C:\nssm\nssm.exe set OpsPilotBackend AppDirectory C:\opspilot\cloudcmdb\backend
C:\nssm\nssm.exe set OpsPilotBackend Start SERVICE_AUTO_START
C:\nssm\nssm.exe start OpsPilotBackend
```

### 6.7 构建前端

```powershell
cd C:\opspilot\cloudcmdb\frontend
npm install
npm run build
```

复制到 nginx：

```powershell
mkdir C:\nginx\html\opspilot
Remove-Item C:\nginx\html\opspilot\* -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item .\dist\* C:\nginx\html\opspilot\ -Recurse
```

### 6.8 配置 nginx for Windows

编辑 `C:\nginx\conf\nginx.conf`，示例：

```nginx
worker_processes  1;

events {
    worker_connections  1024;
}

http {
    include       mime.types;
    default_type  application/octet-stream;
    sendfile      on;
    keepalive_timeout 65;
    client_max_body_size 100m;

    server {
        listen 80;
        server_name _;

        root C:/nginx/html/opspilot;
        index index.html;

        location /assets/ {
            expires 30d;
            add_header Cache-Control "public, immutable";
            try_files $uri =404;
        }

        location /api/ {
            proxy_pass http://127.0.0.1:8000;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_read_timeout 3600s;
            proxy_send_timeout 3600s;
        }

        location / {
            try_files $uri $uri/ /index.html;
            add_header Cache-Control "no-store, no-cache, must-revalidate";
        }
    }
}
```

启动 nginx：

```powershell
cd C:\nginx
.\nginx.exe -t
.\nginx.exe
```

重新加载：

```powershell
cd C:\nginx
.\nginx.exe -s reload
```

### 6.9 Windows 防火墙

开放 HTTP：

```powershell
New-NetFirewallRule -DisplayName "OpsPilot HTTP" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```

访问：

```text
http://Windows服务器IP/
```

### 6.10 Windows 升级流程

```powershell
cd C:\opspilot\cloudcmdb
git pull

cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
C:\nssm\nssm.exe restart OpsPilotBackend

cd ..\frontend
npm install
npm run build
Remove-Item C:\nginx\html\opspilot\* -Recurse -Force
Copy-Item .\dist\* C:\nginx\html\opspilot\ -Recurse
cd C:\nginx
.\nginx.exe -s reload
```

## 7. 首次使用流程

### 7.1 登录

访问：

```text
http://服务器IP/
```

使用 `.env` 中配置的：

```text
ADMIN_USERNAME
ADMIN_PASSWORD
```

登录后建议立即修改管理员密码。

### 7.2 添加云账号

进入：

```text
CMDB 管理 -> 云账号管理
```

添加阿里云或腾讯云账号，建议使用只读 RAM/CAM 权限。

### 7.3 同步云资源

进入：

```text
CMDB 管理 -> 同步日志 / 资产中心
```

执行手动同步，或等待自动同步任务。

### 7.4 配置运维中心

进入：

```text
运维中心 -> 服务器管理
```

为服务器添加 SSH / Windows 凭据。

常用功能：

| 菜单 | 用途 |
|---|---|
| 服务器管理 | 资源、凭据、连接入口 |
| 文件管理 | SFTP 文件管理 |
| SSH 终端 | Web SSH |
| 会话管理 | 在线会话断开 |
| 会话回放 | 终端输出回放和历史命令回放 |
| 命令审计 | SSH 命令审计 |
| 登录审计 | 登录成功/失败记录 |
| 运维统计 | 运维数据统计 |

## 8. 生产安全建议

必须完成：

1. 修改 `ADMIN_PASSWORD`。
2. 使用强随机 `JWT_SECRET_KEY`、`AES_SECRET_KEY`、`CREDENTIAL_MASTER_KEY`。
3. `.env` 不提交 Git。
4. `CORS_ORIGINS` 设置为实际域名，不要使用 `*`。
5. 只暴露 80/443，数据库和 Redis 不对公网开放。
6. 使用 HTTPS，建议在 nginx 或 Ingress 层配置证书。
7. 云账号使用最小权限，只授予资源只读和必要账单读取权限。
8. 定期备份 PostgreSQL。
9. 定期轮换 JWT/AES/凭据加密密钥，轮换前必须备份数据库。

## 9. 备份与恢复

> 知识中心生产使用 PostgreSQL 与私有附件一致性备份及隔离恢复检查。下列通用部署样例不覆盖附件快照，也不适用于知识中心现网恢复；请先阅读[知识中心运维手册](docs/operations/knowledge-center-runbook.md)。

### 9.1 Docker 备份

```bash
mkdir -p backups
docker exec opspilot_postgres pg_dump -U opspilot -d opspilot -Fc > backups/opspilot_$(date +%F_%H%M%S).dump
```

### 9.2 Linux 裸机备份

```bash
mkdir -p /opt/opspilot/backups
PGPASSWORD='数据库密码' pg_dump -h 127.0.0.1 -U opspilot -d opspilot -Fc > /opt/opspilot/backups/opspilot_$(date +%F_%H%M%S).dump
```

### 9.3 Windows 备份

```powershell
mkdir C:\opspilot\backups
pg_dump -h 127.0.0.1 -U opspilot -d opspilot -Fc -f C:\opspilot\backups\opspilot.dump
```

### 9.4 恢复

以下命令仅作非知识中心通用环境示例。不要对现网数据库使用 `--clean`；知识中心必须先恢复到新建的隔离数据库并校验附件，再按运维手册审批切换。

Docker：

```bash
docker compose stop backend
cat backups/opspilot.dump | docker exec -i opspilot_postgres pg_restore -U opspilot -d opspilot --clean --if-exists
docker compose start backend
```

Linux：

```bash
sudo systemctl stop opspilot-backend
PGPASSWORD='数据库密码' pg_restore -h 127.0.0.1 -U opspilot -d opspilot --clean --if-exists /opt/opspilot/backups/opspilot.dump
sudo systemctl start opspilot-backend
```

## 10. 常见问题

### 10.1 后端启动失败：Unsafe production configuration

原因：生产环境使用了默认密码或 `CHANGEME` 密钥。

处理：

```bash
grep -n "CHANGEME\|CHANGE_ME" .env backend/.env
```

替换所有弱密码和占位符后重启。

### 10.2 登录后 API 401

检查：

```bash
curl http://服务器IP/api/health
```

如果健康检查正常，清理浏览器缓存或重新登录。

### 10.3 SSH 终端连不上

检查：

1. 服务器安全组是否允许目标 SSH 端口。
2. 凭据是否正确。
3. 后端服务器是否能访问目标内网 IP。
4. nginx 是否配置 WebSocket Upgrade。

nginx 必须包含：

```nginx
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection "upgrade";
proxy_read_timeout 3600s;
```

### 10.4 文件管理连接失败

检查目标服务器是否开启 SFTP。大多数 OpenSSH 默认支持 SFTP。

```bash
ssh 用户名@目标IP
sftp 用户名@目标IP
```

### 10.5 云资源同步为空

检查：

1. 云账号 AK/SK 是否正确。
2. RAM/CAM 权限是否包含资源读取权限。
3. 后端日志是否有云厂商 API 报错。

Docker：

```bash
docker compose logs -f backend
```

Linux：

```bash
sudo journalctl -u opspilot-backend -f
```

### 10.6 数据库迁移失败

查看当前版本：

```bash
alembic current
alembic heads
```

执行升级：

```bash
alembic upgrade head
```

Docker：

```bash
docker compose exec backend alembic upgrade head
```

K8s：

```bash
kubectl -n opspilot exec deploy/backend -- alembic upgrade head
```

## 11. GitHub 上传建议

建议提交以下文件：

```text
README.md
DEPLOYMENT_FULL_GUIDE.md
docker-compose.yml
.env.example
backend/
frontend/
```

不要提交：

```text
.env
backend/.env
backups/
*.dump
*.log
frontend/dist/
backend/.venv/
node_modules/
```

如果尚未配置 `.gitignore`，至少加入：

```gitignore
.env
backend/.env
backups/
*.dump
*.log
backend/.venv/
node_modules/
frontend/node_modules/
frontend/dist/
```

## 12. 最小上线检查清单

部署完成后逐项确认：

```text
[ ] /api/health 返回 healthy
[ ] 管理员可以登录
[ ] 已修改默认管理员密码
[ ] 云账号可以保存并测试连接
[ ] 云资源可以同步
[ ] 服务器凭据可以测试连接
[ ] SSH 终端可连接
[ ] 文件管理可列目录
[ ] 命令审计有记录
[ ] 登录审计有记录
[ ] 会话回放新会话有终端输出
[ ] PostgreSQL 已配置备份
[ ] 仅开放 80/443 到公网
[ ] CORS_ORIGINS 为实际域名
```
