# 审计 IP、失败详情与投递可靠性修复

最新后续验证与状态见 [2026-09-14 收尾报告](Continuation-2026-09-14.md)。下方结果保留原执行日期；
R4/R5、缓存故障行为及请求 ID 审计关联已在后续验证中补齐，生产验收仍独立跟踪。

日期：2026-09-11。当前项目工作树直接更新，未启动新环境、服务或执行生产迁移。

## 修复行为

### R1：Kubernetes 审计 IP

`kubernetes_center._client_ip` 与 `_request_ip` 统一调用 `api.deps.client_ip`。
只有配置的可信代理可提供来源 IP；转发链从右向左解析到首个不可信跳点。
该逻辑覆盖 Pod Exec 和使用 `_request_ip` 的资源/Helm 等操作审计。
原有 IP 用例扩展到共享解析器、Kubernetes HTTP 和 WebSocket 三条路径。

### R2：失败响应详情

审计中间件改为直接观察 ASGI 收发消息。普通 JSON 错误及分块 JSON 错误
现在可记录详情，响应状态、头和内容原样传递，不预读或重建流式响应。

- 请求体与错误体的内存捕获各上限 64 KiB。
- 成功响应不记录正文；错误详情最多 2000 字符。
- JSON 使用递归敏感字段脱敏，Pydantic 的 `input`、`ctx` 隐去。
- 超限、非 JSON、无效 JSON 不记录原始正文，只记录类型/超限标记。
- 中断响应保留审计记录；大请求记录大小，不保存截断后的原始内容。
- 非有限数值被转换为标记，避免不兼容 PostgreSQL JSONB 的数值阻塞批次。

脱敏以结构化字段为基础；错误消息应继续遵循业务层不拼入凭据的规则。

### R3：持久化待写记录与恢复

新增 `backend/app/core/audit_writer.py`，代替会在满载/失败时丢弃的内存队列。

1. 每条记录在线程中写入私有临时文件并 fsync，再原子改名为待投递文件；
   文件权限 0600、目录 0700。`submit` 等待本地持久化，不等待 PostgreSQL。
2. 后台每批最多 50 条提交 PostgreSQL，提交成功后才删除待投递文件。
3. 写库失败保留原文件，并按 1/2/4/8/16/30 秒退避重试。
4. 应用启动即恢复目录中的待投递记录，不依赖出现下一条新请求。
5. 正常退出尝试排空；故障或超时保留文件，下次启动继续。默认退出等待 10 秒。
6. 同一持久目录的消费者用 `flock` 互斥，生产者仍可独立落盘；普通并发消费不重复处理同一批次。
7. 审计创建时间保留请求入队时刻。若排队期间操作者被删除，保留用户名、清空失效用户外键。
8. 损坏文件改名为 `.invalid` 并告警，保留供人工检查，不阻塞其他有效记录。

## 配置与部署边界

- `OPERATION_AUDIT_SPOOL_DIR`：原生运行默认 `data/audit-spool`，相对于后端工作目录。
- `OPERATION_AUDIT_SHUTDOWN_SECONDS`：默认 10 秒，上限 60 秒。
- Compose 模板增加 `audit_spool` 持久卷；镜像预建目录并交给 appuser。
  本轮只更新配置，未创建该卷或重启现有容器。
- 目录须位于持久的本地文件系统。不同主机各保留各自待写目录；共享网络盘的锁语义未验证。

交付语义为**至少一次**：进程在数据库提交后、删除文件前崩溃，恢复时可能
重复写入。未增加数据库幂等字段，不宣称 exactly-once。

保障从本地持久接收成功开始；磁盘满/只读或机器磁盘丢失不在该保障内。
本地落盘失败会记 CRITICAL 日志，但不回滚已执行的业务操作；运维需要监测
磁盘容量、目录积压和失败日志。超时取消后台协程不能中断已运行的同步数据库线程，
文件锁会随线程完成或进程退出释放，待写文件保留。

## 验证

针对性命令（backend 目录，项目已有 Python 环境）：

```sh
APP_ENV=test .venv/bin/python -m pytest tests/test_audit_delivery.py \
  tests/test_operation_audit_log.py tests/test_client_ip_resolution.py -q \
  --junitxml=../docs/security/phase-0/evidence/opspilot-audit-r1-r3-targeted-20260911.xml
```

结果：**104 passed，10 个既有 Pydantic 弃用警告，8.98 秒**。
使用临时文件、内存 ASGI 调用、模拟故障与测试数据库夹具；未调用真实云/SSH/K8s。
沙箱内运行在线程测试处停滞并被中断，同一命令经批准在沙箱外通过。

覆盖：可信代理边界、真实 FastAPI 400/422、分块响应不变、递归脱敏、超大/无效响应、
持久接收、故障重试、重启恢复、批次上限、消费者互斥、关闭排空、超时保留、
损坏文件隔离、删除操作者后的审计写入，以及应用生命周期接线。


全量回归命令：

```sh
APP_ENV=test .venv/bin/python -m pytest tests/ -q \
  --junitxml=../docs/security/phase-0/evidence/opspilot-audit-r1-r3-full-20260911.xml
```

结果：**647 passed，2 skipped，11 warnings，236.45 秒**。
两项跳过仍为 PostgreSQL 并发审批行锁测试和真实 Redis 重连测试。
本轮使用现有 Python 环境、SQLite/FakeRedis/临时目录；不替代真实 PostgreSQL、
WSS 或部署验收。Compose YAML 与审计卷映射校验、`git diff --check` 均通过。

## 后续修复记录（2026-09-11）

随后完成了 R4/R5 的代码闭环：管理员重置密码设置 `must_change_password`，普通认证依赖拒绝强制改密用户，
本人改密入口允许完成改密并清除标记；新增 Alembic `0004_user_must_change_password`。通知 Webhook
使用 DNS 校验时选中的固定 IP 建连，保留原主机名用于 Host/SNI，并禁用环境代理。用户权限相关测试
19 项通过。Provider 列表统计改为三次聚合查询，避免按厂商执行三次 COUNT；CMDB 安全测试 23 项通过。
生产迁移、真实外部连接和部署验收仍需单独执行。

同日后续补充：平台新增 `RequestIdMiddleware`，所有 HTTP 响应返回生成的 `X-Request-ID`，并将 ID
放入请求状态和上下文变量。该项为 P1-18 的基础能力，尚不等同于完整 Prometheus/OpenTelemetry
可观测性接入。

中间件随后增加请求完成日志（方法、路径、状态码、耗时和 request-id），作为平台自身可观测性的
基础日志信号；指标导出、依赖级追踪和生产告警仍待接入与验收。
