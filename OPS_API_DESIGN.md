# CloudCMDB V3 运维中心 - API 设计规划文档

## 总体API规范

- **API前缀**: `/api/ops`
- **认证**: JWT Bearer Token (依赖现有auth体系)
- **响应格式**: 统一的ApiResponse格式
- **错误处理**: 统一的异常处理

## API清单（按模块划分）

### 1. 主机凭据管理 (Host Credentials) - 6个接口

#### 创建凭据
```
POST /api/ops/credentials
Request Body:
{
  "resource_id": 1,
  "username": "root",
  "auth_type": "password",  // 'password' | 'private_key'
  "password": "xxx",         // 密码（明文传输，需HTTPS）
  "private_key": "..."       // SSH私钥（明文传输，需HTTPS）
}
Response: OpsHostCredential
```

#### 获取凭据列表
```
GET /api/ops/credentials
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - resource_id: int (可选)
  - keyword: str (搜索用户名)
  - status: str (可选: 'active'|'inactive')
  - sort_by: str (默认'created_at')
  - order: str (默认'desc')
Response: Page[OpsHostCredential]
```

#### 获取凭据详情
```
GET /api/ops/credentials/{id}
Response: OpsHostCredential
```

#### 更新凭据
```
PUT /api/ops/credentials/{id}
Request Body:
{
  "username": "root",
  "auth_type": "password",
  "password": "xxx",
  "private_key": "..."
}
Response: OpsHostCredential
```

#### 删除凭据
```
DELETE /api/ops/credentials/{id}
Response: {}
```

#### 测试连接
```
POST /api/ops/credentials/{id}/test-connection
Response: {
  "success": bool,
  "message": str,
  "error": str (可选)
}
```

---

### 2. 服务器资源管理 (Server Resources) - 5个接口

#### 获取资源列表
```
GET /api/ops/resources
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - keyword: str (实例名称/IP搜索)
  - cloud_type: str (可选: 'aliyun'|'tencent')
  - region: str (可选)
  - status: str (可选: 'running'|'stopped')
  - environment: str (可选)
  - sort_by: str (默认'sync_time')
  - order: str (默认'desc')
Response: Page[CloudResourceListItem]
```

#### 获取资源详情
```
GET /api/ops/resources/{id}
Response: {
  "id": int,
  "instance_name": str,
  "instance_id": str,
  "cloud_type": str,
  "region": str,
  "zone": str,
  "public_ip": str,
  "private_ip": str,
  "status": str,
  "cpu": int,
  "memory": int,
  "disk": int,
  "environment": str,
  "project": str,
  "owner": str,
  "tags": dict,
  "sync_time": datetime,
  "credentials": [OpsHostCredential],
  "sessions": [OpsSession],
  "command_logs": [OpsCommandLog],
  "login_logs": [OpsLoginLog]
}
```

#### 获取资源的凭据列表
```
GET /api/ops/resources/{id}/credentials
Response: [OpsHostCredential]
```

#### 获取资源的在线会话
```
GET /api/ops/resources/{id}/sessions
Query Params:
  - status: str (默认'active')
Response: [OpsSession]
```

#### 批量刷新资源状态
```
POST /api/ops/resources/batch-refresh
Request Body:
{
  "resource_ids": [1, 2, 3]
}
Response: {}
```

---

### 3. SSH终端管理 (SSH Terminal) - 7个接口

#### 创建终端连接
```
POST /api/ops/terminal/connect
Request Body:
{
  "resource_id": 1,
  "credential_id": 1,
  "cols": 120,
  "rows": 40
}
Response: {
  "session_id": "uuid",
  "ws_url": "ws://host/api/ops/terminal/ws/{session_id}"
}
```

#### 获取会话列表
```
GET /api/ops/terminal/sessions
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - user_id: int (可选)
  - resource_id: int (可选)
  - status: str (可选: 'active'|'closed')
  - sort_by: str (默认'started_at')
  - order: str (默认'desc')
Response: Page[OpsSession]
```

