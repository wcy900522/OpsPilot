export type FinOpsTone = 'primary' | 'success' | 'warning' | 'danger' | 'neutral'

export interface FinOpsMetricView {
  label: string
  value: string
  hint: string
  tone?: FinOpsTone
  featured?: boolean
}

export interface FinOpsCostItem {
  amount: number
  [key: string]: unknown
}

export interface FinOpsCloudCost extends FinOpsCostItem {
  cloud_type: string
  share?: number
}

export interface FinOpsEnvironmentCost extends FinOpsCostItem {
  environment: string
  share: number
}

export interface FinOpsBusinessCost extends FinOpsCostItem {
  business_system_id: number
  business_system: string
  department?: string | null
  cost_center_code?: string | null
}

export interface FinOpsBudgetAlert {
  budget_id: number
  scope_name: string
  budget: number
  actual: number
  ratio: number
  status: 'normal' | 'warning' | 'exceeded'
}

export interface FinOpsExecutiveSummary {
  billing_cycle: string
  total: number
  allocated: number
  unallocated: number
  allocation_coverage: number
  resource_billed: number
  resource_line_count: number
  month_end_forecast: number
  forecast_basis_days: number
  budget_total: number
  budget_variance: number
  month_over_month: number
  previous_cycle: string
  previous_total: number
  estimated_saving: number
  verified_saving: number
  overdue_recommendation_count: number
  recommendation_progress: number
  budget_warning_count: number
  budget_alerts: FinOpsBudgetAlert[]
  cost_anomalies: Array<Record<string, unknown>>
  recommendations: Record<string, number>
  by_cloud: FinOpsCloudCost[]
  by_environment: FinOpsEnvironmentCost[]
  top_business_systems: FinOpsBusinessCost[]
  active_resource_count: number
  bound_resource_count: number
  unbound_resource_count: number
  observed_at?: string
}

export interface CostTrendPoint {
  bucket: string
  amount: number
}

export interface CostAnalyticsSummary {
  total: number
  currency: string
  period: { start: string; end: string; granularity: 'day' | 'month' | 'quarter' | 'year' }
  trend: CostTrendPoint[]
  by_cloud: FinOpsCloudCost[]
  by_product: Array<{ product_name: string; amount: number; share?: number }>
  data_quality: {
    source_line_count: number
    included_line_count: number
    undated_line_count: number
    missing_basis_line_count: number
    fallback_basis_line_count: number
    latest_billing_date?: string | null
    daily_available: boolean
  }
  observed_at?: string
}

export interface ProviderPeriodValue { amount: number; available: boolean }
export interface ProviderCostItem {
  cloud_type: string
  currency: string
  day: ProviderPeriodValue
  month: ProviderPeriodValue
  quarter: ProviderPeriodValue
  year: ProviderPeriodValue
  line_count: number
  latest_billing_date?: string | null
  completeness?: number | null
  status: 'complete' | 'partial' | 'not_synced' | 'empty'
}
export interface ProviderCostMatrix {
  anchor_date: string
  amount_basis: string
  currency: string
  items: ProviderCostItem[]
  observed_at?: string
}

export interface BusinessCostSummary {
  billing_cycle: string
  total: number
  allocated: number
  business_allocated?: number
  platform?: number
  unallocated: number
  allocation_coverage: number
  resource_billed: number
  product_billed?: number
  direct_resource_allocated?: number
  resource_line_count: number
  items: FinOpsBusinessCost[]
}

export interface CostLineItem {
  id?: number
  resource_identifier: string
  product_name: string
  cloud_type: string
  amount: number
  currency: string
  region?: string | null
  billing_date?: string | null
  billing_status?: string | null
}

export interface BusinessApplicationCost {
  application_id: number
  application: string
  total: number
  department?: string | null
  cost_center_code?: string | null
  criticality?: string | null
  items: Array<Record<string, unknown>>
}

export interface BusinessSystemCostDetail {
  billing_cycle?: string
  business_system?: string
  department?: string | null
  cost_center_code?: string | null
  total?: number
  applications: BusinessApplicationCost[]
}

export interface CostFlowNode {
  id: string
  name: string
  level: 'cloud' | 'product' | 'resource' | 'business_system' | 'unallocated'
  amount: number
}
export interface CostFlowLink { source: string; target: string; amount: number }
export interface CostFlowResponse {
  billing_cycle: string
  currency: string
  nodes: CostFlowNode[]
  links: CostFlowLink[]
  unallocated: number
  flow_total?: number
  excluded_non_positive?: number
  observed_at?: string
}
