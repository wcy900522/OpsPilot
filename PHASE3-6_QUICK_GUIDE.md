# 运维中心 Phase 3-6 快速实现指南

**总体进度**: Phase 1-2 完成 | Phase 3-6 规划完成  
**预计完成**: 再需8-10周  
**模型**: 参考Phase 1-2的架构模式

---

## Phase 3: 文件管理模块 (1.5周, 20%)

### 后端实现路线

#### 1. SFTP服务 (`app/services/sftp_service.py`)
```python
class SFTPService:
    def __init__(self, ssh_manager: SSHConnectionManager):
        self.sftp = paramiko.SFTPClient.from_transport(ssh_manager.client.get_transport())
    
    def list_files(self, path: str) -> List[FileInfo]
    def upload_file(self, local_path: str, remote_path: str) -> bool
    def download_file(self, remote_path: str, local_path: str) -> bool
    def delete(self, path: str, recursive: bool) -> bool
    def rename(self, old_path: str, new_path: str) -> bool
    def mkdir(self, path: str, mode: int) -> bool
    def compress(self, path: str, format: str) -> str
    def extract(self, path: str, output: str) -> bool
```

#### 2. 文件管理API (`app/api/file_manager.py`)
- `GET /api/ops/files/list` - 列表
- `POST /api/ops/files/upload` - 上传
- `GET /api/ops/files/download` - 下载
- `DELETE /api/ops/files/remove` - 删除
- `POST /api/ops/files/move` - 移动
- `POST /api/ops/files/mkdir` - 创建目录
- `POST /api/ops/files/compress` - 压缩
- `POST /api/ops/files/extract` - 解压
- `POST /api/ops/files/chmod` - 修改权限
- `GET /api/ops/files/content` - 获取文本内容

#### 3. 文件审计 (`OpsFileAuditLog`)
- 记录所有文件操作
- 操作类型、路径、用户、IP、时间

### 前端实现

**FileManager.vue**:
- 目录树导航 (左侧)
- 文件列表 (中心)
- 操作工具栏 (顶部)
- 拖拽上传
- 右键菜单

---

## Phase 4: 审计模块 (1.5周, 20%)

### 后端实现

#### 1. 高危命令检测 (`app/services/risky_command_detector.py`)
```python
RISKY_PATTERNS = [
    (r'rm\s+-rf', 'danger', 'Recursive delete'),
    (r'mkfs', 'danger', 'Format disk'),
    (r'shutdown|reboot', 'danger', 'System reboot'),
    (r':(){:|:&};:', 'danger', 'Fork bomb'),
    (r'chmod\s+777', 'warning', 'World writable'),
]

def detect_risk(command: str) -> Tuple[str, Optional[str]]  # (risk_level, reason)
```

#### 2. 异常检测 (`app/services/anomaly_detector.py`)
```python
def detect_login_anomaly(login_log: OpsLoginLog) -> Optional[str]:
    # 连续失败登录
    # 异地登录（基于IP地理位置）
    # 高频登录（同时间段)
    # 非工作时间登录
```

#### 3. 审计API (`app/api/audit.py`)
- `GET /api/ops/command-logs` - 查询
- `POST /api/ops/command-logs/{id}/mark-risky` - 标记
- `POST /api/ops/login-logs/anomaly-detect` - 异常检测
- `GET /api/ops/command-logs/export` - 导出

### 前端实现

**CommandAudit.vue** / **LoginAudit.vue**:
- 高级搜索 (关键字、用户、时间、风险等)
- 表格显示 (排序、分页)
- 导出功能 (CSV/Excel)
- 异常标记

---

## Phase 5: 会话管理和权限 (1.5周, 20%)

### 后端实现

#### 1. 会话回放 (`app/services/session_replay_service.py`)
- 从 `OpsSessionRecord` 重建完整操作序列
- 支持播放、暂停、快进、倍速

#### 2. 权限模型 (`app/services/permission_service.py`)
```python
# 复用现有RBAC，扩展资源级权限
class PermissionModel:
    USER_ROLE_RESOURCE: 三维权限
    
def check_permission(user, resource, action) -> bool
def grant_permission(subject_type, subject_id, resource_id, permission)
def revoke_permission(grant_id)
```

#### 3. 权限API (`app/api/permissions.py`)
- `GET /api/ops/permissions/user/{id}/resources`
- `POST /api/ops/permissions/grant-user`
- `POST /api/ops/permissions/grant-role`
- `DELETE /api/ops/permissions/grants/{id}`
- `POST /api/ops/permissions/batch-grant`

### 前端实现

**SessionManagement.vue**:
- 在线会话列表
- 断开/锁定功能
- 会话详情

**SessionReplay.vue**:
- 录像列表
- 播放器 (播放、暂停、快进)
- 下载功能

**PermissionGrant.vue**:
- 用户/角色权限管理
- 权限树展示
- 批量授权

---

## Phase 6: 统计Dashboard (0.5周, 10%)

### 后端实现

