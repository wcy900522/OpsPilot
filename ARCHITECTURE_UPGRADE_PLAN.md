# 架构升级规划

规划日期：2026-07-01

## 总目标

将 CloudCMDB 演进为 CMDB + 堡垒机 + 发布平台 + 自动化 + 监控 + 工单 + FinOps 的一体化企业运维平台。CMDB 作为统一资产源，运维、发布、监控、成本全部围绕资产 ID 建立关联。

## 1. 运维中心

原则：
- 服务器全部来自 CMDB 自动同步。
- 禁止手工新增服务器。
- Linux 和 Windows 统一在“服务器管理”入口，不拆分两个菜单。
- `os_type` 自动识别，Linux 使用 SSH，Windows 使用 RDP/WinRM。
- SSH/RDP 端口必须可配置，不写死 22/3389。

升级路线：
- Phase 1：完善 SSH 终端、SFTP、命令审计、文件审计、会话文本回放。
- Phase 2：集成 Apache Guacamole，提供浏览器 RDP。
- Phase 3：会话录像对象存储、回放播放器、审计检索。
- Phase 4：高危命令策略、审批授权、运维报表。

## 2. 自动化中心

能力：
- Ansible Inventory 自动来自 CMDB。
- Playbook 管理、批量执行、执行审计。
- 主机分组、标签选择、灰度执行。

## 3. 监控中心

能力：
- Prometheus 指标采集。
- Alertmanager 告警。
- Grafana 嵌入或统一 Dashboard。
- 告警关联 CMDB 资源、应用、负责人。

## 4. 工单中心

能力：
- 变更申请、运维申请、发布审批。
- 权限临时授权。
- 操作前审批、操作后审计。

## 5. FinOps 中心

能力：
- 云成本分析。
- 资源成本归属到应用、部门、环境。
- 预算、异常成本、闲置资源治理。

## 6. 多云治理

范围：
- 阿里云、腾讯云、AWS、华为云。
- 统一资源模型、统一标签、统一成本模型、统一风险模型。

## 技术演进

- 后端拆分领域服务：cmdb、ops、release、k8s、system、finops。
- 后台任务使用 Celery/RQ 或独立 worker。
- WebSocket 终端与 API 服务分离部署。
- 审计和会话录像使用对象存储。
- OpenAPI 契约测试纳入 CI。

