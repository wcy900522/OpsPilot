const assert = require('node:assert/strict')
const vue = require('vue')
const { compile } = require('./dashboard-partitions.cjs')

async function main() {
  const route = { name: 'FinOpsGovernance', query: { tab: 'budgets', business_system_id: '7', billing_cycle: '2026-06' } }
  const saved = []
  const systems = [{ id: 7, department: '交易部' }, { id: 8, department: '财务部' }, { id: 9, department: '交易部' }]
  const permissions = new Set(['app:read', 'finops:governance_manage', 'finops:budget_manage'])
  let mounted
  const empty = async () => []
  const modules = {
    vue: { ...vue, onMounted: fn => { mounted = fn } },
    'vue-router': { useRoute: () => route, useRouter: () => ({ replace: target => Object.assign(route, target) }) },
    'element-plus': { ElMessage: { success() {} } },
    '@/utils/business-links': require('../../src/utils/business-links.ts'),
    '@/utils/finops-context': await import('../../src/utils/finops-context.js'),
    '@/composables/usePermission': { usePermission: () => ({ can: key => permissions.has(key) }) },
    '@/composables/usePageQuery': { usePageQuery: () => ({ run: (_, fn) => fn(() => true) }) },
    '@/api/finops': {
      listBusinessSystems: async () => systems, listBudgets: empty, getDataQuality: empty, listFinOpsAuditLogs: empty,
      createBudget: async form => saved.push({ ...form }),
    },
  }
  const component = compile('src/views/finops/Governance.vue', modules)
  const state = component.setup({}, { expose() {} })
  await mounted()
  assert.equal(state.budgetDialog.value, true)
  assert.equal(state.budgetForm.scope_id, 7)
  assert.equal(state.budgetForm.billing_cycle, '2026-06')
  assert.deepEqual(route.query, { tab: 'budgets' })
  assert.deepEqual(state.departmentOptions.value, [{ id: 7, name: '交易部' }, { id: 8, name: '财务部' }])
  Object.assign(state.budgetForm, { scope_type: 'department', scope_id: state.departmentOptions.value[1].id, amount: 80 })
  await state.saveBudget()
  assert.equal(saved[0].scope_id, 8)
  state.openBudget()
  assert.equal(state.budgetForm.scope_id, null)
  assert.equal(state.budgetForm.amount, 0)
  permissions.delete('finops:budget_manage')
  const restricted = component.setup({}, { expose() {} })
  assert.equal(restricted.tab.value, 'quality')
  console.log('Budget scope, billing month, department ID, form reset and permission checks passed')
}
main().catch(error => { console.error(error); process.exitCode = 1 })
