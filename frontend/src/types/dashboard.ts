export type DashboardTone = 'success' | 'warning' | 'danger' | 'neutral' | 'info'
export type HealthStatus = 'healthy' | 'degraded' | 'unavailable' | 'unconfigured' | 'unknown'
export type Freshness = 'fresh' | 'stale' | 'missing'

export interface DashboardRouteTarget {
  path: string
  query?: Record<string, string | number | undefined>
}

export interface DashboardOperationsSummary {
  observed_at: string
  window_hours: number
  alerts: { active: number; critical: number }
  cloud_sync: { failed: number }
  cloud_operations: { backlog: number; failed: number }
  automation: { failed: number }
  delivery: { failed: number; rollback: number }
  kubernetes: { configured: number; unhealthy: number; status?: HealthStatus; health_source?: string }
  monitoring: { configured: number; healthy: number; status?: HealthStatus; health_source?: string }
  governance?: {
    budget_warning_count: number
    cost_anomaly_count: number
    optimization_count: number
  }
}

export interface DashboardEvent {
  source_type: string
  source_id: number | string
  title: string
  summary?: string | null
  status: string
  severity?: string | null
  occurred_at?: string | null
  route?: string
  target?: DashboardRouteTarget
}

export interface DashboardActivityFeed {
  observed_at: string
  items: DashboardEvent[]
  next_cursor?: string | null
}

export interface DashboardService {
  key: string
  name: string
  status: HealthStatus
  detail: string
  observed_at?: string | null
  expires_at?: string | null
  latency_ms?: number | null
  source?: string | null
  freshness?: Freshness
  error?: string | null
  route?: string
  checks?: { key: string; label: string; status: string; detail: string; observed_at?: string | null }[]
}

export interface DashboardServiceHealth {
  observed_at: string
  source: string
  items: DashboardService[]
}

export interface DashboardGovernanceSummary {
  billing_cycle?: string | null
  observed_at: string
  source: string
  available: boolean
  budget_warning_count: number | null
  cost_anomaly_count: number | null
  optimization_count: number | null
  error?: string | null
}

export interface DashboardTopologyNode {
  id: string
  type: string
  label: string
  status: HealthStatus
  value?: number | null
  metric_label?: string | null
  metric_window?: string
  status_scope?: string
  route?: string
  freshness?: Freshness
}

export interface DashboardTopologyEdge {
  id: string
  source: string
  target: string
  type: string
  status: HealthStatus
  animated?: boolean
}

export interface DashboardTopology {
  observed_at: string
  source: string
  nodes: DashboardTopologyNode[]
  edges: DashboardTopologyEdge[]
}

export interface DashboardTrendPoint {
  bucket: string
  value: number
}

export interface DashboardTrendSeries {
  key: string
  label: string
  tone: DashboardTone
  points: DashboardTrendPoint[]
}

export interface DashboardSignalTrends {
  observed_at: string
  window_hours: number
  bucket_minutes: number
  series: DashboardTrendSeries[]
}

export interface DashboardMetricView {
  key: string
  label: string
  value: number | null
  display?: string
  context: string
  tone: DashboardTone
  icon: unknown
  target?: DashboardRouteTarget
}

export interface DashboardTaskActivity {
  observed_at:string
  expires_at:string
  window_start:string
  window_end:string
  completeness:'complete'|'partial'
  unclassified:number
  success:number
  failed:number
  partial?:number
  completed?:number
  success_rate:number|null
  series:DashboardTrendSeries[]
}
