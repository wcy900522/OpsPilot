const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const { transformSync } = require('esbuild')
const { compile } = require('./dashboard-partitions.cjs')

async function main() {
  const granted = vue.ref(false), props = vue.reactive({resourceId: 9}), pending = []
  const runtime = {...vue, onBeforeUnmount: vue.onScopeDispose}
  const list = {exports: {}}
  new Function('module','exports','require', transformSync(fs.readFileSync('src/composables/useListQuery.js','utf8'), {format:'cjs'}).code)(list, list.exports, () => runtime)
  const component = compile('src/components/applications/AssetApplications.vue', {
    vue: runtime, '@/composables/useListQuery': list.exports,
    '@/composables/usePermission': {usePermission: () => ({can: () => granted.value})},
    '@/api/resources': {getResourceApplications: (id, params) => new Promise((resolve, reject) => pending.push({id, params, resolve, reject}))},
  })
  const scope = vue.effectScope(), flush = () => new Promise(setImmediate)
  try {
    const s = scope.run(() => component.setup(props, {expose(){}}))
    await flush(); assert.equal(pending.length, 0)
    granted.value = true; await flush(); props.resourceId = 10; await flush()
    assert.deepEqual(pending.map(x => x.id), [9, 10]); assert.equal(s.loading.value, true)
    pending[1].resolve({items:[{id:2}],total:21}); await flush()
    pending[0].resolve({items:[{id:1}],total:1}); await flush(); assert.equal(s.rows.value[0].id, 2)
    s.changePage(2); assert.equal(pending[2].params.page, 2)
    pending[2].reject({response:{status:403}}); await flush(); assert.match(s.error.value, /无权/)
    s.loadData(); granted.value = false; await flush(); pending[3].resolve({items:[{id:3}],total:1})
    await flush(); assert.deepEqual(s.rows.value, []); assert.equal(s.total.value, 0)
    console.log('asset ownership: scoped reads, paging, revocation, retry and stale results passed')
  } finally { scope.stop() }
}
main().catch(e => {console.error(e); process.exitCode = 1})
