// Controlled read-only responses, not an authenticated browser or production timing test.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const sfc = require('@vue/compiler-sfc')
const { transformSync } = require('esbuild')

function compile(filename, modules) {
  const id = 'partition-test'
  const { descriptor, errors } = sfc.parse(fs.readFileSync(filename, 'utf8'), { filename })
  assert.deepEqual(errors, [])
  assert.deepEqual(sfc.compileTemplate({ filename, id, source: descriptor.template.content }).errors, [])
  const { code } = transformSync(sfc.compileScript(descriptor, { id }).content, { loader: 'ts', format: 'cjs' })
  const mod = { exports: {} }
  new Function('module', 'exports', 'require', code)(mod, mod.exports, key => modules[key] ?? {})
  return mod.exports.default
}

async function main() {
  let dispose, calls = 0
  const queue = {}, api = {}
  for (const key of ['getOperationsSummary','getActivityFeed','getServiceHealth','getGovernanceSummary','getSignalTrends','getTaskActivity']) {
    api[key] = () => new Promise((resolve, reject) => { calls++; queue[key] = { resolve, reject } })
  }
  const modules = {
    vue: { ...vue, onMounted() {}, onBeforeUnmount(fn) { dispose = fn } },
    'vue-router': { useRouter: () => ({}) }, '@/api/dashboard': api,
    '@/composables/useUiPreferences': { useUiPreferences: () => ({ now: vue.ref(0) }) },
    '@/composables/useAutoRefresh': { useAutoRefresh: () => ({}) },
  }
  const setup = { expose() {} }
  const state = compile('src/views/Dashboard.vue', modules).setup({}, setup)
  const trend = compile('src/components/dashboard/SignalTrend.vue', modules).setup({ activityLoading: false, signalLoading: true }, setup)
  assert.equal(trend.loading.value, false)
  trend.view.value = 'signals'; assert.equal(trend.loading.value, true)
  const first = state.loadAll()
  await state.loadAll(); assert.equal(calls, 6)
  queue.getOperationsSummary.resolve({ observed_at: 'sample' }); queue.getServiceHealth.reject(Error('fixture'))
  await Promise.resolve()
  assert.equal(state.observedAt.value, 'sample'); assert.equal(state.pending.summary, false)
  assert.equal(state.loading.value, true); assert.match(state.loadError.value, /服务健康/)
  queue.getActivityFeed.resolve({ items: [], observed_at: 'feed' }); queue.getTaskActivity.resolve({ success: 0 })
  queue.getGovernanceSummary.resolve({ available:false }); queue.getSignalTrends.resolve({ series: [], observed_at:'signals' })
  await first; assert.equal(state.loading.value, false); assert.equal(state.eventsFailed.value, false)
  const second = state.loadAll()
  queue.getServiceHealth.resolve({items:[]}); await Promise.resolve(); assert.equal(state.loadError.value, '')
  queue.getOperationsSummary.reject(Error('fixture')); await Promise.resolve(); assert.equal(state.summaryFailed.value, true)
  assert.equal(state.observedAt.value, 'sample')
  global.document = {removeEventListener(){}}
  dispose(); for (const req of Object.values(queue)) req.resolve({ items: [], observed_at: 'late' })
  await second; assert.equal(state.eventsObservedAt.value, 'feed'); await state.loadAll(); assert.equal(calls, 12)
  console.log('dashboard: progressive summary, isolated errors, retry, tab loaders, duplicate and late reads passed')
}
module.exports = { compile }
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1 })
