# CloudCMDB V3.0 数据库设计文档

## 概述
本文档为 CloudCMDB V3.0 新增 7 个功能模块的数据库设计，包括表结构、索引策略和关系说明。

---

## 1. 风险中心 (Risk Management)

### 数据表

#### risk_assets
风险资产库 - 存储需要进行风险评估的资产

```
PK: id (INT)
- asset_id (INT, FK) -> 关联到 cloud_resources 或 k8s_resources
- asset_type (VARCHAR) -> cloud_resource / k8s_resource / application / service
- risk_level (VARCHAR) -> critical / high / medium / low / unknown
- exposure_score (INT) -> 0-100 风险暴露分数
- last_assessment_at (DATETIME)
- status (VARCHAR) -> active / archived / quarantined / remediated
- tags (JSONB) -> 标签
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (asset_id), (asset_type), (risk_level), (status), (last_assessment_at)
```

#### risk_assessments
风险评估记录 - 每次风险评估的详细信息

```
PK: id (INT)
FK: risk_asset_id (INT) -> risk_assets
- assessment_type (VARCHAR) -> vulnerability / compliance / security_config / threat / performance
- severity (VARCHAR) -> critical / high / medium / low / info
- description (TEXT)
- remediation_suggestion (TEXT)
- evidence (JSONB) -> 证据和评估数据
- assessed_by (INT, FK) -> users
- assessed_at (DATETIME)
- status (VARCHAR) -> pending / in_progress / completed / remediated
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (risk_asset_id), (assessment_type), (severity), (assessed_by), (status)
```

#### risk_history
风险历史记录 - 风险资产和评估的变更历史

```
PK: id (INT)
FK: risk_asset_id (INT) -> risk_assets
FK: assessment_id (INT) -> risk_assessments
- action (VARCHAR) -> created / updated / assessed / remediated / escalated / archived
- old_value (JSONB)
- new_value (JSONB)
- actor_id (INT, FK) -> users
- reason (TEXT)
- created_at (DATETIME)

INDEX: (risk_asset_id), (assessment_id), (action), (actor_id), (created_at)
```

---

## 2. 发布策略 (Release Strategy Management)

### 数据表

#### release_strategies (已存在，扩展)
发布策略定义

```
PK: id (INT)
- name (VARCHAR, UNIQUE)
- strategy_type (VARCHAR) -> normal / rolling / blue_green / canary / grayscale
- config (JSONB)
- description (TEXT)
- is_builtin (BOOLEAN)
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (name), (strategy_type)
```

#### strategy_rules
策略规则 - 定义具体的发布规则

```
PK: id (INT)
FK: strategy_id (INT) -> release_strategies
- rule_name (VARCHAR)
- rule_type (VARCHAR) -> validation / timing / rollback / notification / approval_gate
- condition (JSONB) -> 规则条件
- action (JSONB) -> 执行动作
- priority (INT) -> 优先级
- is_enabled (BOOLEAN)
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (strategy_id), (rule_type), (priority), (is_enabled)
```

#### strategy_history
策略变更历史

```
PK: id (INT)
FK: strategy_id (INT) -> release_strategies
- action (VARCHAR) -> created / updated / tested / deployed / rollback
- old_config (JSONB)
- new_config (JSONB)
- operator_id (INT, FK) -> users
- result (VARCHAR) -> success / partial / failed
- message (TEXT)
- created_at (DATETIME)

INDEX: (strategy_id), (action), (operator_id), (created_at)
```

---

## 3. 应用拓扑 (Application Topology)

### 数据表

#### app_topologies
应用拓扑关系 - 定义应用间的依赖关系

```
PK: id (INT)
FK: application_id (INT) -> applications
- topology_name (VARCHAR)
- topology_type (VARCHAR) -> service_mesh / component_graph / dependency_chain / workflow
- description (TEXT)
- graph_data (JSONB) -> 拓扑图结构数据
- metadata (JSONB) -> 额外元数据
- status (VARCHAR) -> draft / active / archived
- created_by (INT, FK) -> users
- created_at (DATETIME)
- updated_at (DATETIME)

UNIQUE: (application_id, topology_name)
INDEX: (application_id), (topology_type), (status), (created_by)
```

