// Keep ownership and cost links on the same identifiers as the API.
export function systemApplications(id: number) {
  return { name: 'Applications', query: { business_system_id: id } }
}

export function systemCosts(id: number, cycle?: string) {
  return { name: 'FinOpsBusinessCosts', query: { business_system_id: id, billing_cycle: cycle } }
}

export function systemBudget(id: number, cycle?: string) {
  return { name: 'FinOpsGovernance', query: { tab: 'budgets', business_system_id: id, billing_cycle: cycle } }
}

export function applicationBindings(id: number, cycle?: string) {
  return { name: 'ApplicationArchitecture', query: { app_id: id, tab: 'bindings', billing_cycle: cycle } }
}

export function systemId(value: unknown) {
  return typeof value === 'string' && /^[1-9]\d*$/.test(value) && Number.isSafeInteger(Number(value))
    ? Number(value) : null
}
