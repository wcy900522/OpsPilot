const assert = require('node:assert/strict')
const vue = require('vue')
const { compile } = require('./dashboard-partitions.cjs')

const navigations = []
const modules = {
  vue: { ...vue, onMounted() {}, onBeforeUnmount() {} },
  'vue-router': { useRouter: () => ({push: r => navigations.push(r)}) },
  '@/composables/useUiPreferences': { useUiPreferences: () => ({now:vue.ref(0)}) },
  '@/composables/useAutoRefresh': { useAutoRefresh: () => ({}) },
  '@/utils/dashboard-state': { isDashboardFresh: stamp => stamp === 'fresh' },
}
const state = compile('src/views/Dashboard.vue', modules).setup({}, {expose(){}})
const priority = vue.reactive({ summary:null, governance:null, executionFailures:null })
const risks = compile('src/components/dashboard/PriorityPanel.vue', modules).setup(priority, {expose(){}, emit(){}})
const count = () => state.executionFailures.value
assert.equal(count(), null)
state.summary.value = {observed_at:'fresh', cloud_operations:{failed:2}, automation:{failed:0}, delivery:{failed:3}}
assert.deepEqual(state.executionSources.value.map(s => [s.path,s.count]), [
  ['/cloud-resource-center/operations',2], ['/automation/executions',0], ['/cicd/releases',3],
])
assert.equal(count(),5); priority.executionFailures = count()
assert.ok(state.executionSources.value.every(s => s.query.status === 'failed' && s.query.observed_at === 'fresh'))
assert.equal(risks.items.value.find(r => r.key === 'executions').value,5)
state.selectMetric({key:'execution'}); assert.equal(state.showExecutionSources.value,true)
state.showExecutionSources.value = false; state.goRisk('executions'); assert.equal(state.showExecutionSources.value,true)
assert.deepEqual(navigations,[])
state.goRisk('alerts');assert.deepEqual(navigations.pop(),{path:'/monitoring/alerts',query:{status:'firing,active',severity:'critical,fatal'}})
state.governance.value={billing_cycle:'2024-02'};state.goRisk('cost');assert.deepEqual(navigations.pop(),{path:'/finops/overview',query:{focus:'risk',billing_cycle:'2024-02'}})
state.summary.value.delivery.failed = null; assert.equal(count(),null)
state.summary.value.delivery.failed = 0; state.summary.value.cloud_operations.failed = 0; assert.equal(count(),0)
state.summary.value.observed_at = 'old'; assert.equal(count(),null)
assert.ok(state.executionSources.value.every(s => s.count === null))
console.log('dashboard: three distinct failure sources, count consistency, both entry points, zero/missing/stale passed')