#### 获取会话详情
```
GET /api/ops/terminal/sessions/{id}
Response: OpsSession
```

#### 关闭会话
```
POST /api/ops/terminal/sessions/{id}/close
Request Body:
{
  "reason": str (可选)
}
Response: {}
```

#### 强制断开会话
```
POST /api/ops/terminal/sessions/{id}/terminate
Request Body:
{
  "reason": str (可选)
}
Response: {}
```

#### 锁定会话
```
POST /api/ops/terminal/sessions/{id}/lock
Response: {}
```

#### 解锁会话
```
POST /api/ops/terminal/sessions/{id}/unlock
Response: {}
```

---

### 4. WebSocket接口 (Terminal I/O) - 1个接口

#### 终端WebSocket
```
WebSocket /api/ops/terminal/ws/{session_id}

消息格式（客户端→服务器）:
{
  "type": "input|resize|heartbeat",
  "data": str (输入的命令)
  "cols": int (可选，窗口宽度)
  "rows": int (可选，窗口高度)
}

消息格式（服务器→客户端）:
{
  "type": "output|error|session_closed",
  "data": str (终端输出)
  "timestamp": float
}

事件流:
1. 客户端连接 → 建立SSH连接
2. 客户端发送input → 执行命令并记录
3. 服务器发送output → 流式传输
4. 客户端发送resize → 调整终端大小
5. 客户端断开 → 关闭SSH连接，记录会话结束
```

---

### 5. 文件管理 (File Management) - 10个接口

#### 列出目录
```
GET /api/ops/files/list
Query Params:
  - resource_id: int
  - credential_id: int
  - path: str (默认'/')
Response: {
  "path": str,
  "entries": [
    {
      "name": str,
      "type": str ('file'|'directory'),
      "size": int,
      "mode": str ('755'),
      "owner": str,
      "group": str,
      "modified_at": datetime
    }
  ]
}
```

#### 上传文件
```
POST /api/ops/files/upload
Request Body (multipart/form-data):
  - resource_id: int
  - credential_id: int
  - path: str (目标目录)
  - file: binary
Response: {
  "name": str,
  "size": int,
  "uploaded_at": datetime
}
```

#### 下载文件
```
GET /api/ops/files/download
Query Params:
  - resource_id: int
  - credential_id: int
  - path: str (文件路径)
Response: binary stream
```

#### 删除文件/目录
```
DELETE /api/ops/files/remove
Request Body:
{
  "resource_id": int,
  "credential_id": int,
  "path": str,
  "recursive": bool (可选，删除目录需要)
}
Response: {}
```

#### 移动/重命名
```
POST /api/ops/files/move
Request Body:
{
  "resource_id": int,
  "credential_id": int,
  "source": str,
  "target": str
}
Response: {}
```

#### 创建目录
```
POST /api/ops/files/mkdir
Request Body:
{
  "resource_id": int,
  "credential_id": int,
  "path": str,
  "mode": str (可选，默认'755')
}
Response: {}
```

#### 压缩文件
```
POST /api/ops/files/compress
Request Body:
{
  "resource_id": int,
  "credential_id": int,
  "path": str,
  "format": str ('tar'|'tar.gz'|'zip'),
  "output": str (输出路径，可选)
}
Response: {
  "path": str,
  "size": int
}
```

#### 解压文件
```
POST /api/ops/files/extract
Request Body:
{
  "resource_id": int,
  "credential_id": int,
  "path": str,
  "output": str (可选)
}
Response: {
  "extracted_count": int,
  "size": int
}
```

#### 修改权限
```
POST /api/ops/files/chmod
Request Body:
{
  "resource_id": int,
  "credential_id": int,
  "path": str,
  "mode": str ('755'|'644'|...),
  "recursive": bool (可选)
}
Response: {}
```

