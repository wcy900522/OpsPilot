# CloudCMDB V3 运维中心模块 - 开发进度报告

**报告日期**: 2026-06-30  
**项目状态**: 框架搭建完成，进入实现阶段  
**预计完成**: 4-6周（取决于并行度）

---

## 第一阶段完成情况

### ✅ 任务1: 数据库架构设计

**完成内容**:
- ✅ 设计并实现7个数据表
- ✅ 定义表之间的关系
- ✅ 添加索引和唯一约束
- ✅ 集成到现有CloudCMDB模型

**新增数据表**:
1. `ops_host_credentials` - 主机凭据管理（加密存储SSH密码和私钥）
2. `ops_sessions` - SSH会话记录（连接、断开、时长等）
3. `ops_command_logs` - 命令审计（执行命令、结果、风险级别）
4. `ops_login_logs` - 登录审计（登入/登出、状态、异常标记）
5. `ops_session_records` - 会话回放数据（用于终端操作回放）
6. `ops_file_audit_logs` - 文件操作审计
7. `ops_resource_grants` - 资源权限授权

**核心设计原则**:
- CMDB为唯一资产源，运维中心仅消费不维护
- 所有敏感数据（密码、私钥）使用AES-256加密存储
- 完整的审计日志，支持异常检测
- 灵活的权限模型，支持用户/角色级别的资源权限

**文件位置**:
- 模型文件: `/work/my_cmdb/cloudcmdb/backend/app/models/operations.py`
- 模型导出: `/work/my_cmdb/cloudcmdb/backend/app/models/__init__.py`
- 云资源关系: `/work/my_cmdb/cloudcmdb/backend/app/models/cloud_resource.py`

---

### ✅ 任务2: 后端API设计规划

**完成内容**:
- ✅ 规划68个REST接口
- ✅ 设计WebSocket终端接口
- ✅ 详细的请求/响应格式
- ✅ 优先级排序

**API清单（按模块）**:

| 模块 | 接口数 | 优先级 | 备注 |
|------|--------|--------|------|
| 主机凭据管理 | 6 | P0 | CRUD + 测试连接 |
| 服务器资源管理 | 5 | P0 | 仅查询，不修改 |
| SSH终端管理 | 7 | P0 | 创建/关闭会话 |
| WebSocket终端 | 1 | P0 | 实时终端I/O |
| 文件管理 | 10 | P1 | 上下传、删除、压缩 |
| 命令审计 | 8 | P1 | 查询、高危检测 |
| 登录审计 | 7 | P1 | 查询、异常检测 |
| 会话管理 | 6 | P1 | 查询、断开、通知 |
| 会话回放 | 4 | P2 | 录像查询、下载 |
| 权限授权 | 8 | P2 | 用户/角色权限 |
| 统计Dashboard | 6 | P2 | 各类统计数据 |
| **总计** | **68** | - | 完整的堡垒机功能 |

**文件位置**:
- API设计文档: `/work/my_cmdb/cloudcmdb/OPS_API_DESIGN.md`

---

### ✅ 任务3: 前端页面框架

**完成内容**:
- ✅ 创建运维中心菜单结构（一级菜单，9个子菜单）
- ✅ 创建9个页面组件文件
- ✅ 配置路由和导航
- ✅ 统一的UI框架（Element Plus）

**新增菜单结构**:
```
运维中心 (Operations Center) - 菜单位置: order: 6
├── 服务器资源 (Server Resources)
├── SSH终端 (SSH Terminal)
├── 文件管理 (File Manager)
├── 命令审计 (Command Audit)
├── 登录审计 (Login Audit)
├── 会话管理 (Session Management)
├── 会话回放 (Session Replay)
├── 权限授权 (Permission Grant)
└── 运维统计 (Statistics Dashboard)
```

