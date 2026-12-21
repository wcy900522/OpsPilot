/**
 * Small display helpers shared across views.
 *
 * Backend timestamps are ISO-8601 (UTC, no tz suffix from Pydantic). We render
 * them in the browser's local time. Avoid `new Date()` for "now" here — these
 * are pure formatters of given values.
 */

function pad(n) {
  return String(n).padStart(2, '0')
}

/** ISO string -> "YYYY-MM-DD HH:mm:ss" in local time. Returns "-" if falsy. */
export function formatTime(value) {
  if (!value) return '-'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return (
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
    `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  )
}

/** ISO string -> "YYYY-MM-DD". */
export function formatDate(value) {
  if (!value) return '-'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** Human-readable elapsed duration between two ISO timestamps. */
export function formatDuration(start, end) {
  if (!start || !end) return '-'
  const ms = new Date(end).getTime() - new Date(start).getTime()
  if (Number.isNaN(ms) || ms < 0) return '-'
  const sec = Math.round(ms / 1000)
  if (sec < 60) return `${sec}秒`
  const min = Math.floor(sec / 60)
  const rem = sec % 60
  return rem ? `${min}分${rem}秒` : `${min}分`
}
