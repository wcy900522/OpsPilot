# 重构计划

计划日期：2026-07-01

## P0 上线前必须完成

- 替换 `backend/app/api/terminal.py` 中 WebSocket `eval(data)` 为 `json.loads`。
- 强制生产密钥检查，禁止默认 JWT/AES/CREDENTIAL key 启动。
- 收敛 CORS 到明确域名。
- 所有管理接口加入角色权限校验。
- 运维资源接口加入 `OpsResourceGrant` 授权校验。
- 实现或隐藏 Windows mock 能力，避免用户误认为生产可用。
- 执行 Alembic 全量迁移验证。

## P1 稳定性重构

- 删除旧 auth store 和旧布局，统一到 `stores/auth.js` 与 `DefaultLayout.vue`。
- 统一前端 API client，禁止业务页面直接 `axios`。
- 后端清理重复 router，特别是 `audit.py` 中重复命令审计定义。
- 为菜单到 API 建立自动化闭环检查脚本。
- 补充 pytest：auth、system、ops、dashboard、cicd、k8s。

## P2 性能重构

- Vite vendor chunk 拆包：Vue、Element Plus、ECharts、xterm。
- Dashboard 统计缓存。
- 审计表按月分区。
- 会话记录落对象存储，数据库保存元数据。

## P3 架构演进

- 运维中心接入 Guacamole。
- 自动化中心接入 Ansible。
- 监控中心接入 Prometheus、Grafana、Alertmanager。
- 工单中心承接权限申请、发布审批、变更审批。
- FinOps 中心统一多云成本。