**前端页面文件**:
- `ServerResources.vue` - 服务器列表、凭据管理
- `SshTerminal.vue` - 多标签页终端、xterm.js集成
- `FileManager.vue` - 文件树、文件列表、上下传
- `CommandAudit.vue` - 命令查询、高危标记、导出
- `LoginAudit.vue` - 登录查询、异常检测、趋势分析
- `SessionManagement.vue` - 在线会话、断开控制
- `SessionReplay.vue` - 录像列表、播放器、下载
- `PermissionGrant.vue` - 用户/角色授权、权限管理
- `Statistics.vue` - Dashboard卡片、图表、Top榜单

**文件位置**:
- 页面目录: `/work/my_cmdb/cloudcmdb/frontend/src/views/operations/`
- 路由配置: `/work/my_cmdb/cloudcmdb/frontend/src/router/index.ts`

**路由树**:
```
/operations
├── /operations/resources → ServerResources.vue
├── /operations/terminal → SshTerminal.vue
├── /operations/files → FileManager.vue
├── /operations/command-audit → CommandAudit.vue
├── /operations/login-audit → LoginAudit.vue
├── /operations/sessions → SessionManagement.vue
├── /operations/replay → SessionReplay.vue
├── /operations/permissions → PermissionGrant.vue
└── /operations/statistics → Statistics.vue
```

---

## 后续开发计划

### Phase 1: 服务器资源模块 (预计 1周)
**预计工作量**: 20%

**后端任务**:
- [ ] 实现凭据管理API（6个接口）
  - POST /api/ops/credentials - 创建凭据
  - GET /api/ops/credentials - 列表
  - GET /api/ops/credentials/{id} - 详情
  - PUT /api/ops/credentials/{id} - 更新
  - DELETE /api/ops/credentials/{id} - 删除
  - POST /api/ops/credentials/{id}/test-connection - 测试

- [ ] 实现资源查询API（5个接口）
  - GET /api/ops/resources - 资源列表
  - GET /api/ops/resources/{id} - 资源详情
  - GET /api/ops/resources/{id}/credentials - 凭据列表
  - GET /api/ops/resources/{id}/sessions - 在线会话
  - POST /api/ops/resources/batch-refresh - 批量刷新

- [ ] 实现凭据加密服务
  - AES-256加密算法
  - 密钥管理（环境变量或密钥管理服务）

- [ ] 实现权限验证
  - 复用现有RBAC体系
  - 资源级权限检查

**前端任务**:
- [ ] 实现ServerResources.vue页面
  - 服务器列表表格（搜索、筛选、分页）
  - 凭据管理对话框（增删改）
  - 测试连接功能
  - 权限控制

**测试任务**:
- [ ] 单元测试（凭据加密、权限检查）
- [ ] 集成测试（API端到端）
- [ ] UI测试（页面交互）

---

### Phase 2: SSH终端模块 (预计 2周)
**预计工作量**: 25%

**后端任务**:
- [ ] 实现WebSocket处理框架
  - 连接建立/关闭
  - 消息路由
  - 广播和单播

- [ ] 实现SSH连接管理（使用Paramiko）
  - SSH连接池
  - 自动重连
  - 超时控制

- [ ] 实现终端WebSocket接口
  - 实时输入/输出
  - 窗口大小调整
  - Heartbeat保活

- [ ] 实现会话管理API（7个接口）
  - POST /api/ops/terminal/connect
  - GET /api/ops/terminal/sessions
  - POST /api/ops/terminal/sessions/{id}/close
  - 等...

- [ ] 实现命令审计日志
  - 自动记录所有执行的命令
  - 异步写入数据库

**前端任务**:
- [ ] 集成xterm.js库
  - 终端UI渲染
  - 复制粘贴支持
  - 字体大小调整

- [ ] 实现SshTerminal.vue页面
  - 多标签页管理
  - WebSocket连接
  - 用户交互

- [ ] 实现新建连接对话框
  - 服务器选择
  - 凭据选择
  - 窗口大小配置

**测试任务**:
- [ ] SSH连接可靠性测试
- [ ] 并发会话测试
- [ ] 长连接保活测试
- [ ] 断线重连测试

---

### Phase 3: 文件管理模块 (预计 1.5周)
**预计工作量**: 20%

**后端任务**:
- [ ] 实现SFTP文件操作（使用Paramiko SFTP）
  - 文件列表
  - 文件上传/下载
  - 文件删除
  - 文件移动/重命名
  - 目录创建

