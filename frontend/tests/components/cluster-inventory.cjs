// Exercise the real list loader with isolated inventory and overview responses.
const assert = require('node:assert/strict')
const vue = require('vue')
const { compile } = require('./dashboard-partitions.cjs')

const inventory = [
  { id: 1, status: 'active', access_scope: { allowed: false, all_namespaces: false } },
  { id: 2, status: 'active', access_scope: { allowed: true, all_namespaces: false } },
  { id: 3, status: 'active', access_scope: { allowed: true, all_namespaces: true } },
  { id: 4, status: 'inactive', access_scope: { allowed: true, all_namespaces: true } },
  { id: 5, status: 'active' },
]

async function main() {
  const calls = []
  const isAdmin = vue.ref(false)
  const manage = vue.ref(false)
  const state = compile('src/views/kubernetes/Clusters.vue', {
    vue: { ...vue, onMounted() {} },
    axios: { get: async () => ({ data: { data: { items: inventory } } }) },
    '@/api/kubernetes': {
      async getClusterOverview(id) {
        calls.push(id)
        if (id === 3) throw Error('offline')
        return { status: 'active', counts: { pods: 0 } }
      },
    },
    '@/composables/usePermission': { usePermission: () => ({
      isAdmin, can: code => isAdmin.value || (code === 'k8s:manage' && manage.value),
    }) },
    '@/composables/usePageQuery': { usePageQuery: () => ({ run: (_, load) => load(() => true) }) },
  }).setup({}, { expose() {} })

  await state.loadClusters()
  const rows = state.filteredClusters.value
  assert.deepEqual(calls, [2, 3])
  assert.deepEqual(rows.map(row => row.live_status), ['inventory', 'active', 'error', 'inactive', 'inventory'])
  assert.equal(rows[0].pod_count, null)
  assert.equal(rows[1].pod_count, 0)
  assert.deepEqual(rows.map(state.hasClusterScope), [false, false, true, true, false])
  const actions = () => state.rowActions(rows[2]).filter(action => action.show !== false).map(action => action.label)
  assert.deepEqual(actions(), ['凭据审计'])
  assert.deepEqual(state.syncTargets.value, [])
  manage.value = true
  assert.deepEqual(actions(), ['连接测试', '同步资源', '编辑', '凭据审计', '删除'])
  assert.deepEqual(state.syncTargets.value.map(row => row.id), [3])
  isAdmin.value = true
  assert.deepEqual(state.syncTargets.value.map(row => row.id), [1, 2, 3, 5])
  console.log('Cluster inventory, scoped reads, actions and sync targets passed')
}

main().catch(error => { console.error(error); process.exitCode = 1 })
