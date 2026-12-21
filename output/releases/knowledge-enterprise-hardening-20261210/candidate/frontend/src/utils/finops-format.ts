const CLOUD_LABELS: Record<string, string> = {
  aliyun: '阿里云', tencent: '腾讯云', huawei: '华为云', baidu: '百度智能云',
  volcengine: '火山引擎', jdcloud: '京东云', ucloud: 'UCloud', ctyun: '天翼云',
}

export function cloudLabel(value?: string | null) {
  if (!value) return '未知云厂商'
  return CLOUD_LABELS[value] || value
}

export function money(value: unknown, currency = 'CNY') {
  if (value == null || value === '' || !Number.isFinite(Number(value))) return '—'
  const amount = Number(value)
  const prefix = currency.toUpperCase() === 'CNY' ? '¥' : `${currency.toUpperCase()} `
  return `${prefix}${amount.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function percent(value: unknown) {
  return value == null || value === '' || !Number.isFinite(Number(value)) ? '—' : `${Number(value).toFixed(1)}%`
}

export function compactAmount(value: unknown, currency = 'CNY') {
  if (value == null || value === '' || !Number.isFinite(Number(value))) return '—'
  const amount = Number(value)
  const prefix = currency.toUpperCase() === 'CNY' ? '¥' : `${currency.toUpperCase()} `
  if (Math.abs(amount) >= 100000000) return `${prefix}${(amount / 100000000).toFixed(2)}亿`
  if (Math.abs(amount) >= 10000) return `${prefix}${(amount / 10000).toFixed(2)}万`
  return money(amount, currency)
}

export function observedTime(value?: string | null) {
  if (!value) return '等待数据'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}