#### topology_edges
拓扑边 - 节点间的连接关系

```
PK: id (INT)
FK: topology_id (INT) -> app_topologies
- source_node_id (VARCHAR) -> 源节点标识
- target_node_id (VARCHAR) -> 目标节点标识
- edge_type (VARCHAR) -> depends_on / calls / references / contains / inherits
- relationship_type (VARCHAR) -> sync / async / event_driven
- weight (FLOAT) -> 权重/强度
- metadata (JSONB) -> SLA, latency, error_rate 等
- created_at (DATETIME)
- updated_at (DATETIME)

UNIQUE: (topology_id, source_node_id, target_node_id, edge_type)
INDEX: (topology_id), (source_node_id), (target_node_id), (edge_type)
```

---

## 4. Helm 管理 (Helm Management)

### 数据表

#### helm_releases
Helm Release 管理

```
PK: id (INT)
FK: application_id (INT) -> applications
FK: environment_id (INT) -> environments
FK: k8s_cluster_id (INT) -> k8s_clusters
- release_name (VARCHAR)
- namespace (VARCHAR)
- chart_id (INT, FK) -> helm_charts
- repository_id (INT, FK) -> helm_repositories
- version (VARCHAR)
- status (VARCHAR) -> deployed / failed / pending / superseded / undeployed / uninstalling / uninstalled
- revision (INT)
- release_values (JSONB)
- deployment_time (DATETIME)
- next_update_time (DATETIME)
- created_by (INT, FK) -> users
- created_at (DATETIME)
- updated_at (DATETIME)

UNIQUE: (application_id, environment_id, release_name)
INDEX: (application_id), (environment_id), (k8s_cluster_id), (status), (chart_id)
```

#### helm_repositories
Helm 仓库配置

```
PK: id (INT)
- repo_name (VARCHAR, UNIQUE)
- repo_url (VARCHAR)
- repo_type (VARCHAR) -> stable / incubator / custom / private
- username (VARCHAR)
- password_encrypted (TEXT)
- ca_cert (TEXT)
- tls_cert (TEXT)
- tls_key (TEXT)
- is_enabled (BOOLEAN)
- sync_status (VARCHAR) -> syncing / success / failed
- last_sync_time (DATETIME)
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (repo_name), (repo_type), (is_enabled)
```

#### helm_charts
Helm Chart 缓存

```
PK: id (INT)
FK: repository_id (INT) -> helm_repositories
- chart_name (VARCHAR)
- chart_version (VARCHAR)
- app_version (VARCHAR)
- description (TEXT)
- keywords (JSONB) -> 关键词数组
- maintainers (JSONB) -> 维护者信息
- chart_yaml (TEXT) -> 完整 Chart.yaml 内容
- values_yaml (TEXT) -> 默认 values.yaml
- readme_content (TEXT)
- created_at (DATETIME)
- updated_at (DATETIME)

UNIQUE: (repository_id, chart_name, chart_version)
INDEX: (repository_id), (chart_name), (chart_version)
```

---

## 5. ArgoCD 管理 (ArgoCD Management)

### 数据表

#### argocd_apps
ArgoCD Application 管理