#### 获取文件内容（文本）
```
GET /api/ops/files/content
Query Params:
  - resource_id: int
  - credential_id: int
  - path: str
  - encoding: str (默认'utf-8')
Response: {
  "content": str,
  "size": int,
  "encoding": str
}
```

---

### 6. 命令审计 (Command Audit) - 8个接口

#### 获取命令日志
```
GET /api/ops/command-logs
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - keyword: str (搜索命令)
  - user_id: int (可选)
  - resource_id: int (可选)
  - risk_level: str (可选: 'normal'|'warning'|'danger')
  - start_time: datetime (可选)
  - end_time: datetime (可选)
  - sort_by: str (默认'created_at')
  - order: str (默认'desc')
Response: Page[OpsCommandLog]
```

#### 获取命令日志详情
```
GET /api/ops/command-logs/{id}
Response: {
  "id": int,
  "session_id": int,
  "user_id": int,
  "resource_id": int,
  "command": str,
  "result": str,
  "exit_code": int,
  "risk_level": str,
  "risk_reason": str,
  "client_ip": str,
  "created_at": datetime
}
```

#### 标记为高危命令
```
POST /api/ops/command-logs/{id}/mark-risky
Request Body:
{
  "risk_level": str ('warning'|'danger'),
  "risk_reason": str,
  "notify_admins": bool (可选)
}
Response: {}
```

#### 取消高危标记
```
POST /api/ops/command-logs/{id}/unmark-risky
Response: {}
```

#### 导出命令日志
```
GET /api/ops/command-logs/export
Query Params:
  - format: str ('csv'|'excel')
  - filters: json (同查询接口的filters)
Response: binary stream
```

#### 获取高危命令检测规则
```
GET /api/ops/command-logs/risky-rules
Response: {
  "rules": [
    {
      "id": str,
      "pattern": str (正则表达式),
      "description": str,
      "severity": str ('warning'|'danger'),
      "enabled": bool
    }
  ]
}
```

#### 添加高危命令规则
```
POST /api/ops/command-logs/risky-rules
Request Body:
{
  "pattern": str,
  "description": str,
  "severity": str
}
Response: {}
```

#### 删除高危命令规则
```
DELETE /api/ops/command-logs/risky-rules/{rule_id}
Response: {}
```

---

### 7. 登录审计 (Login Audit) - 7个接口

#### 获取登录日志
```
GET /api/ops/login-logs
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - user_id: int (可选)
  - resource_id: int (可选)
  - status: str (可选: 'success'|'failed'|'timeout')
  - anomaly_type: str (可选)
  - start_time: datetime (可选)
  - end_time: datetime (可选)
  - sort_by: str (默认'login_at')
  - order: str (默认'desc')
Response: Page[OpsLoginLog]
```

#### 获取登录日志详情
```
GET /api/ops/login-logs/{id}
Response: OpsLoginLog
```

#### 异常登录检测
```
POST /api/ops/login-logs/anomaly-detect
Request Body:
{
  "lookback_days": int (默认30)
}
Response: {
  "anomalies": [
    {
      "log_id": int,
      "user_id": int,
      "anomaly_type": str,
      "description": str,
      "risk_score": float
    }
  ]
}
```

#### 导出登录日志
```
GET /api/ops/login-logs/export
Query Params:
  - format: str ('csv'|'excel')
  - filters: json (同查询接口的filters)
Response: binary stream
```

#### 获取登录趋势
```
GET /api/ops/login-logs/statistics
Query Params:
  - period: str ('day'|'week'|'month')
  - days: int (默认30)
  - group_by: str (可选: 'user'|'resource'|'status')
Response: {
  "data": [
    {
      "timestamp": datetime,
      "total": int,
      "success": int,
      "failed": int,
      "grouped": dict (可选)
    }
  ]
}
```

#### 标记异常登录
```
POST /api/ops/login-logs/{id}/mark-anomaly
Request Body:
{
  "anomaly_type": str,
  "description": str
}
Response: {}
```