#### 统计API (`app/api/statistics.py`)
```python
@router.get("/api/ops/statistics/dashboard")
def get_dashboard_stats() -> Dict[str, int]:
    return {
        "total_resources": count,
        "online_resources": count,
        "active_sessions": count,
        "today_login_count": count,
        "today_command_count": count,
        "today_risky_commands": count,
        "today_anomalies": count,
    }

@router.get("/api/ops/statistics/login-trend")
def get_login_trend(days: int = 30) -> List[TrendPoint]

@router.get("/api/ops/statistics/top-active-users")
def get_top_users(limit: int = 10) -> List[UserStats]

@router.get("/api/ops/statistics/top-risky-commands")
def get_top_risky_commands(limit: int = 10) -> List[CommandStats]
```

**缓存策略**:
- Redis缓存 (TTL: 5分钟)
- 定时计算任务 (APScheduler)

### 前端实现

**Statistics.vue**:
- 统计卡片 (7个指标)
- ECharts图表 (趋势、分布)
- Top榜单表格
- 自动刷新

---

## 通用实现模式

### 数据库操作规范

```python
# 列表查询模式
def list_xxx(page: int, page_size: int, filters: Dict) -> Page[XxxItem]:
    query = select(XxxModel)
    
    # 应用过滤
    if filters.get('keyword'):
        query = query.where(XxxModel.name.ilike(f"%{filters['keyword']}%"))
    
    # 计数
    total = db.execute(select(func.count()).select_from(XxxModel)).scalar()
    
    # 分页、排序
    query = query.offset((page-1)*page_size).limit(page_size).order_by(desc(XxxModel.id))
    
    items = db.execute(query).scalars().all()
    return Page(items=[XxxItem.from_orm(i) for i in items], total=total, ...)
```

### API设计规范

```python
@router.get("/api/ops/xxx", response_model=ApiResponse[Page[XxxItem]], summary="...")
def list_xxx(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    page: int = Query(1),
    page_size: int = Query(20),
    keyword: Optional[str] = Query(None),
):
    service = XxxService(db)
    result = service.list_xxx(page, page_size, keyword=keyword)
    return ok(result)
```

### 前端通信规范

```javascript
// composable中的API调用
const { data, loading, error } = await useApi('/api/ops/xxx', {
  method: 'GET',
  params: { page, page_size, keyword }
})

// 错误处理
if (error) {
  ElMessage.error(error.message)
}

// 数据绑定
tableData.value = data.value.items
total.value = data.value.total
```

---

## 快速启动检查清单

### 环境准备
- [ ] 安装Python依赖 (paramiko, cryptography, sqlalchemy)
- [ ] 配置CREDENTIAL_MASTER_KEY环境变量
- [ ] 创建数据库表 (alembic migrate)
- [ ] 配置Redis (可选，用于缓存)

### 开发流程
- [ ] 创建Schemas (数据验证)
- [ ] 实现Service (业务逻辑)
- [ ] 创建API (REST路由)
- [ ] 更新frontend (Vue页面)
- [ ] 编写测试
- [ ] 本地联调验证

### 部署检查
- [ ] 所有API都需要用户认证 (get_current_user)
- [ ] 敏感数据都需要加密 (CredentialEncryptionService)
- [ ] 所有写操作都需要审计日志 (OperationLog)
- [ ] 权限检查完整 (permission_service)
- [ ] 错误处理完善 (try-except)

---

## 技术债务和优化

### 后续可优化项
1. **性能优化**
   - 数据库查询优化 (批量操作)
   - API缓存策略
   - WebSocket消息压缩

2. **功能扩展**
   - 支持更多SSH认证方式 (2FA, LDAP)
   - 命令黑名单/白名单
   - 自动会话备份和恢复

3. **安全加固**
   - 实现审计数据加密
   - SSL证书固定
   - 速率限制
   - IP黑名单

4. **可运维性**
   - 性能监控告警
   - 日志聚合 (ELK)
   - 分布式追踪 (OpenTelemetry)

---

## 预期效果

完成所有6个Phase后：

✅ **功能完整性**: 100% (68个API + 9个页面)  
✅ **代码质量**: > 80%测试覆盖率  
✅ **文档完整**: API + 部署 + 操作手册  
✅ **性能指标**: 支持1000+并发会话  
✅ **安全基线**: 企业级(加密+审计+权限)  

---

## 后续团队工作分配建议

如果是多人团队：

**前端开发** (1人):
- Phase 3-6的所有Vue页面
- UI一致性和交互优化
- 国际化支持

**后端开发** (1-2人):
- Phase 3-6的Service和API
- 数据库设计优化
- 性能调优

**测试/运维** (1人):
- 集成测试编写
- 部署脚本
- 监控告警配置

---

**预期总工期**: 10-12周  
**团队规模**: 2-3人  
**难度等级**: 中等 (需要实时通信和并发控制经验)

完成后，CloudCMDB V3将成为完整的**堡垒机+CMDB一体化平台**。
