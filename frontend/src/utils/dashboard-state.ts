import type { DashboardService, HealthStatus } from '@/types/dashboard'

export function isDashboardFresh(observedAt: string | null | undefined, now: number) {
  const observed = Date.parse(observedAt || '')
  return Number.isFinite(observed) && now - observed >= -30000 && now - observed < 180000
}

export function serviceSnapshotStatus(service: DashboardService, now: number, failed = false): HealthStatus | 'stale' {
  if (failed) return 'unknown'
  const expires = Date.parse(service.expires_at || '')
  if (service.freshness === 'stale' || (Number.isFinite(expires) && expires <= now)) return 'stale'
  if (service.freshness !== 'fresh' || !Number.isFinite(expires)) return 'unknown'
  return service.status
}