#### 取消异常标记
```
POST /api/ops/login-logs/{id}/unmark-anomaly
Response: {}
```

---

### 8. 会话管理 (Session Management) - 6个接口

#### 获取会话列表
```
GET /api/ops/sessions
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - user_id: int (可选)
  - resource_id: int (可选)
  - status: str (可选: 'active'|'closed')
  - sort_by: str (默认'started_at')
  - order: str (默认'desc')
Response: Page[OpsSession]
```

#### 获取会话详情
```
GET /api/ops/sessions/{id}
Response: OpsSession
```

#### 获取会话的命令日志
```
GET /api/ops/sessions/{id}/command-logs
Query Params:
  - page: int (默认1)
  - page_size: int (默认50)
Response: Page[OpsCommandLog]
```

#### 关闭会话
```
POST /api/ops/sessions/{id}/close
Request Body:
{
  "reason": str (可选)
}
Response: {}
```

#### 强制断开会话
```
POST /api/ops/sessions/{id}/terminate
Request Body:
{
  "reason": str
}
Response: {}
```

#### 发送会话通知
```
POST /api/ops/sessions/{id}/notify
Request Body:
{
  "message": str,
  "level": str ('info'|'warning'|'error')
}
Response: {}
```

---

### 9. 会话回放 (Session Replay) - 4个接口

#### 获取会话录像列表
```
GET /api/ops/session-records
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
  - session_id: int (可选)
  - user_id: int (可选)
  - resource_id: int (可选)
  - start_time: datetime (可选)
  - end_time: datetime (可选)
Response: Page[SessionRecordInfo]
```

#### 获取会话录像
```
GET /api/ops/session-records/{session_id}
Response: {
  "session_id": int,
  "user": User,
  "resource": CloudResource,
  "started_at": datetime,
  "ended_at": datetime,
  "duration": int,
  "records": [
    {
      "id": int,
      "timestamp": float,
      "type": str ('input'|'output'),
      "data": str,
      "window_width": int,
      "window_height": int
    }
  ]
}
```

#### 下载会话录像
```
GET /api/ops/session-records/{session_id}/download
Query Params:
  - format: str ('asciinema'|'json')
Response: binary stream
```

#### 搜索会话内容
```
POST /api/ops/session-records/search
Request Body:
{
  "keyword": str,
  "user_id": int (可选),
  "resource_id": int (可选),
  "start_time": datetime (可选),
  "end_time": datetime (可选)
}
Response: {
  "results": [
    {
      "session_id": int,
      "matched_at": float,
      "context": str
    }
  ]
}
```

---

### 10. 权限授权 (Permission & Authorization) - 8个接口

#### 获取用户的资源权限
```
GET /api/ops/permissions/user/{user_id}/resources
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
Response: Page[OpsResourceGrant]
```

#### 获取角色的资源权限
```
GET /api/ops/permissions/role/{role_id}/resources
Query Params:
  - page: int (默认1)
  - page_size: int (默认20)
Response: Page[OpsResourceGrant]
```

#### 为用户授予资源权限
```
POST /api/ops/permissions/grant-user
Request Body:
{
  "user_id": int,
  "resource_id": int,
  "permission": str ('view'|'terminal'|'file'|'audit'|'admin'),
  "expire_at": datetime (可选)
}
Response: OpsResourceGrant
```

#### 为角色授予资源权限
```
POST /api/ops/permissions/grant-role
Request Body:
{
  "role_id": int,
  "resource_id": int,
  "permission": str,
  "expire_at": datetime (可选)
}
Response: OpsResourceGrant
```

#### 撤销权限
```
DELETE /api/ops/permissions/grants/{grant_id}
Response: {}
```

#### 批量授予权限
```
POST /api/ops/permissions/batch-grant
Request Body:
{
  "subject_type": str ('user'|'role'),
  "subject_ids": [int],
  "resource_ids": [int],
  "permission": str
}
Response: {}
```

