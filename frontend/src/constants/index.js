/**
 * UI vocabulary mirroring the backend enums (app/models/enums.py).
 *
 * The resources `/filters` endpoint returns authoritative value/label lists for
 * cloud types, resource types, statuses and regions, so dropdowns should prefer
 * those. The maps here drive static rendering (tag colors, fallback labels)
 * where a round-trip would be wasteful.
 */

// ---- Cloud vendors --------------------------------------------------------- #
export const CLOUD_LABELS = {
  aliyun: '阿里云',
  tencent: '腾讯云',
}

export const CLOUD_TAG_TYPE = {
  aliyun: 'warning', // Aliyun orange-ish
  tencent: 'primary', // Tencent blue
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
}

// ---- Resource lifecycle status -------------------------------------------- #
export const RESOURCE_STATUS_LABELS = {
  Running: '运行中',
  Stopped: '已停止',
  Available: '可用',
  Unknown: '未知',
}

export const RESOURCE_STATUS_TAG_TYPE = {
  Running: 'success',
  Available: 'success',
  Stopped: 'info',
  Unknown: 'info',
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
  running: '同步中',
  success: '成功',
  partial: '部分成功',
  failed: '失败',
}

export const SYNC_STATUS_TAG_TYPE = {
  running: 'warning',
  success: 'success',
  partial: 'warning',
  failed: 'danger',
}

export const SYNC_TRIGGER_LABELS = {
  manual: '手动',
  auto: '自动',
}

// Neon palette shared by the dashboard ECharts widgets (tech dark theme).
export const CHART_COLORS = [
  '#00d4ff', '#2f7bff', '#7c5cff', '#21d4a8', '#ffb02e',
  '#ff5c8a', '#36e2e2', '#5b8cff', '#b06cff', '#ffd166',
]

/**
 * Shared dark/tech defaults for ECharts options. Spread into an option to get
 * consistent transparent bg, glassy tooltip, muted axes and faint grid lines
 * without repeating the same block in every chart computed().
 */
export const chartTheme = {
  backgroundColor: 'transparent',
  textStyle: { color: '#c2d0e8' },
  tooltipStyle: {
    backgroundColor: 'rgba(17,23,38,0.92)',
    borderColor: 'rgba(0,212,255,0.4)',
    textStyle: { color: '#eaf2ff' },
  },
  axisLine: { lineStyle: { color: 'rgba(120,160,255,0.25)' } },
  axisLabel: { color: '#7d8db0' },
  splitLine: { lineStyle: { color: 'rgba(120,160,255,0.10)' } },
}

// Convenience helpers with graceful fallback to the raw value.
export const cloudLabel = (v) => CLOUD_LABELS[v] || v || '-'
export const resourceTypeLabel = (v) => RESOURCE_TYPE_LABELS[v] || v || '-'
export const resourceStatusLabel = (v) => RESOURCE_STATUS_LABELS[v] || v || '未知'
export const accountStatusLabel = (v) => ACCOUNT_STATUS_LABELS[v] || v || '未知'
export const syncStatusLabel = (v) => SYNC_STATUS_LABELS[v] || v || v
export const syncTriggerLabel = (v) => SYNC_TRIGGER_LABELS[v] || v || v