- [ ] 实现文件管理API（10个接口）
  - GET /api/ops/files/list
  - POST /api/ops/files/upload
  - GET /api/ops/files/download
  - DELETE /api/ops/files/remove
  - POST /api/ops/files/move
  - 等...

- [ ] 实现文件操作审计
  - 记录所有文件操作
  - 操作结果跟踪

- [ ] 实现压缩/解压功能
  - tar, tar.gz, zip格式支持
  - 服务器端压缩

**前端任务**:
- [ ] 实现FileManager.vue页面
  - 目录树导航
  - 文件列表视图
  - 拖拽上传
  - 右键菜单

- [ ] 实现文件操作UI
  - 上传/下载进度条
  - 删除确认
  - 重命名编辑

**测试任务**:
- [ ] 大文件传输测试
- [ ] 权限检查测试
- [ ] 审计日志完整性测试

---

### Phase 4: 命令和登录审计模块 (预计 1.5周)
**预计工作量**: 20%

**后端任务**:
- [ ] 实现命令日志API（8个接口）
  - GET /api/ops/command-logs
  - POST /api/ops/command-logs/{id}/mark-risky
  - 等...

- [ ] 实现高危命令检测
  - 预设规则（rm -rf, mkfs, shutdown等）
  - 自定义规则引擎
  - 实时告警

- [ ] 实现登录日志API（7个接口）
  - GET /api/ops/login-logs
  - POST /api/ops/login-logs/anomaly-detect
  - 等...

- [ ] 实现异常登录检测
  - 连续失败登录
  - 异地登录（基于IP地理位置）
  - 高频登录
  - 非工作时间登录

- [ ] 实现导出功能
  - CSV/Excel格式
  - 大数据集分页导出

**前端任务**:
- [ ] 实现CommandAudit.vue页面
  - 高级搜索（关键字、用户、服务器、时间、风险等级）
  - 结果表格（排序、分页）
  - 导出功能

- [ ] 实现LoginAudit.vue页面
  - 登录查询
  - 趋势统计图表
  - 异常标记

**测试任务**:
- [ ] 高危命令检测准确性
- [ ] 异常检测算法验证
- [ ] 大数据量查询性能

---

### Phase 5: 会话管理和权限授权 (预计 1.5周)
**预计工作量**: 20%

**后端任务**:
- [ ] 完善会话管理API（6个接口）
  - 在线会话查询
  - 强制断开
  - 发送通知

- [ ] 实现会话录像数据结构
  - 完整的终端操作流记录
  - 时间戳和窗口大小

- [ ] 实现会话回放API（4个接口）
  - GET /api/ops/session-records
  - GET /api/ops/session-records/{session_id}
  - GET /api/ops/session-records/{session_id}/download
  - POST /api/ops/session-records/search

- [ ] 实现权限授权API（8个接口）
  - GET /api/ops/permissions/user/{user_id}/resources
  - POST /api/ops/permissions/grant-user
  - DELETE /api/ops/permissions/grants/{grant_id}
  - 等...

- [ ] 实现权限检查中间件
  - 资源级权限验证
  - 权限缓存

**前端任务**:
- [ ] 实现SessionManagement.vue
  - 在线会话列表
  - 断开确认
  - 通知发送

- [ ] 实现SessionReplay.vue
  - 录像列表
  - 播放器（播放、暂停、快进、倍速）
  - 下载功能

- [ ] 实现PermissionGrant.vue
  - 用户权限授予
  - 角色权限授予
  - 权限树展示

**测试任务**:
- [ ] 权限模型完整性测试
- [ ] 会话回放准确性测试
- [ ] 权限缓存一致性测试

---

### Phase 6: 统计Dashboard (预计 0.5周)
**预计工作量**: 10%

**后端任务**:
- [ ] 实现统计API（6个接口）
  - GET /api/ops/statistics/dashboard
  - GET /api/ops/statistics/login-trend
  - GET /api/ops/statistics/command-trend
  - GET /api/ops/statistics/top-active-users
  - GET /api/ops/statistics/top-accessed-resources
  - GET /api/ops/statistics/top-risky-commands