#### 获取权限树（用于前端展示）
```
GET /api/ops/permissions/tree
Response: {
  "permissions": [
    {
      "id": str,
      "label": str,
      "description": str,
      "category": str,
      "children": [...]
    }
  ]
}
```

#### 检查用户权限
```
POST /api/ops/permissions/check
Request Body:
{
  "user_id": int,
  "resource_id": int,
  "permission": str
}
Response: {
  "has_permission": bool,
  "reason": str (可选)
}
```

---

### 11. 统计与Dashboard (Statistics) - 6个接口

#### 获取Dashboard概览数据
```
GET /api/ops/statistics/dashboard
Response: {
  "total_resources": int,
  "online_resources": int,
  "active_sessions": int,
  "today_login_count": int,
  "today_command_count": int,
  "today_risky_command_count": int,
  "today_anomaly_login_count": int,
  "last_updated": datetime
}
```

#### 获取登录趋势数据
```
GET /api/ops/statistics/login-trend
Query Params:
  - days: int (默认30)
  - group_by: str (可选: 'user'|'resource')
Response: {
  "trend": [
    {
      "date": datetime,
      "success": int,
      "failed": int,
      "total": int
    }
  ]
}
```

#### 获取命令趋势数据
```
GET /api/ops/statistics/command-trend
Query Params:
  - days: int (默认30)
  - group_by: str (可选: 'user'|'resource')
Response: {
  "trend": [
    {
      "date": datetime,
      "total": int,
      "risky": int
    }
  ]
}
```

#### 获取Top活跃运维人员
```
GET /api/ops/statistics/top-active-users
Query Params:
  - limit: int (默认10)
  - days: int (默认30)
Response: {
  "data": [
    {
      "user_id": int,
      "username": str,
      "login_count": int,
      "command_count": int,
      "session_duration": int
    }
  ]
}
```

#### 获取Top访问服务器
```
GET /api/ops/statistics/top-accessed-resources
Query Params:
  - limit: int (默认10)
  - days: int (默认30)
Response: {
  "data": [
    {
      "resource_id": int,
      "instance_name": str,
      "login_count": int,
      "command_count": int,
      "active_sessions": int
    }
  ]
}
```

#### 获取Top高危命令
```
GET /api/ops/statistics/top-risky-commands
Query Params:
  - limit: int (默认10)
  - days: int (默认30)
Response: {
  "data": [
    {
      "command": str,
      "count": int,
      "severity": str,
      "last_executed_at": datetime
    }
  ]
}
```

---

## API设计总结

| 模块 | 接口数 | 描述 |
|------|--------|------|
| 主机凭据管理 | 6 | CRUD + 测试连接 |
| 服务器资源管理 | 5 | 查询资源、凭据、会话 |
| SSH终端管理 | 7 | 创建/关闭会话、列表查询 |
| WebSocket终端 | 1 | 实时终端I/O |
| 文件管理 | 10 | 上下传、删除、压缩解压等 |
| 命令审计 | 8 | 查询、高危检测、导出 |
| 登录审计 | 7 | 查询、异常检测、导出 |
| 会话管理 | 6 | 查询、关闭、通知 |
| 会话回放 | 4 | 录像查询、下载、搜索 |
| 权限授权 | 8 | 用户/角色权限管理 |
| 统计Dashboard | 6 | 各类统计数据 |
| **总计** | **68个** | 包括1个WebSocket接口 |

## 优先级排序

### P0 - 核心必需 (week 1-2)
1. 主机凭据管理（6个）
2. 服务器资源管理（5个）
3. SSH终端管理+WebSocket（8个）
4. 会话管理（6个）

### P1 - 重要功能 (week 2-3)
5. 文件管理（10个）
6. 命令审计（8个）
7. 登录审计（7个）

### P2 - 监控完善 (week 3-4)
8. 会话回放（4个）
9. 权限授权（8个）
10. 统计Dashboard（6个）