```
PK: id (INT)
FK: application_id (INT) -> applications
FK: environment_id (INT) -> environments
FK: argocd_instance_id (INT) -> argocd_instances
- app_name (VARCHAR)
- project (VARCHAR) -> ArgoCD project
- repo_url (VARCHAR)
- target_revision (VARCHAR) -> branch / tag / commit hash
- path (VARCHAR) -> Git 中的路径
- dest_server (VARCHAR) -> K8s API server URL
- dest_namespace (VARCHAR)
- sync_policy (JSONB) -> 自动同步策略配置
- sync_status (VARCHAR) -> Synced / OutOfSync / Unknown
- health_status (VARCHAR) -> Healthy / Progressing / Degraded / Unknown
- last_sync_time (DATETIME)
- last_sync_result (JSONB)
- created_by (INT, FK) -> users
- created_at (DATETIME)
- updated_at (DATETIME)

UNIQUE: (application_id, environment_id)
INDEX: (application_id), (environment_id), (argocd_instance_id), (sync_status), (health_status)
```

#### argocd_syncs
ArgoCD 同步历史

```
PK: id (INT)
FK: argocd_app_id (INT) -> argocd_apps
- sync_type (VARCHAR) -> auto / manual / webhook / scheduled
- sync_phase (VARCHAR) -> Pending / Running / Terminating / Terminated / Error
- sync_result (VARCHAR) -> succeeded / failed / error
- revision (VARCHAR) -> Git commit hash
- resources_applied (JSONB) -> 应用的资源列表
- error_message (TEXT)
- operator_id (INT, FK) -> users
- started_at (DATETIME)
- completed_at (DATETIME)
- created_at (DATETIME)

INDEX: (argocd_app_id), (sync_type), (sync_result), (operator_id), (created_at)
```

#### argocd_sources
ArgoCD 源配置

```
PK: id (INT)
FK: argocd_app_id (INT) -> argocd_apps
- source_type (VARCHAR) -> git / helm / kustomize / plugin
- repo_url (VARCHAR)
- path (VARCHAR)
- target_revision (VARCHAR)
- helm_values (JSONB)
- kustomize_images (JSONB)
- plugin_config (JSONB)
- is_primary (BOOLEAN) -> 是否为主源
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (argocd_app_id), (source_type)
UNIQUE: (argocd_app_id, source_type) -> 每个应用每种类型只有一个源
```

---

## 6. 日志中心 (Log Management)

### 数据表

#### log_entries
日志条目

```
PK: id (BIGINT)
FK: source_id (INT) -> log_sources
- log_level (VARCHAR) -> DEBUG / INFO / WARN / ERROR / FATAL
- message (TEXT)
- service_name (VARCHAR)
- pod_name (VARCHAR)
- node_name (VARCHAR)
- trace_id (VARCHAR)
- span_id (VARCHAR)
- user_id (INT, FK) -> users
- request_path (VARCHAR)
- method (VARCHAR)
- status_code (INT)
- response_time_ms (INT)
- error_stack (TEXT)
- tags (JSONB)
- created_at (DATETIME)

INDEX: (source_id), (created_at), (log_level), (service_name), (trace_id)
INDEX: (user_id, created_at)
PARTITION: 按 created_at 按月分区
```

#### log_sources
日志源配置

```
PK: id (INT)
- source_name (VARCHAR, UNIQUE)
- source_type (VARCHAR) -> kubernetes / application / system / audit / custom
- cloud_type (VARCHAR) -> aliyun / tencent / self_hosted
- protocol (VARCHAR) -> syslog / http / kafka / elasticsearch / s3
- endpoint (VARCHAR)
- credentials (JSONB) -> 加密的凭证信息
- log_format (VARCHAR) -> json / text / structured
- parse_rules (JSONB)
- retention_days (INT) -> 日志保留天数
- is_enabled (BOOLEAN)
- last_check_time (DATETIME)
- health_status (VARCHAR) -> healthy / degraded / unhealthy
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (source_name), (source_type), (is_enabled)
```

#### log_aggregates
日志聚合统计

```
PK: id (INT)
FK: source_id (INT) -> log_sources
- aggregate_type (VARCHAR) -> by_level / by_service / by_error / by_user / by_endpoint
- time_bucket (VARCHAR) -> hourly / daily / weekly / monthly
- bucket_start (DATETIME)
- bucket_end (DATETIME)
- metric_name (VARCHAR)
- metric_value (INT)
- percentile_50 (FLOAT)
- percentile_95 (FLOAT)
- percentile_99 (FLOAT)
- metadata (JSONB)
- created_at (DATETIME)

INDEX: (source_id), (aggregate_type), (bucket_start), (metric_name)
```

