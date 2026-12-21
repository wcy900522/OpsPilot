import type { DashboardTrendSeries } from '@/types/dashboard'

export function alignSamples(series: DashboardTrendSeries[]) {
  const times = new Set<number>()
  const samples = series.map(item => {
    const column = new Map<number, number | null>()
    for (const {bucket, value} of item.points) {
      const time = Date.parse(bucket)
      if (!Number.isFinite(time)) continue
      times.add(time)
      column.set(time, column.has(time) || !Number.isFinite(value) ? null : value)
    }
    return column
  })
  return Array.from(times).sort((a,b) => a-b).map(time => ({
    bucket: new Date(time).toISOString(), values: samples.map(column => column.get(time) ?? null),
  }))
}
