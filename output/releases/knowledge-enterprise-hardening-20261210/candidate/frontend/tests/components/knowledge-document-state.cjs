// Deferred server replies exercise route reuse and saves without a browser.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vue = require('vue')
const sfc = require('@vue/compiler-sfc')
const { transformSync } = require('esbuild')
const settle = () => new Promise(setImmediate)
const deferred = () => { let resolve; const promise = new Promise(r => { resolve = r }); return { promise, resolve } }
const document = (id, markdown = `body-${id}`, revision = 1) => ({ id, space_id: id, status: 'draft', capabilities: { write: true, publish: true }, draft: { title: `doc-${id}`, markdown, document_type: 'general', environment: '', tags: [], revision } })
async function main() {
 const file = 'src/views/knowledge/KnowledgeDocument.vue'
 const { descriptor } = sfc.parse(fs.readFileSync(file, 'utf8'), { filename: file })
 const route = vue.reactive({ params: { id: '1' }, meta: { knowledgeMode: 'edit' }, fullPath: '/knowledge/documents/1/edit' })
 const reads = [], saves = [], versionReads = [], timers = new Set(), cleanup = []
 const api = {
  getDocument(id) { const d=deferred(); reads.push({ id, ...d }); return d.promise },
  saveDraft(id, payload) { const d=deferred(); saves.push({ id, payload, ...d }); return d.promise },
  getVersion(id, number) { const d=deferred(); versionReads.push({ id, number, ...d }); return d.promise },
 }
 const modules = {
  vue: { ...vue, onMounted() {}, onBeforeUnmount(fn) { cleanup.push(fn) } },
  'vue-router': { useRoute:()=>route, useRouter:()=>({push() {}}), onBeforeRouteLeave() {}, onBeforeRouteUpdate() {} },
  'element-plus': { ElMessage: { success() {}, warning() {} } },
  '@/api/knowledge': api,
  '@/stores/auth': {useAuthStore:()=>({user:{id:1}})},
 }
 const mod = { exports: {} }
 new Function('module','exports','require','setTimeout','clearTimeout','window',transformSync(sfc.compileScript(descriptor,{id:file}).content,{format:'cjs'}).code)(
  mod,mod.exports,key=>modules[key]||{},fn=>{timers.add(fn);return fn},fn=>timers.delete(fn),{removeEventListener() {}})
 const scope=vue.effectScope()
 try {
  const state=scope.run(()=>mod.exports.default.setup({}, {expose(){}}))
  reads[0].resolve(document(1)); await settle()
  state.form.markdown='first local edit'; const oldSave=state.save(true); await settle()
  assert.equal(saves[0].id,1)
  route.params.id='2'; route.fullPath='/knowledge/documents/2/edit'; await settle()
  reads[1].resolve(document(2)); await settle()
  saves[0].resolve(document(1,'first local edit',2)); assert.equal(await oldSave,false)
  assert.equal(state.doc.value.id,2); assert.equal(state.form.markdown,'body-2'); assert.equal(state.form.revision,1)
  assert.equal(state.dirty.value,false)
  state.form.markdown='second edit'; const saving=state.save(true); await settle()
  const preparing=state.preparePublish(); await settle()
  assert.equal(state.publishOpen.value,false); assert.equal(saves.length,2)
  // An edit made while the request is in flight must get its own save before publication.
  state.form.markdown='latest edit'; await settle()
  saves[1].resolve(document(2,'second edit',2)); await saving; await settle()
  assert.equal(saves.length,3); assert.equal(saves[2].payload.markdown,'latest edit'); assert.equal(saves[2].payload.revision,2)
  assert.equal(state.publishOpen.value,false)
  saves[2].resolve(document(2,'latest edit',3)); await preparing
  assert.equal(state.publishOpen.value,true); assert.equal(state.dirty.value,false)
  const v1=state.selectVersion(1), v2=state.selectVersion(2)
  versionReads[1].resolve({number:2}); await v2; versionReads[0].resolve({number:1}); await v1
  assert.equal(state.selectedVersion.value.number,2)
 } finally { cleanup.forEach(fn=>fn()); scope.stop() }
 console.log('Knowledge document: stale save isolation, queued publish, latest-edit persistence and version ordering passed')
}
main().catch(error=>{console.error(error);process.exitCode=1})