---

## 7. 发布统计 (Release Metrics)

### 数据表

#### release_metrics
发布性能指标

```
PK: id (INT)
FK: release_process_id (INT) -> release_processes
- metric_type (VARCHAR) -> deployment_frequency / lead_time / failure_rate / mttr
- metric_value (FLOAT)
- metric_unit (VARCHAR) -> count / seconds / percent / percentage
- success (BOOLEAN)
- rollback_required (BOOLEAN)
- rollback_reason (TEXT)
- deployment_duration_seconds (INT)
- approval_duration_seconds (INT)
- test_duration_seconds (INT)
- total_duration_seconds (INT)
- created_at (DATETIME)
- updated_at (DATETIME)

INDEX: (release_process_id), (metric_type), (created_at)
```

#### release_stats
发布统计聚合

```
PK: id (INT)
FK: application_id (INT) -> applications
FK: environment_id (INT) -> environments
- time_bucket (VARCHAR) -> hourly / daily / weekly / monthly
- bucket_start (DATETIME)
- bucket_end (DATETIME)
- total_releases (INT)
- successful_releases (INT)
- failed_releases (INT)
- rollback_count (INT)
- avg_deployment_time (INT)
- avg_approval_time (INT)
- success_rate (FLOAT)
- mttr (INT) -> Mean Time To Recovery
- mtbf (INT) -> Mean Time Between Failure
- metadata (JSONB)
- created_at (DATETIME)
- updated_at (DATETIME)

UNIQUE: (application_id, environment_id, bucket_start)
INDEX: (application_id), (environment_id), (bucket_start)
```

---

## 数据关系图

```
users
  ├─→ risk_assessments (assessed_by)
  ├─→ risk_history (actor_id)
  ├─→ strategy_history (operator_id)
  ├─→ app_topologies (created_by)
  ├─→ helm_releases (created_by)
  ├─→ argocd_apps (created_by)
  ├─→ argocd_syncs (operator_id)
  └─→ log_entries (user_id)

applications
  ├─→ app_topologies
  ├─→ helm_releases
  ├─→ argocd_apps
  └─→ release_stats

environments
  ├─→ helm_releases
  ├─→ argocd_apps
  └─→ release_stats

k8s_clusters
  └─→ helm_releases

release_strategies
  ├─→ strategy_rules
  └─→ strategy_history

release_processes
  ├─→ release_metrics
  └─→ argocd_apps

cloud_resources / k8s_resources
  └─→ risk_assets

helm_repositories
  ├─→ helm_charts
  └─→ helm_releases

log_sources
  ├─→ log_entries
  └─→ log_aggregates
```

---

## 命名规范

- 表名: 复数形式，snake_case
- 字段名: snake_case
- 外键列: {table}_id
- 时间戳: created_at / updated_at (DATETIME with timezone)
- 状态字段: status / state (VARCHAR)
- 标志位: is_* / has_*
- JSON字段: JSONB (PostgreSQL)
- 唯一性: 在表定义中指定 UNIQUE 约束
- 索引: 前缀 ix_{tablename}_{field}

## 索引策略

1. 所有 FK 列必须有索引
2. 所有 WHERE 子句常用字段必须有索引
3. 时间范围查询字段必须有索引
4. JOIN 频繁的字段必须有索引
5. 避免过度索引，控制 INSERT/UPDATE 性能

## 分区策略

- log_entries: 按月份分区（大表优化）
- release_metrics: 按季度建立视图

## 性能考量

1. JSONB 字段使用 GIN 索引加速查询
2. 大量历史查询时使用分区表
3. 定期清理过期日志（retention_days）
4. 聚合表预计算统计指标
