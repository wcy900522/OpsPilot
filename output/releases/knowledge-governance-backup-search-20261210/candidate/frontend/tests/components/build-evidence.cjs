const assert = require('node:assert/strict'), vue = require('vue')
const {compile} = require('./dashboard-partitions.cjs')
async function main() {
  const props = vue.reactive({text:Array(150).fill('ok').concat('build FAILED [code 42]').join('\r\n')})
  const reader = compile('src/components/cicd/BuildLogReader.vue',{vue}).setup(props,{expose(){}})
  assert.equal(reader.visible.value.length,80); await reader.jumpFailure()
  assert.equal(reader.page.value,2); assert.equal(reader.selected.value,150)
  reader.query.value = '[code'; assert.equal(reader.page.value,1)
  assert.deepEqual(reader.visible.value,[{index:150,text:'build FAILED [code 42]',offset:13}])
  props.text=''; assert.deepEqual(reader.visible.value,[]); assert.equal(reader.failure.value,-1)
  const states=[], reads=[], input=vue.reactive({modelValue:true,releaseId:17})
  const resource=()=>{const state={clear(){this.cleared=(this.cleared||0)+1},load:(...args)=>reads.push(args)};states.push(state);return state}
  compile('src/components/cicd/ReleaseDetailDrawer.vue',{vue,'@/composables/useAsyncResource':{useAsyncResource:resource}}).setup(input,{expose(){}})
  assert.deepEqual(reads,[[17]]);input.releaseId=18;await vue.nextTick();input.modelValue=false;await vue.nextTick()
  assert.deepEqual(reads,[[17],[18]]);assert.equal(states[1].cleared,3)
  console.log('build evidence: lazy release reads, close/reset, bounded rows and literal search passed')
}
main().catch(e=>{console.error(e);process.exitCode=1})
