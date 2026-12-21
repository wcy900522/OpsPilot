# 云资源盘点、服务类型目录及域名采集

2026-11-10 已发布 `cloud-inventory-20261110`，当前配置的 6 个云账号均执行了一轮同步。所有云端调用均为查询；未开通服务未被自动启用，也未变更云端资源或凭据。

## 交付结果

| 云厂商 | 同步状态 | 本次采集确认 | 本地活跃库存 | 类型与服务目录记录 |
| --- | --- | ---: | ---: | ---: |
| 阿里云 | 成功 | 46 | 47 | 273 |
| 腾讯云 | 成功 | 7 | 7 | 275 |
| 火山引擎 | 部分成功 | 3 | 3 | 254 |
| 华为云 | 成功 | 34 | 35 | 257 |
| 百度智能云 | 成功 | 22 | 22 | 63 |
| 京东云 | 成功 | 22 | 22 | 146 |
| 合计 | 5 成功、1 部分成功 | 134 | 136 | 1268 |

本次新增 41 条真实资产：31 条扩展资源及 10 条域名相关记录。扩展资源包括路由表、网卡、Model Studio 工作空间、SSL 证书、RAM 角色与用户、安全产品实例。

获取到 5 个不同的域名，均位于阿里云账号；分别记录 5 条注册域名信息和 5 条 DNS 托管信息。这是两类资产视角，对应 5 个域名，不能解释为 10 个不同域名。导出的注册信息包含注册时间、到期时间和 DNS 服务器。

本地活跃库存另外保留 2 条本轮未确认记录：1 条区域为 `local` 的本地登记 ECS，1 条华为云 `cn-south-4` 历史安全组。CSV 中已标注本次确认状态。库存总记录从 113 增为 154，历史记录没有被删除；云端成功查询确认缺失的旧资源继续采用原有 missing 状态管理。

## 类型目录与资产的区别

新增独立表 `cloud_resource_type_catalog`，按云账号保存类型定义、厂商原始类型、采集状态、可见数量、来源、说明和采集时间。没有为零资源服务制造占位资产。

- 共 1268 条账号维度的类型/服务定义，涉及 720 个可用于筛选的统一或厂商资源类型代码。
- 类型目录包含零资源、未开通、权限不足、未扫描及尚未接入类型。
- 439 条记录来自当前安装的官方 SDK 服务目录，状态为尚未接入。这些目录记录不代表已执行资源查询，也不代表当前 AK 有相应权限，不计作实际资产。
- 专用接口返回空列表与未执行查询分开记录。跨服务清单返回的零条结果标为“本次未发现”，不能据此推断服务是否开通或授权是否完整。

在“云资源 → 全部云资源”点击“资源类型目录”，可按服务名称、原始类型、厂商和采集状态查询；已接入类型可跳转到对应账号和资源类型。新增“云资源 → 网络与安全 → 注册域名”，与原 DNS 托管域名入口分开。

## 采集范围和现存限制

保留原专用采集器，并接入阿里云 Resource Center、腾讯云 Config、华为云 RMS、火山引擎 Resource Center 的跨服务资源清单。全局域名查询独立于具体区域；扩展资源保留原始类型与查询来源。已由专用接口采集的类型采用统一映射，避免重复导入域名等资源。全局 DNS/域名不因区域目录变化被误标为缺失；权限失败保留历史库存。

火山引擎 Resource Center 返回 `ServiceNotEnabled`，239 条类型目录仍予保留；该账号的部分 RDS 查询同时返回 `AccountPrivilegeInsufficient`。只读尝试标签资源清单也返回零条，未将其认定为完整空库存。其余已接入专用接口继续采集，任务如实标为部分成功。

百度、京东的注册域名列表接口当前仍未接入，类型保留并显示未扫描；其 DNS 托管列表已查询。本次新增阿里云、腾讯云、华为云、火山引擎的注册域名采集，以及此前缺失的公共 DNS 托管查询。UCloud、天翼云当前未配置账号，未虚构扫描结果。

本次是现有权限与已接入接口范围内的盘点及目录扩展，不能将所有目录项解释为已完整采集的云服务。原有厂商区域发现策略保持不变，跨服务清单及全局域名结果用于补充其覆盖范围。

## 下载清单

- `output/releases/cloud-inventory-20261110/exports/resources.csv`：136 条活跃库存，134 条本次确认、2 条历史保留。
- `output/releases/cloud-inventory-20261110/exports/resource-types.csv`：1268 条类型与服务目录记录。
- `output/releases/cloud-inventory-20261110/exports/domains.csv`：10 条注册/DNS 视角记录，对应 5 个域名。

CSV 均为 UTF-8 BOM，便于在 Excel 中打开。目录的未知数量保留为空，与确实返回零条的结果区分。

## 验证

- 109 项后端回归测试通过，涵盖分页、重复分页标记、权限失败、类型去重、全球 DNS、历史库存保护、目录访问控制、凭据日志脱敏和目录持久化。
- 28 项隔离 API 浏览器验收通过，使用只读盘点结果生成正常数据，覆盖域名分型、目录零值、未开通/未接入状态、账号筛选跳转、错误状态以及 1440/980/390px。
- 发布后 5 项 HTTP 校验和 277 个静态资源指纹校验通过；9 项真实入口浏览器检查通过，无脚本异常或资源失败。正式浏览器检查验证入口及登录守卫，不冒充真实用户登录。
- API 就绪正常，API 与调度服务均为 active；数据库迁移版本为 `0009_resource_type_catalog`。

证据：`output/diagnostics/cloud-inventory-20261110/final-tests.log`、`resync-results.json`；`output/playwright/cloud-inventory-20261110/inventory-check.json`；`output/releases/cloud-inventory-20261110/inventory-verification.json`、`release.json`。

## 发布与回退

新增迁移仅创建类型目录表及索引，原有资产表结构不变。发布前保存库存、区域、旧代码、前端目录及指纹，备份目录为 `/work/my_cmdb/backups/cloud-inventory-20261110/`。

回退脚本 `output/releases/cloud-inventory-20261110/rollback.py` 校验当前版本后恢复旧代码及入口、重启服务；保留新增库存、审计数据、目录表和迁移版本，不删除采集结果。脚本已通过语法检查，未实际执行回退。

## 官方接口范围参考

- [阿里云 SearchResources：查询当前账号有权限访问且资源中心支持的资源](https://www.alibabacloud.com/help/en/resource-management/resource-center/developer-reference/api-resourcecenter-2022-12-01-searchresources)
- [阿里云 ListResourceTypes：支持类型的元数据](https://www.alibabacloud.com/help/en/resource-management/resource-center/developer-reference/api-resourcecenter-2022-12-01-listresourcetypes)
- [华为云 ListProviders：支持的服务、类型及区域](https://support.huaweicloud.com/api-rms/rms_04_0102.html)
- [华为云注册域名列表](https://support.huaweicloud.com/api-domain/domain_api_40033.html)
- [腾讯云注册域名列表](https://cloud.tencent.com.cn/document/api/242/48941)
- [火山引擎注册域名列表](https://docs.volcengine.com/docs/domain-name-service/get-a-list-of-domain-names?lang=zh)