- [ ] 实现统计数据计算
  - 缓存策略（Redis）
  - 定时计算任务（APScheduler）

**前端任务**:
- [ ] 实现Statistics.vue页面
  - 统计卡片（总数、在线数、会话数等）
  - ECharts图表（趋势、分布）
  - Top榜单表格
  - 自动刷新

**测试任务**:
- [ ] 统计数据准确性
- [ ] 图表性能（大数据量）
- [ ] 缓存更新及时性

---

## 交付清单

### 数据库
- [ ] 数据库Migration脚本
- [ ] 表结构文档
- [ ] 索引优化说明

### 后端代码
- [ ] 68个API实现
- [ ] 服务层代码（业务逻辑）
- [ ] 数据访问层代码（ORM）
- [ ] 异常处理和错误码
- [ ] 中间件（权限、审计）
- [ ] 单元测试
- [ ] 集成测试

### 前端代码
- [ ] 9个页面组件
- [ ] API调用封装（composables）
- [ ] 状态管理（Pinia stores）
- [ ] 工具函数
- [ ] 样式表（符合CloudCMDB V3风格）
- [ ] 单元测试
- [ ] E2E测试

### 文档
- [ ] API文档（Swagger/OpenAPI）
- [ ] 数据库设计文档
- [ ] 部署指南
- [ ] 操作手册
- [ ] 测试报告
- [ ] 功能验收报告

### 安全
- [ ] 凭据加密实现
- [ ] SSL/TLS for WebSocket
- [ ] 权限检查完整性
- [ ] 审计日志完整性
- [ ] SQL注入防护
- [ ] XSS防护
- [ ] CSRF防护

---

## 技术栈确认

### 后端
- **框架**: FastAPI 0.109.0+
- **ORM**: SQLAlchemy 2.0+
- **数据库**: MySQL 5.7+
- **缓存**: Redis (可选)
- **消息队列**: RabbitMQ (可选，用于异步任务)
- **SSH库**: Paramiko 2.12+
- **加密**: cryptography (AES-256)
- **定时任务**: APScheduler

### 前端
- **框架**: Vue 3
- **构建工具**: Vite
- **UI库**: Element Plus
- **状态管理**: Pinia
- **路由**: Vue Router
- **图表**: ECharts
- **终端**: xterm.js
- **HTTP客户端**: axios

---

## 估时和里程碑

| 阶段 | 预计工作量 | 预计耗时 | 里程碑 |
|------|----------|---------|--------|
| Phase 1 | 20% | 1周 | 服务器资源管理可用 |
| Phase 2 | 25% | 2周 | SSH终端可用 |
| Phase 3 | 20% | 1.5周 | 文件管理可用 |
| Phase 4 | 20% | 1.5周 | 审计模块完整 |
| Phase 5 | 20% | 1.5周 | 会话回放、权限控制完整 |
| Phase 6 | 10% | 0.5周 | Dashboard完整 |
| 测试和优化 | - | 1周 | 全面测试、性能优化 |
| **总计** | 100% | **9周** | 生产就绪 |

---

## 重要建议

1. **安全第一**: 特别关注凭据加密、权限检查、审计日志
2. **性能优化**: SSH连接池、数据库索引、API缓存
3. **容错设计**: 自动重连、会话恢复、错误降级
4. **监控告警**: 异常登录检测、高危命令告警、会话超时告警
5. **文档完善**: API文档、部署指南、操作手册要详细
6. **测试充分**: 单元测试、集成测试、性能测试、安全测试

---

## 下一步行动

1. **数据库初始化**: 运行Migration脚本创建表结构
2. **后端开发**: 按Priority排序实现API
3. **前端开发**: 实现各个页面的实际功能
4. **联调测试**: 前后端集成测试
5. **安全审计**: 进行安全性评估
6. **部署验证**: 测试环境和生产环境部署

---

**项目经理**: AI Assistant  
**最后更新**: 2026-06-30  
**下次审查**: 每周一 10:00
