# OpsPilot V4.0 多云产品目录 · Phase 2 开发交付

目录版本 `2026-11-19.r1`。七家中国站官方来源独立取数，合计 **1,493 个产品目录条目**、16 个统一分类和 **108 条初始资源类型映射**。各 JSON 记录源地址、UTC 采集时间和源响应 SHA-256。页面实际展示条目按厂商去重，并保留原始分类。官网未提供可独立核对的同口径全量分母，`official_total` 保留为空。产品与地区、API、英文名等元数据只在来源明确时填写。

| 厂商 | 官网页面提取条目 | 归并后产品 | 初始资源类型映射 | 数据集及来源 |
|---|---:|---:|---:|---|
| 阿里云 | 260 | 233 | 18 | [数据集](../../../backend/app/catalog_data/aliyun.json) · [产品列表](https://www.aliyun.com/product/list) · [OpenAPI 元数据](https://api.aliyun.com/openmeta) |
| 腾讯云 | 389 | 356 | 14 | [数据集](../../../backend/app/catalog_data/tencent.json) · [产品总览](https://cloud.tencent.com/product/) |
| 华为云 | 200 | 200 | 18 | [数据集](../../../backend/app/catalog_data/huawei.json) · [产品目录](https://www.huaweicloud.com/product/) |
| 火山引擎 | 141 | 141 | 15 | [数据集](../../../backend/app/catalog_data/volcengine.json) · [产品列表](https://www.volcengine.com/product/list) · [官方文档目录](https://docs.volcengine.com/docs?lang=zh) |
| 百度智能云 | 286 | 271 | 14 | [数据集](../../../backend/app/catalog_data/baidu.json) · [产品列表](https://cloud.baidu.com/products/index.html) · [产品文档](https://cloud.baidu.com/doc/index.html) |
| 京东云 | 225 | 225 | 15 | [数据集](../../../backend/app/catalog_data/jdcloud.json) · [产品总览](https://www.jdcloud.com/cn/productsoverview) · [产品文档](https://docs.jdcloud.com/cn/) |
| UCloud | 67 | 67 | 14 | [数据集](../../../backend/app/catalog_data/ucloud.json) · [公开产品导航](https://m.ucloud.cn/mobile/product/menu.html) |

映射中 **90 条专用查询、7 条跨服务补采、7 条待接入、4 条待验证**。同一通用查询可能被多个厂商产品家族引用，因此本表的映射数与 Phase 1 的厂商乘以 CMDB 标准类型矩阵使用各自口径。目录条目只表明公开收录。已收录且采集映射尚待验证的产品继续出现在目录里。各产品的完整资源类型树、部分 API 动作细节和地域范围将在后续逐产品核对。华为云公开列表在本轮两次读取间有变更，随交付提交最后一次成功抓取的 200 条快照。

## 数据库和 API

新增四张表，保存厂商目录版本、发布指针、版本内产品和资源类型定义。产品及发布指针各自受唯一约束。目录读取无需访问账号或 CMDB 资产表。已有账号和同步任务继续使用原有结构。 [迁移](../../../backend/alembic/versions/0011_cloud_product_catalog.py)

| 方法与地址 | 用途 |
|---|---|
| `GET /api/cloud-resource-center/product-catalog` | 按 `provider`、`category`、`keyword` 过滤，支持分页。返回 16 个分类及计数、资源类型数、采集配置覆盖和来源版本。 |
| `GET /api/cloud-resource-center/product-catalog/versions` | 查询当前发布版本、来源、采集日期与内容指纹。 |
| `GET /api/cloud-resource-center/product-catalog/{provider}/{product_code}` | 查询产品元数据及已记录的类型、API、适配器能力。 |
| `GET /api/cloud-resource-center/product-catalog/{provider}/{product_code}/discovery?account_id=…` | 依据现有账号访问权限读取指定账号的最新既有采集观察。账号缺少云端读取权限时返回「需要账号授权」，数量为空。查询失败及未观测的数量为空，已成功查询的空结果才返回 `0`。 |

目录读取沿用模块读权限。账号观察沿用现有账号接口的管理员权限边界，账号不匹配时返回 404。产品页可先取得目录详情，再独立读取有权查看的账号观察。新增观察接口使用现有最新快照，正式的运行历史、上次成功库存及地域拆分属于 Phase 3。 [API 实现](../../../backend/app/api/cloud_product_catalog.py)

## 初始化、增量和回退

从 `backend` 目录执行。验证和刷新可先在开发环境运行。数据库表创建、目录发布及生产更新按项目正式迁移流程执行。

```bash
# 验证随项目提交的七家快照
python -m scripts.cloud_product_catalog validate

# 在目标环境完成迁移后初始化目录数据
alembic upgrade 0011_cloud_product_catalog
python -m scripts.cloud_product_catalog import

# 拉取新的官方快照，使用已存在的目录作为编码基准
cp -a app/catalog_data /tmp/opspilot-catalog-review
python -m scripts.build_public_cloud_catalog /tmp/opspilot-catalog-captures \
  /tmp/opspilot-catalog-review 2026-11-19.r2 --fetch

# 导入供审查，查看新增、变更、移除的编码
python -m scripts.cloud_product_catalog --directory /tmp/opspilot-catalog-review import --stage-only

# 切换阿里云版本，使用先前版本号可回退
python -m scripts.cloud_product_catalog activate aliyun 2026-11-19.r2
python -m scripts.cloud_product_catalog activate aliyun 2026-11-19.r1
```

同名快照和重复资源类型在校验时被识别。同版本更改内容会被拒绝，相同目录内容重导不会生成新行或把活动版本切回旧版。新的增量版本保留前序数据，以发布指针回退。更新命令读取厂商公开端点，解析失败会保留已有快照。京东云使用官网总览，火山引擎使用官网产品页实际调用的匿名目录返回，二者均已成功读取。 [采集与标准化脚本](../../../backend/scripts/build_public_cloud_catalog.py) · [导入与回退命令](../../../backend/scripts/cloud_product_catalog.py)

## 验证和边界

- 在只有四张新增表的隔离数据库中初始化七家目录。验证了无账号、无资源表条件下的列表、分类、筛选、分页和详情。
- 验证模块读权限、管理员账号查询边界、等待同步、权限不足、API 异常、跨服务未发现、真实非零观测和成功零资源。验证同版本重导、差异、暂存、发布和回退。
- 运行新增测试及既有云适配器、地区、目录和同步测试，共 112 项通过。另验证 Alembic PostgreSQL 离线 SQL 只新增上述四张表及索引。

## 正式发布

正式后端发布版本为 `cloud-product-catalog-phase2-20261119`。已应用 `0011_cloud_product_catalog` 并初始化 7 家厂商的 1,493 个产品及 108 条资源类型映射。上线前通过 112 项隔离回归，校验了 PostgreSQL 备份目录与指纹。上线后验证 API 就绪、现有云资源接口与新目录接口的游客鉴权、正式 PostgreSQL 目录数和前端入口文件指纹。

产品目录页面于 2026-11-23 发布至正式站。登录后，在左侧「多云资源」下展开「产品目录」，入口位于「云资源概览」下方，需要云资源查看权限（`cloud_resource:view`）。产品详情展示已登记的资源类型，云账号权限不足时提示「需要账号授权」。正式前端的入口、筛选、权限和零资源展示已通过浏览器测试，账号与同步场景使用测试数据。

[前端发布记录](../../../output/releases/cloud-product-catalog-ui-20261119/release.json) · [浏览器验收记录](../../../output/releases/cloud-product-catalog-ui-20261119/production-browser.json)

[正式发布记录](../../../output/releases/cloud-product-catalog-phase2-20261119/release.json) · [备份验证记录](../../../output/releases/cloud-product-catalog-phase2-20261119/database-backup.json) · [API 回退脚本](../../../output/releases/cloud-product-catalog-phase2-20261119/release.py)
