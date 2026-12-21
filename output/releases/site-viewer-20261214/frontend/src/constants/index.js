/**
 * UI vocabulary mirroring the backend enums (app/models/enums.py).
 *
 * The resources `/filters` endpoint returns authoritative value/label lists for
 * cloud types, resource types, statuses and regions, so dropdowns should prefer
 * those. The maps here drive static rendering (tag colors, fallback labels)
 * where a round-trip would be wasteful.
 */

export const DASHBOARD_TITLE = '平台运营总览'

// ---- Cloud vendors --------------------------------------------------------- #
export const CLOUD_LABELS = {
  aliyun: '阿里云',
  tencent: '腾讯云',
  volcengine: '火山引擎',
  huawei: '华为云',
  ctyun: '天翼云',
  baidu: '百度智能云',
  jdcloud: '京东云',
  ucloud: 'UCloud',
}

export const CLOUD_TAG_TYPE = {
  aliyun: 'warning', // Aliyun orange-ish
  tencent: 'primary', // Tencent blue
  volcengine: 'danger',
  huawei: 'danger',
  ctyun: 'primary',
  baidu: 'primary',
  jdcloud: 'danger',
  ucloud: 'success',
}

// ---- Resource types -------------------------------------------------------- #
export const RESOURCE_TYPE_LABELS = {
  ECS: '云服务器',
  RDS: '关系型数据库',
  REDIS: 'Redis 缓存',
  LB: '负载均衡',
  EIP: '弹性公网IP',
  OSS: '对象存储',
  VPC: '专有网络',
  SECURITY_GROUP: '安全组',
  K8S: '容器集群',
  SUBNET: '子网',
  DNS: 'DNS 托管域名',
  DOMAIN: '注册域名',
}

// ---- Resource lifecycle status -------------------------------------------- #
export const RESOURCE_STATUS_LABELS = {
  Running: '运行中',
  Stopped: '已停止',
  Available: '可用',
  Unknown: '未知',
  Unreported: '未提供状态',
  Normal: '正常',
  Expired: '已过期',
  RenewalDue: '急需续费',
  RedemptionDue: '急需赎回',
}

export const RESOURCE_STATUS_TAG_TYPE = {
  Running: 'success',
  Available: 'success',
  Stopped: 'info',
  Unknown: 'info',
  Unreported: 'info',
  Normal: 'success',
  Expired: 'warning',
  RenewalDue: 'warning',
  RedemptionDue: 'danger',
}

// ---- Cloud account status -------------------------------------------------- #
export const ACCOUNT_STATUS_LABELS = {
  active: '正常',
  invalid: '凭据失效',
  unknown: '未检测',
}

export const ACCOUNT_STATUS_TAG_TYPE = {
  active: 'success',
  invalid: 'danger',
  unknown: 'info',
}

// ---- Sync task status / trigger ------------------------------------------- #
export const SYNC_STATUS_LABELS = {
  queued: '排队中',
  running: '同步中',
  success: '成功',
  partial: '部分成功',
  failed: '失败',
}

export const SYNC_STATUS_TAG_TYPE = {
  queued: 'info',
  running: 'warning',
  success: 'success',
  partial: 'warning',
  failed: 'danger',
}

export const SYNC_TRIGGER_LABELS = {
  manual: '手动',
  auto: '自动',
}

// 图表色板 - 企业级配色
export const CHART_COLORS = [
  '#42d4ff',
  '#45d6a1',
  '#b8ee68',
  '#ffc45c',
  '#ff5e78',
  '#9e8cff',
  '#5f8fff',
  '#e47fc8',
  '#56c7b7',
  '#e58d63',
]

/**
 * 企业级深色主题 - ECharts配置
 */
export const chartTheme = {
  backgroundColor: 'transparent',
  textStyle: { color: '#aab4c3' },
  tooltipStyle: {
    backgroundColor: '#101620',
    borderColor: 'rgba(202, 216, 236, 0.16)',
    textStyle: { color: '#f3f6fa' },
  },
  axisLine: { lineStyle: { color: 'rgba(202, 216, 236, 0.13)' } },
  axisLabel: { color: '#707b8c' },
  splitLine: { lineStyle: { color: 'rgba(202, 216, 236, 0.08)' } },
}

// Convenience helpers with graceful fallback to the raw value.
export const cloudLabel = (v) => CLOUD_LABELS[String(v || '').toLowerCase()] || v || '-'
export const resourceTypeLabel = (v) => RESOURCE_TYPE_LABELS[String(v || '').toUpperCase()] || v || '-'
export const resourceStatusLabel = (v) => RESOURCE_STATUS_LABELS[v] || v || '未知'
export const accountStatusLabel = (v) => ACCOUNT_STATUS_LABELS[v] || v || '未知'
export const syncStatusLabel = (v) => SYNC_STATUS_LABELS[v] || v || v
export const syncTriggerLabel = (v) => SYNC_TRIGGER_LABELS[v] || v || v
