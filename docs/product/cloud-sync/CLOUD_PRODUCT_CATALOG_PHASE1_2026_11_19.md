# OpsPilot V4.0 多云产品目录与资源发现 · Phase 1 源码审计

审计日期 2026-11-19。范围为阿里云、腾讯云、华为云、火山引擎、百度智能云、京东云、UCloud。依据当前源码、项目 Python 环境中的 SDK、2026-11-10 的既有盘点证据、七家厂商的公开官方入口以及隔离回归测试。天翼云目前也注册了适配器，原有接入继续保留，本期目录统计范围为指定的七家厂商。

## 1. 主要结论

1. 已有独立表 `cloud_resource_type_catalog`，用途是保存**账号粒度的最新采集记录**。它依靠账号同步写入，按 `(account_id, native_type)` 去重。未配置账号或尚未同步时缺少目录记录。普通角色查询时还经由有权查看的资产反推账号，零资产账号的类型记录也无法通过这条查询链展示。现有结构缺少厂商级公开产品目录、产品分类、版本及来源快照。 [数据模型](../../../backend/app/models/resource_type_catalog.py) · [查询与写入](../../../backend/app/services/resource_catalog_service.py)
2. 现有来源混用了统一 CMDB 类型、部分厂商支持的资源类型、SDK 服务模块，以及个别跨服务接口实际发现的原始类型。阿里云和腾讯云另有名为 `get_product_types` 的账单查询，返回最近账期出现的产品名称。以上来源分别适合资源实例、资源能力或费用维度，其中每一种都只覆盖公开产品目录的一部分。 [目录构造](../../../backend/app/services/providers/resource_catalog.py) · [跨服务清单](../../../backend/app/services/providers/native_inventory.py) · [阿里云账单查询](../../../backend/app/services/providers/aliyun.py#L300) · [腾讯云账单查询](../../../backend/app/services/providers/tencent.py#L356)
3. 七家厂商乘以现有 15 类 CMDB 资源，共 **105 组**。**94 组有专用查询实现，6 组仅可跨服务补采，5 组尚未接入**。这些数值是当前统一类型的代码覆盖基线。官方目录完整率、全量资源类型覆盖率及现网成功率目前缺少独立统计分母。 [逐类型覆盖矩阵 CSV](CLOUD_DISCOVERY_ADAPTER_MATRIX_2026_11_19.csv)
4. 目录可见性与云账号权限分开处理。云端拒绝读取时，页面先列出产品和已核实的资源类型，显示「需要账号授权」，实时数量为未知。用户有权查看的既有库存可继续列出，标注上次成功同步时间及当前授权状态。权限未知、失败、未采集、仅跨服务未发现与确定的零资源各自显示。
5. 本阶段交付审计报告和覆盖矩阵。源码校验及现有四组隔离回归 **109 项通过**。本轮仅用公开官方资料及模拟接口验证，真实账号下的地域、权限和采集效果沿用历史样本标注，安排在 Phase 5 重新验收。

## 2. 七家厂商官方目录来源

下表入口核验日期均为 2026-11-19。官网、开发者门户、地域资料各自记录来源和抓取时间。源页面提供更新时间时，另记录源更新时间。后续发布的目录版本由快照内容生成并留存完整来源。在 Phase 2 形成可审计的去重基准之前，官方产品总数和 OpsPilot 完整率显示为待核验。

| 厂商 | 产品范围主来源 | API / 资源类型辅助来源 | Phase 2 获取方式及边界 |
|---|---|---|---|
| 阿里云 | [所有产品](https://www.aliyun.com/product/list) | [OpenAPI 开放元数据](https://api.aliyun.com/openmeta) · [资源中心类型元数据](https://www.alibabacloud.com/help/en/resource-management/resource-center/developer-reference/api-resourcecenter-2022-12-01-listresourcetypes) | 公共产品页确定产品范围，开放元数据中的 `GetProductList` 和 API 版本补充服务编码与接口。区分中国站、国际站来源及别名。资源中心类型单独记录覆盖边界。 |
| 腾讯云 | [产品总览](https://cloud.tencent.com/product/) · [产品文档](https://cloud.tencent.com/document/product/) | [云 API 中心](https://cloud.tencent.com/document/api?lang=zh-cn) · [配置审计支持类型](https://cloud.tencent.com/document/product/1579/82680) | 官网与产品文档交叉补齐独立产品，API 中心补充接口版本，配置审计的支持清单单独建映射。现有实现调用配置审计 `ListDiscoveredResources`。 [接口定义](https://cloud.tencent.com/document/api/1579/113061) |
| 华为云 | [中国站全部产品](https://www.huaweicloud.com/product/) | [API Explorer](https://console.huaweicloud.com/apiexplorer/?region=cn-north-4) · [配置审计 ListProviders](https://support.huaweicloud.com/api-rms/rms_04_0102.html) | 按中国站公开产品合并推荐区、套餐和产品组重复。API Explorer 补接口，配置审计清单补可发现类型及其地域范围。 |
| 火山引擎 | [官网全部产品](https://www.volcengine.com/product/list) · [官方文档中心](https://docs.volcengine.com/docs?lang=zh) | [API Explorer 公开元数据说明](https://docs.volcengine.com/docs/volcano-engine-skills/volcengineapi?lang=zh) · [资源中心 ListResourceTypes](https://docs.volcengine.com/docs/resource-management/list-resource-types?lang=zh) | 官网列表为客户端渲染，采用可复核的渲染快照，和文档中心分类、API Explorer 服务与版本交叉验证。资源中心支持类型和开通状态单独记录。 [资源中心开通说明](https://docs.volcengine.com/docs/resource_management/ActivateResourceCenter?lang=zh) |
| 百度智能云 | [产品大全](https://cloud.baidu.com/products/index.html) · [产品文档索引](https://cloud.baidu.com/doc/index.html) | [官方 API 中心](https://cloud.baidu.com/doc/API/index.html) | 交叉核对官网分类、文档和 API，区分具有独立产品页的服务、AI 能力组件和解决方案，保留可审核的别名规则。 |
| 京东云 | [官方产品文档索引](https://docs.jdcloud.com/cn/) · [官网产品总览](https://www.jdcloud.com/cn/productsoverview) | [云主机产品与 API 索引示例](https://docs.jdcloud.com/cn/virtual-machines/product-overview) | 官网总览链接已从官网核实，本轮直接读取超时。以可访问官方分类文档和分产品 API 参考建立可追溯底稿，将官网总览对账列为 Phase 2 完整性校验项。 |
| UCloud | [官方产品导航](https://m.ucloud.cn/mobile/product/menu.html) · [官网](https://www.ucloud.cn/) | [官方 API 文档](https://docs.ucloud.cn/api) · [官方文档中心](https://docs.ucloud.cn/) | 产品导航为可读取的官方分类清单，逐产品对照站点和 API 文档。需核对同一服务下不同引擎与销售形态的编码、归并规则和地域支持。 |

采集以官方公开产品信息为起点。七家目录分别取源、独立归并和独立审核。可售套餐、规格 SKU、重复推荐链接及云市场第三方条目在版本基准中记录纳入或排除原因。SDK 模块、账单记录和已发现资产单独留作佐证。存在一个服务编码对应多个官方产品、一个产品对应多个 API 服务两种情况，编码设计须支持别名和关联，来源存在分歧时保留待核验原因。

## 3. 当前采集能力

下表每个「专用」表示代码存在相应产品查询。地域、服务开通、SDK 依赖、云账号可见范围和分页有效性需另外验证。「补采」表示已在跨服务实现中允许补入该标准类型，需匹配厂商的原始类型并取得实际结果。「待接入」表示当前没有对应的专用查询或可靠落库路径。

| CMDB 资源类型 | 阿里云 | 腾讯云 | 华为云 | 火山引擎 | 百度智能云 | 京东云 | UCloud |
|---|---|---|---|---|---|---|---|
| ECS 云主机 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| RDS 关系型数据库 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| REDIS 缓存 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| LB 负载均衡 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| EIP 弹性公网 IP | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| OSS 对象存储 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| VPC 私有网络 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| SECURITY_GROUP 安全组 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| K8S 托管容器集群 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 | 专用 |
| DISK 云盘 | 专用 | 专用 | 补采 | 补采 | 专用 | 专用 | 专用 |
| SNAPSHOT 快照 | 专用 | 专用 | 补采 | 补采 | 专用 | 专用 | 专用 |
| IMAGE 镜像 | 专用 | 专用 | 补采 | 补采 | 专用 | 专用 | 专用 |
| DNS 托管域 | 专用 | 专用 | 专用（公网域） | 专用 | 专用 | 专用 | 专用 |
| SUBNET 子网 / 交换机 | 待接入 | 待接入 | 专用 | 专用 | 专用 | 专用 | 专用 |
| DOMAIN 注册域名 | 专用 | 专用 | 专用 | 专用 | 待接入 | 待接入 | 待接入 |
| 专用查询数 | **14** | **14** | **12** | **12** | **14** | **14** | **14** |

`CLOUD_NATIVE` 是额外的跨服务入口，单独计量。阿里云 Resource Center 的 `ListResourceTypes` 和 `SearchResources`、腾讯云 Config 的 `ListDiscoveredResources`、华为云 Config/RMS 的 `ListProviders` 和资源清单、火山引擎资源中心的类型/搜索接口已有实现。百度、京东及 UCloud 的跨服务分支当前只报告未接入。阿里云交换机和腾讯云子网虽然已有原始类型别名，但通用补采对已有标准类型仅放行云盘、快照、镜像三类特殊情况。专用账单、指标、域名记录查询按各自用途计量。

可复核的源码入口：[标准类型与采集派发](../../../backend/app/services/providers/base.py#L438) · [跨服务类型映射及去重](../../../backend/app/services/providers/native_inventory.py#L9) · [注册域名与 DNS](../../../backend/app/services/providers/domain_inventory.py#L78) · [阿里云交换机 API](https://help.aliyun.com/zh/vpc/developer-reference/api-vpc-2016-04-28-describevswitches) · [腾讯云配置审计支持的子网类型](https://cloud.tencent.com/document/product/1579/82680)。

### 已有目录记录与库存证据

| 厂商 | 历史类型与服务记录 | 当时记录组成 | 2026-11-10 本地活跃库存 |
|---|---:|---|---:|
| 阿里云 | 273 | 15 统一类型记录 + 258 跨服务记录 | 47 |
| 腾讯云 | 275 | 15 统一类型记录 + 260 SDK 服务模块 | 7 |
| 华为云 | 257 | 15 统一类型记录 + 242 跨服务记录 | 35 |
| 火山引擎 | 254 | 15 统一类型记录 + 239 跨服务记录 | 3 |
| 百度智能云 | 63 | 15 统一类型记录 + 48 SDK 服务模块 | 22 |
| 京东云 | 146 | 15 统一类型记录 + 131 SDK 服务模块 | 22 |
| UCloud | — | 历史盘点未配置账号，当前本地 SDK 可枚举 57 个服务模块 | — |
| 合计 | 1268 | 90 统一类型记录 + 739 跨服务记录 + 439 SDK 服务模块 | 136 |

前三列从历史 CSV 重新汇总并与交付记录核对。库存数是旧快照，历史盘点确认其中 134 条为当时查询所得，另 2 条按原有规则保留。火山引擎当时的跨服务清单为未开通，另有专用接口权限不足，既有资产仍可见。当前本地 SDK 枚举结果为腾讯 260、百度 48、京东 131、UCloud 57，其余厂商没有该枚举分支。依赖版本分别为 `tencentcloud-sdk-python 3.0.1290`、`bce-python-sdk 0.9.72`、`jdcloud-sdk 1.6.328`、`ucloud-sdk-python3 0.11.103`。本表的数字使用各自的统计口径。 [历史盘点记录](CLOUD_INVENTORY_EXPANSION_2026_11_10.md) · [SDK 枚举代码](../../../backend/app/services/providers/resource_catalog.py#L12)

## 4. 同步链路、页面表现与兼容风险

| 位置 | 现状 | 需要处理的边界 |
|---|---|---|
| 账号、鉴权和调度 | `POST /api/accounts/{account_id}/sync` 创建账号级持久任务。后台和调度队列认领任务，调度按账号轮询。账号凭据、厂商配置覆盖和授权沿用当前工厂。 | 复用账号和权限入口。记录账号下产品、资源类型、地域的子任务范围，单产品或单地域新增独立范围。现有账号级入口仍可全量发现。 [账号 API](../../../backend/app/api/accounts.py#L121) · [同步服务](../../../backend/app/services/sync_service.py#L477) · [定时调度](../../../backend/app/tasks/scheduler.py#L90) |
| 地域、分页、重试 | 地域由厂商适配器或公开地域源发现，部分厂商范围受账号限制。按类型并发扫描地域，上限 8。各查询自行处理页码、偏移量、Marker 或 Token。已有重复游标保护及部分有限重试。 | 统一分页检查和按厂商、账号、接口的限流与重试。分别保存官方支持地域、账号实际可见地域及此次已成功查询的地域。部分接口的 SDK 默认分页行为需逐产品复核。 [并发地域扫描](../../../backend/app/services/providers/base.py#L260) · [跨服务分页](../../../backend/app/services/providers/native_inventory.py#L30) · [重试实现](../../../backend/app/services/sync_service.py#L53) |
| 采集记录粒度 | 任务汇总按账号记录，错误和各类型扫描数主要放在文本说明中。类型目录每账号每类型只保留最新快照，缺失记录会重置为未查询并刷新观察时间。 | 分开保存运行尝试、最新成功观测及结果范围。按类型和地域保存页数、资源数量、总量或完成证据、厂商错误码、请求 ID 和失败阶段。同步失败后仍能查到上次成功记录。 [同步任务模型](../../../backend/app/models/sync_task.py) · [类型快照写入](../../../backend/app/services/resource_catalog_service.py#L9) |
| 空值与权限状态 | 专用成功的空结果记为 `empty`。跨服务未发现记为 `not_observed`，当前部分记录带数值 0。专用错误通常经文本归类，账号欠权限、未开通或地域能力不足可能落入不同状态。界面有文字区分，但失败时分页总数也会重置为 0。 | 产品目录、适配能力和实时运行状态用独立字段，零仅在确认目标范围完整且查询成功后显示。权限不足等情形显示未知，保留独立的错误提示和原始状态证据。 [状态构造](../../../backend/app/services/providers/resource_catalog.py#L22) · [跨服务结果语义](../../../backend/app/services/providers/native_inventory.py#L132) · [目录抽屉](../../../frontend/src/components/cloud/ResourceTypeCatalog.vue) |
| CMDB 去重和缺失判定 | CMDB 以 `(account_id, resource_type, instance_id)` 唯一，批量 upsert 保留关联 ID。专用数据优先，失败或范围不完整的统一类型不会因本轮未见而直接标缺失。原生扩展代码使用厂商原始类型生成，现有逐类型缺失扫描遍历统一枚举。 | 先验证厂商对象 ID 的地域及项目唯一性。使用厂商资源 ID 或规范化 URN 关联旧资产，保留原有 CMDB 主键。仅对查询成功且覆盖完整的账号、类型、地域范围标记缺失。扩展类型需要同样可审计的范围策略。 [资源唯一键](../../../backend/app/models/cloud_resource.py#L32) · [现有缺失判定](../../../backend/app/services/sync_service.py#L255) |
| UI、统计与访问范围 | 当前入口是资源列表的「资源类型目录」抽屉，经 `GET /api/resources/type-catalog` 查询账号类型。概览按活跃库存统计资源分布。管理员可直接看已采集账号快照，普通角色的快照权限从所授资产反查账号，且全账号数量被隐藏。 | 新增厂商级产品目录读取与权限内的账号观测展示。导航从独立产品 API 取数据，原抽屉继续服务现有资源列表。真实库存查询和账号统计继续应用资源、账号及对象范围权限。 [现有 API](../../../backend/app/api/resources.py#L79) · [概览库存统计](../../../backend/app/services/cloud_resource_center_service.py#L382) · [资源授权](../../../backend/app/services/rbac_service.py#L393) |

华为云跨服务分支当前会先列出 IAM 账号域，再校验域数，最后才读取已有 `domain_id` 配置。遇到多域场景时会在应用配置前退出，列入 Phase 3 边界回归。 [源码](../../../backend/app/services/providers/native_inventory.py#L72)

## 5. Phase 2 设计与验收边界

### 5.1 目录数据模型与读取接口

| 建议对象 | 关键字段与约束 |
|---|---|
| 目录来源快照 | `provider, locale, source_kind, source_url, fetched_at, source_updated_at, content_sha256, parser_version, review_state`。按厂商、来源和内容指纹幂等，同内容可另登记检查时间。权威入口抓取或解析失败时继续提供上一已核验版本。 |
| 目录版本 | `provider, catalog_version, source_snapshot_ids, created_at, published_at`，保留版本差异和可恢复的有效版本指针。每家可独立更新，聚合页面展示各厂商版本及时间。 |
| 产品及别名 | 主键 `(provider, product_code)`，保存厂商官方编码、稳定本地键、中文名、英文名、一级分类、原厂分类、产品描述、官方产品页、API 文档、地域证据、状态、目录版本及更新时间。别名记录原厂编码与前一版本名称。无法核实的英文名、地域及 API 地址明确为空并留来源状态。 |
| 产品资源类型定义 | 主键 `(provider, product_code, resource_type_code)`。保留厂商原始类型、名称、`api_service`、`api_version`、列表及详情操作、分页协议、地域或全局范围、权限要求、标准类型映射、字段标准化规则及证据。缺少已核实的 API 或映射时记录待核验。 |
| 采集器能力与运行结果 | 能力以稳定采集器键绑定厂商、产品、类型、实现版本。执行结果关联账号、产品、类型、地域、任务与尝试，记录范围、数量、错误码、请求 ID、完成时间和上次成功结果。能力存在、账号授权、当次成功分别存储。 |
| 与 CMDB 的连接 | `cloud_resources` 延续库存和对象访问职责，通过已验证的产品类型映射关联。官方产品、已知类型和版本读取仅查询目录表。库存数量和明细由独立授权接口查询，并在产品详情拼装。 |

建议产品列表、分类及元数据统计使用 `GET /api/cloud-resource-center/product-catalog` 及分类端点，按供应商、分类、搜索与版本分页。产品详情使用 `GET /api/cloud-resource-center/product-catalog/{provider}/{product_code}`。账号、实际库存、最近运行、重试走独立授权查询或任务入口。Phase 2 可先返回已核实的现有采集器能力，这一步只接入元数据及能力注册，沿用原资源同步。新增迁移采用增量建表，目录和版本切换可独立回退。

统一分类采用 16 个稳定编码 `compute`、`container`、`network`、`storage`、`database`、`middleware`、`security`、`observability`、`cdn_edge`、`big_data`、`ai`、`developer_tools`、`iot`、`domain_web`、`media`、`enterprise_other`。每个产品有一个主分类和可选标签。源分类及交叉映射保留来源。厂商在某分类没有公开记录时，该厂商该分类可为零，整站分类定义稳定。

### 5.2 一对多映射示例

以下阿里云 ECS 样例以 API 服务 `Ecs`、版本 `2014-05-26` 核对列表操作。分页方式、详情接口和 RAM 权限在 Phase 2 按动作官方文档落表。产品关系以 API 归属和产品证据审核，通用类型编码保持 CMDB 兼容。

| ECS 资源类型 | 官方列表操作 | 当前源码覆盖 |
|---|---|---|
| 实例 | `DescribeInstances` | 专用。详情操作可用 `DescribeInstanceAttribute` |
| 云盘 | `DescribeDisks` | 专用 |
| 快照 | `DescribeSnapshots` | 专用 |
| 安全组 | `DescribeSecurityGroups` | 专用 |
| 弹性网卡 | `DescribeNetworkInterfaces` | 当前已有跨服务盘点证据，专用查询待建 |
| 镜像 | `DescribeImages` | 专用 |
| 密钥对 | `DescribeKeyPairs` | 专用查询待建，库存可见性待核验 |
| 自动快照策略 | `DescribeAutoSnapshotPolicyEx` | 专用查询待建，库存可见性待核验 |

[阿里云 ECS API 概览](https://help.aliyun.com/zh/ecs/developer-reference/api-ecs-2014-05-26-overview) · [ECS RAM 授权索引](https://help.aliyun.com/en/ecs/developer-reference/api-ecs-2014-05-26-ram)

### 5.3 权限不足、零库存和异常显示

| 条件 | 产品和已核实的资源类型 | 实际资源及提示 |
|---|---|---|
| 已接入且成功获得资源 | 照常展示，支持查看权限范围内的结果 | 显示已确认数量、范围与时间 |
| 成功完整查询且返回空 | 照常展示 | 显示 `0` 和「采集成功，0 资源」 |
| 云账号缺少产品读取权限 | 照常展示 | 显示「需要账号授权」。数量为未知，如有当前用户可见的历史库存显示为历史结果和上次成功时间 |
| 尚未接入采集 | 照常展示 | 显示「暂未接入采集」，实际数量未知 |
| 官方证据确认地域不支持 | 照常展示 | 该地域显示「当前地域不支持」，数量为未知 |
| API 调用失败或部分范围失败 | 照常展示 | 提示失败或部分成功，可单独呈现已确认区域与历史库存 |
| 尚未同步或同步进行中 | 照常展示 | 显示「等待同步」或「采集中」，按现有授权展示历史结果 |
| 当前环境无云账号 | 照常展示 | 显示「暂无配置云账号」，账号范围和实例数量均为空 |

授权提示按选定账号、资源类型和地域展示。用户有账号管理权限时显示该账号的授权说明入口及厂商所需的读取权限。目录可见范围继续走平台登录和模块读取权限，用户的既有 CMDB 对象授权继续决定真实实例和历史结果能否呈现。

### 5.4 覆盖率统计口径

| 指标 | 建议口径 |
|---|---|
| 产品目录完整率 | 已验证纳入的官方公开产品键数 ÷ 对应厂商、站点与版本中已审核去重的官方产品总数。分母未完成核验时显示待核验，支持与官方快照对账。 |
| 资源类型覆盖率 | 已验证映射的厂商产品与资源类型数 ÷ 已列全的官方资源类型基准；缺少完整官方清单的产品保留证据范围和待核验标识。 |
| 资源采集适配器覆盖率 | 已注册且通过测试的采集器所覆盖的产品资源类型 ÷ 已核实可发现的资源类型。专用和跨服务覆盖分别出数，产品的「已支持采集」定义为至少一个类型有已启用的采集器。 |
| 云账号采集覆盖率 | 已取得有效观测的可采账号数 ÷ 统计范围内可采配置账号数；另呈现权限、未启用和无账号的基数。 |
| 地域采集覆盖率 | 已成功查询的 `账号 × 资源类型 × 地域` 范围数 ÷ 计划内的可采范围数。全局产品单独计量。 |
| 资源发现成功率 | 统计窗口内完整成功的范围尝试数 ÷ 已结束的实际查询尝试数。成功零计入成功，权限不足、调用失败及部分成功独立出数。 |
| 采集异常数量 | 按同一窗口与范围维度统计权限、未开通、限流、调用失败、分页中断等终态。排队、运行中和未接入另列。 |

## 6. 实施顺序与测试证据

1. **Phase 2 目录优先。** 建立七个来源快照和按厂商版本管理的导入、更新、差异、重复检测与核对机制。交付七家独立产品数据集、分类编码映射、已核实的资源类型及最低可用读取 API。验收以空数据库、零资源、无账号和未同步账号为主，检查同版本重复导入、缺页、上游格式变化、来源不可读、显式停售与版本回退。
2. **Phase 3 建设发现覆盖。** 首批补齐明确存在厂商专用 API 的缺口，再按各厂商的产品重要性扩展中间件、安全、可观测、边缘、大数据和 AI 等资源。按账号、产品、类型、地域注册读取链路，协调旧全量与新范围任务。接入统一分页、限流、重试和结果记录，记录已覆盖产品族和未覆盖原因。
3. **Phase 4 建设目录页面。** 接入产品、分类、类型和覆盖率 API、详情与状态展示，独立叠加权限内库存和同步日志。复用现有列表组件和暗色主题。历史数据和授权提示按上文规则验收。
4. **Phase 5 验收。** 使用各授权范围的现有账号验证有资源、真零、权限不足、服务未开通、限流或 API 异常、多地域和分页恢复。未配置实际账号的厂商用官方样本及模拟接口覆盖，单列缺少真实验收的厂商。验证同一资产跨来源只入库一次、局部失败不误判全量缺失，以及既有 CMDB 和全账号同步照常工作。

本次通过 4 组已有隔离测试，共 **109 项通过**。运行采用临时 SQLite 和模拟接口，覆盖目录与库存独立持久化、权限错误的未知数量、重复分页标记、地域和历史记录保护、幂等任务、现有 API 鉴权。已通过项目资源保护脚本执行，耗时约 17 秒。测试输出包含既有 Pydantic 配置弃用提示。 [扩展库存测试](../../../backend/tests/test_extended_cloud_inventory.py) · [云厂商适配器测试](../../../backend/tests/test_cloud_providers.py) · [地域与同步范围测试](../../../backend/tests/test_cloud_sync_scope.py) · [同步安全测试](../../../backend/tests/test_cmdb_sync_safety.py)
