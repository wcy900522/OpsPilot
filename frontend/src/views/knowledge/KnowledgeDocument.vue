<template><main class="kc-page" :class="{ 'kc-reader': reading }"><div class="kc-breadcrumb"><router-link to="/knowledge">知识中心</router-link><span>/</span><router-link v-if="doc" :to="`/knowledge/spaces/${doc.space_id}`">{{doc.space_name}}</router-link><span>/</span><span>{{editing?'编辑草稿':reviewMode?'内容复核':historyMode?'版本历史':'文档阅读'}}</span></div>
 <el-alert v-if="error" title="文档不可用或无访问权限" type="error" :closable="false"><el-button link @click="load">重试</el-button></el-alert><el-skeleton v-if="loading" :rows="12" animated />
 <div v-else-if="doc" :class="{ 'kc-reading-layout': reading }">
 <header class="kc-document-header"><div><div class="kc-caption">{{reviewMode?'独立复核':types[doc.document_type]||'通用文档'}} · {{states[doc.status]}} · {{doc.published_version?`已发布 v${doc.published_version}`:'尚未发布'}}</div><h1>{{editing?form.title:displayTitle}}</h1><p>更新于 {{time(doc.updated_at)}} · 负责人 #{{doc.owner_id}}<span v-if="doc.environment"> · {{doc.environment}}</span></p></div><div class="kc-document-actions"><el-button v-if="!editing&&!reviewMode" @click="downloadMarkdown">导出 Markdown</el-button><el-button v-if="!editing&&!reviewMode&&doc.status==='published'" @click="toggleFavorite">{{doc.is_favorite?'取消收藏':'收藏文档'}}</el-button><el-button v-if="!editing&&!reviewMode&&!historyMode&&doc.published_version" @click="$router.push(`/knowledge/documents/${did}/versions`)">版本历史</el-button><el-button v-if="!editing&&!reviewMode&&doc.capabilities.write" type="primary" @click="$router.push(`/knowledge/documents/${did}/edit`)">编辑草稿</el-button><el-button v-if="editing||reviewMode||historyMode" @click="$router.push(`/knowledge/documents/${did}`)">返回阅读</el-button></div></header>
 <template v-if="editing"><section class="kc-edit-meta"><el-input v-model="form.title" maxlength="240" placeholder="文档标题" aria-label="文档标题" /><el-select v-model="form.document_type" aria-label="文档类型"><el-option v-for="(label,value) in types" :key="value" :label="label" :value="value" /></el-select><el-input v-model="form.environment" placeholder="适用环境" aria-label="适用环境" /><el-select v-model="form.tags" multiple filterable allow-create default-first-option placeholder="标签（回车添加）" aria-label="标签" /></section><div class="kc-save-bar"><span role="status" :class="{danger:conflict||saveError}">{{saving?'正在保存草稿…':conflict?'发现编辑冲突；本地内容保留，请导出后重新载入合并':saveError?'保存失败，本地内容尚未同步':dirty?'有未保存修改':'全部修改已保存'}} <small v-if="!conflict"> · 草稿修订 {{form.revision}}</small></span><el-button :loading="saving" :disabled="!dirty||conflict" @click="save">保存草稿 ⌘/Ctrl S</el-button><el-button v-if="doc.capabilities.publish&&!doc.review_required" type="primary" :disabled="saving||conflict" @click="preparePublish">发布文档</el-button><el-button v-if="doc.can_submit_review" type="primary" :disabled="saving||conflict" @click="submitForReview">提交异人复核</el-button></div><el-alert v-if="doc.review?.status==='pending'" title="当前草稿已进入待复核队列；作者不能自行发布。" type="warning" :closable="false" class="kc-secret-tip" /><el-alert title="账号、密码与 Token 请使用平台凭据管理；不要将知识库作为明文凭据库。" type="info" show-icon :closable="false" class="kc-secret-tip" /><KnowledgeEditor ref="editor" v-model="form.markdown" @upload="uploadInput.click()" /><input ref="uploadInput" type="file" accept=".png,.jpg,.jpeg,.webp,.pdf,.txt,.md,.csv,.log,.json,.yaml,.yml" class="kc-hidden" @change="upload"><div class="kc-attachment-list"><span>草稿附件</span><div v-for="file in doc.attachments" :key="file.id"><el-button link @click="downloadAttachment(file,true)">{{file.filename}}</el-button><small>{{Math.ceil(file.size/1024)}} KiB</small><el-button link @click="insertAttachment(file)">插入正文</el-button><el-button link type="danger" @click="removeFile(file)">删除</el-button></div></div></template>
 <section v-else-if="reviewMode" class="kc-review-panel"><el-alert v-if="!reviewValid" title="此复核请求已处理或草稿已更新，请返回待复核队列刷新。" type="warning" :closable="false" /><template v-else><div class="kc-review-meta"><span>提交人 #{{doc.review.submitted_by}}</span><span>草稿修订 {{doc.review.draft_revision}}</span><span>提交于 {{time(doc.review.submitted_at)}}</span></div><el-alert title="审批将以你的身份生成不可变发布版本。作者不能复核或发布自己的草稿。" type="info" :closable="false" /><KnowledgeMarkdown :markdown="doc.draft.markdown" :draft="true" /><el-input v-model="reviewNote" type="textarea" maxlength="500" :rows="3" placeholder="复核意见或变更说明" aria-label="复核意见或变更说明" /><div class="kc-review-actions"><el-button type="danger" plain :loading="reviewing" @click="decideReview('reject')">退回修改</el-button><el-button type="primary" :loading="reviewing" @click="decideReview('approve')">复核并发布</el-button></div></template></section>
 <section v-else-if="historyMode" class="kc-history"><div class="kc-history-list"><h2>发布历史</h2><el-empty v-if="!versions.length" description="尚无发布版本" /><button v-for="version in versions" :key="version.number" :class="{selected:selectedVersion?.number===version.number}" @click="selectVersion(version.number)"><strong>v{{version.number}} · {{version.title}}</strong><span>{{time(version.published_at)}} · 用户 #{{version.published_by}}</span><small>{{version.change_note||'未填写变更说明'}}</small></button></div><div class="kc-history-detail"><div class="kc-compare-controls"><el-select v-model="compareLeft" aria-label="旧版本"><el-option v-for="v in versions" :key="v.number" :value="v.number" :label="`v${v.number}`" /></el-select><span>→</span><el-select v-model="compareRight" aria-label="新版本"><el-option v-for="v in versions" :key="v.number" :value="v.number" :label="`v${v.number}`" /></el-select><el-button :disabled="!compareLeft||!compareRight" @click="compare">对比版本</el-button><el-button v-if="doc.capabilities.publish&&selectedVersion" @click="restoreVersion">恢复 v{{selectedVersion.number}} 为草稿</el-button></div><div v-if="diff" class="kc-diff"><p>v{{diff.left}} → v{{diff.right}} · 行级差异</p><el-empty v-if="!diff.lines.length" description="两个版本内容相同" /><pre v-for="(line,i) in diff.lines" :key="i" :class="{'added':line.startsWith('+'),'removed':line.startsWith('-')}">{{line||' '}}</pre></div><template v-else-if="selectedVersion"><h2>{{selectedVersion.title}} <small>v{{selectedVersion.number}}</small></h2><p class="kc-muted">摘要指纹 {{selectedVersion.digest.slice(0,16)}}…</p><KnowledgeMarkdown :markdown="selectedVersion.markdown" :version="selectedVersion.number" /></template></div></section>
 <template v-else>
   <aside class="kc-reading-tree" aria-label="知识空间">
     <h3>空间目录</h3>
     <el-tree v-if="folderTree.length" :data="folderTree" node-key="id" :props="{label:'name'}" default-expand-all @node-click="folder=>router.push({path:`/knowledge/spaces/${doc.space_id}`,query:{folder:folder.id}})" />
     <span v-else class="kc-muted">暂无目录</span>
     <h3>空间文档</h3>
     <nav v-if="spaceDocuments.length" aria-label="空间文档">
       <router-link v-for="item in spaceDocuments" :key="item.id" :class="{active:item.id===did}" :to="`/knowledge/documents/${item.id}`">{{item.title}}</router-link>
     </nav>
     <span v-else class="kc-muted">暂无文档</span>
     <router-link class="kc-space-link" :to="`/knowledge/spaces/${doc.space_id}`">查看空间全部文档 →</router-link>
   </aside>
   <article class="kc-reading-body">
     <el-alert v-if="doc.status==='draft'" title="此为未发布草稿，仅有编辑权限的成员可见" type="warning" :closable="false" />
     <KnowledgeMarkdown :markdown="displayMarkdown" :draft="doc.status==='draft'" />
     <section v-if="doc.attachments.length" class="kc-attachments">
       <h3>附件</h3>
       <el-button v-for="file in doc.attachments" :key="file.id" link type="primary" @click="downloadAttachment(file,doc.status==='draft')">{{file.filename}} · {{Math.ceil(file.size/1024)}} KiB</el-button>
     </section>
   </article>
   <aside class="kc-reading-aside">
     <section>
       <h3>本文目录</h3>
       <nav v-if="outline.length" aria-label="本文目录">
         <a v-for="(heading,index) in outline" :key="index" :href="`#kc-heading-${index}`" :style="{paddingLeft:`${Math.min(heading.level-1,3)*8}px`}">{{heading.title}}</a>
       </nav>
       <small v-else>正文暂无标题</small>
     </section>
     <section>
       <h3>关联应用与资源</h3>
       <div v-for="relation in doc.relations" :key="relation.relation_id" class="kc-relation">
         <router-link v-if="relation.active" :to="relationPath(relation)">{{relation.name}}<small>{{relation.type}}</small>
         </router-link>
         <span v-else>{{relation.name}}<small>已归档 / 失效</small>
         </span>
         <el-button v-if="doc.capabilities.publish" link type="danger" aria-label="解除关联" @click="removeRelation(relation)">×</el-button>
       </div>
       <p v-if="!doc.relations.length" class="kc-muted">暂无可访问的关联对象</p>
       <el-button v-if="doc.capabilities.publish" link type="primary" @click="relationOpen=true">+ 关联业务对象</el-button>
     </section>
     <section>
       <h3>内容治理</h3>
       <dl>
         <dt>最后验证</dt>
         <dd>{{doc.verified_at||'尚未验证'}}</dd>
         <dt>建议复核</dt>
         <dd :class="{danger:overdue}">{{doc.review_due||'未设置'}} {{overdue?'· 待复核':''}}</dd>
         <dt>适用环境</dt>
         <dd>{{doc.environment||'未设置'}}</dd>
       </dl>
       <div v-if="doc.tags?.length" class="kc-tags">
         <el-tag v-for="tag in doc.tags" :key="tag" size="small" type="info">{{tag}}</el-tag>
       </div>
       <el-button v-if="doc.capabilities.publish" link type="primary" @click="openGovernance">维护复核信息</el-button>
     </section>
     <section v-if="doc.capabilities.publish">
       <h3>文档操作</h3>
       <el-button text @click="moveOpen=true">移动 / 复制文档</el-button>
       <el-button text @click="lifecycle('archive')">归档文档</el-button>
       <el-button text type="danger" @click="lifecycle('delete')">移入回收站</el-button>
     </section>
   </aside>
 </template>
 </div>
 <el-dialog v-model="publishOpen" title="发布文档" width="480px"><p>发布后生成新的不可变版本。普通阅读者将看到本次内容。</p><el-input v-model="changeNote" type="textarea" maxlength="500" placeholder="填写变更说明" /><template #footer><el-button @click="publishOpen=false">取消</el-button><el-button type="primary" :loading="saving" @click="publish">确认发布</el-button></template></el-dialog>
 <el-dialog v-model="relationOpen" title="关联业务对象" width="460px"><el-form label-position="top"><el-form-item label="对象类型"><el-select v-model="relation.kind"><el-option label="应用" value="application" /><el-option label="资产台账资源" value="resource" /></el-select></el-form-item><el-form-item label="平台对象 ID"><el-input-number v-model="relation.target_id" :min="1" /><el-button @click="inspectTarget">核对对象</el-button></el-form-item><el-alert v-if="targetPreview" :title="`${targetPreview.name} · ${targetPreview.type} · ${targetPreview.active?'有效':'已失效'}`" :type="targetPreview.active?'info':'warning'" :closable="false" /></el-form><template #footer><el-button @click="relationOpen=false">取消</el-button><el-button type="primary" :disabled="!relation.target_id" @click="addRelation">保存关联</el-button></template></el-dialog>
 <el-dialog v-model="governanceOpen" title="文档治理" width="440px"><el-form label-position="top"><el-form-item label="负责人（空间成员 ID）"><el-input-number v-model="governance.owner_id" :min="1" /></el-form-item><el-form-item label="最后验证日期"><el-date-picker v-model="governance.verified_at" value-format="YYYY-MM-DD" type="date" /></el-form-item><el-form-item label="建议复核日期"><el-date-picker v-model="governance.review_due" value-format="YYYY-MM-DD" type="date" /></el-form-item></el-form><template #footer><el-button @click="governanceOpen=false">取消</el-button><el-button type="primary" @click="saveGovernance">保存</el-button></template></el-dialog>
 <el-dialog v-model="moveOpen" title="移动 / 复制文档" width="470px"><el-form label-position="top"><el-form-item label="目标空间"><el-select v-model="moveForm.space_id" @change="loadMoveFolders"><el-option v-for="space in moveSpaces" :key="space.id" :value="space.id" :label="space.name" /></el-select></el-form-item><el-form-item label="目标目录"><el-tree-select v-model="moveForm.folder_id" :data="treeFolders(moveFolders)" :props="{label:'name'}" node-key="id" check-strictly clearable placeholder="根目录" /></el-form-item><el-form-item label="复制文档标题"><el-input v-model="moveForm.title" /></el-form-item></el-form><p class="kc-muted">跨空间移动后，访问权限随目标空间变化；文档负责人必须是目标空间成员。</p><template #footer><el-button @click="moveOpen=false">取消</el-button><el-button :disabled="!moveForm.space_id" @click="copy">复制为草稿</el-button><el-button type="primary" :disabled="!moveForm.space_id" @click="move">移动文档</el-button></template></el-dialog>
 </main></template>
<script setup>
import { computed,defineAsyncComponent,nextTick,onBeforeUnmount,onMounted,reactive,ref,watch } from 'vue'
import { onBeforeRouteLeave,onBeforeRouteUpdate,useRoute,useRouter } from 'vue-router'
import { ElMessage,ElMessageBox } from 'element-plus'
import * as api from '@/api/knowledge'
import request from '@/api/request'
import KnowledgeMarkdown from '@/components/knowledge/KnowledgeMarkdown.vue'
const KnowledgeEditor=defineAsyncComponent(()=>import('@/components/knowledge/KnowledgeEditor.vue'))
import { types,states,time,treeFolders } from '@/components/knowledge/shared'
import { exportMarkdown,headings } from '@/utils/knowledge-markdown'
const route=useRoute(),router=useRouter(),did=computed(()=>Number(route.params.id)),editing=computed(()=>route.meta.knowledgeMode==='edit'),reviewMode=computed(()=>route.meta.knowledgeMode==='review'),historyMode=computed(()=>route.meta.knowledgeMode==='versions'),reviewId=computed(()=>Number(route.query.review_id))
const reading = computed(() => route.name === 'KnowledgeDocument')
const doc=ref(null),loading=ref(false),error=ref(false),folders=ref([]),spaceDocuments=ref([]),editor=ref(),uploadInput=ref(),saving=ref(false),conflict=ref(false),saveError=ref(false),baseline=ref(''),publishOpen=ref(false),changeNote=ref(''),versions=ref([]),selectedVersion=ref(null),compareLeft=ref(null),compareRight=ref(null),diff=ref(null),relationOpen=ref(false),targetPreview=ref(null),governanceOpen=ref(false),moveOpen=ref(false),moveSpaces=ref([]),moveFolders=ref([])
const form=reactive({title:'',markdown:'',document_type:'general',environment:'',tags:[],revision:1}),relation=reactive({kind:'application',target_id:null}),governance=reactive({owner_id:null,verified_at:null,review_due:null}),moveForm=reactive({space_id:null,folder_id:null,title:''}),reviewNote=ref(''),reviewing=ref(false)
const formValue=()=>JSON.stringify({title:form.title,markdown:form.markdown,document_type:form.document_type,environment:form.environment,tags:form.tags})
const dirty=computed(()=>editing.value&&baseline.value!==formValue()),folderTree=computed(()=>treeFolders(folders.value)),displayMarkdown=computed(()=>reviewMode.value||doc.value?.status==='draft'?doc.value?.draft?.markdown||'':doc.value?.markdown||''),displayTitle=computed(()=>reviewMode.value||doc.value?.status==='draft'?doc.value?.draft?.title:doc.value?.title),outline=computed(()=>headings(displayMarkdown.value)),overdue=computed(()=>doc.value?.review_due&&doc.value.review_due<new Date().toISOString().slice(0,10)),reviewValid=computed(()=>doc.value?.review?.id===reviewId.value&&doc.value?.review?.status==='pending'&&doc.value?.review?.draft_revision===doc.value?.draft?.revision)
let timer,loadingGeneration=0,allowLeave=false,saveTask=null,versionGeneration=0
function applyDraft(data){const d=data.draft;Object.assign(form,{title:d.title,markdown:d.markdown,document_type:d.document_type,environment:d.environment,tags:[...d.tags],revision:d.revision});baseline.value=formValue()}
async function load(){
 const generation=++loadingGeneration,id=did.value,isEditing=editing.value,isReview=reviewMode.value,isHistory=historyMode.value
 clearTimeout(timer);versionGeneration++;loading.value=true;error.value=false;conflict.value=false;saveError.value=false;saving.value=false;saveTask=null
 doc.value=null;folders.value=[];spaceDocuments.value=[];versions.value=[];selectedVersion.value=null;diff.value=null
 try{
  const data=await api.getDocument(id,{draft:isEditing||isReview});if(generation!==loadingGeneration)return
  doc.value=data
  if(isEditing)applyDraft(data)
  else if(isReview){reviewNote.value='';if(data.review?.id!==reviewId.value||data.review?.status!=='pending')error.value=true}
  else if(isHistory){
   const items=await api.listVersions(id);if(generation!==loadingGeneration)return
   versions.value=items;compareRight.value=items[0]?.number;compareLeft.value=items[1]?.number||compareRight.value
   if(compareRight.value)await selectVersion(compareRight.value)
  }else{
   const tree=await api.listFolders(data.space_id);if(generation!==loadingGeneration)return;folders.value=tree
   const documents=await api.listDocuments({space_id:data.space_id,page_size:30,mode:'workspace'})
   if(generation!==loadingGeneration)return;spaceDocuments.value=documents.items
   if(data.status==='published')await api.visitDocument(id)
  }
 }catch{if(generation===loadingGeneration){error.value=true;doc.value=null}}
 finally{if(generation===loadingGeneration)loading.value=false}
}
// Preserve the rendered headings when the browser follows an in-page anchor.
watch(() => reading.value ? route.fullPath.split('#')[0] : route.fullPath, load, { immediate: true })
watch(formValue,()=>{clearTimeout(timer);if(dirty.value&&!loading.value&&!conflict.value){saveError.value=false;timer=setTimeout(()=>save(true),1800)}})
async function save(quiet=false){
 editor.value?.flush();await nextTick()
 // Wait for the current save before taking another revision or publishing.
 if(saveTask){if(!await saveTask)return false;return save(quiet)}
 if(!editing.value||loading.value||conflict.value||saving.value)return false
 if(!dirty.value)return true
 const id=did.value,generation=loadingGeneration,payload={...form,tags:[...form.tags]},snapshot=formValue()
 clearTimeout(timer);saving.value=true;saveError.value=false
 const task=(async()=>{
  try{
   const data=await api.saveDraft(id,payload)
   if(generation!==loadingGeneration)return false
   doc.value=data;form.revision=data.draft.revision;baseline.value=snapshot
   if(!quiet)ElMessage.success('草稿已保存');return true
  }catch(e){if(generation===loadingGeneration){conflict.value=e.response?.status===409;saveError.value=true}return false}
  finally{if(generation===loadingGeneration){saving.value=false;if(dirty.value&&!conflict.value&&!saveError.value)timer=setTimeout(()=>save(true),1800)}}
 })()
 saveTask=task
 try{return await task}finally{if(saveTask===task)saveTask=null}
}
async function preparePublish(){if(!await save(true)||dirty.value)return;publishOpen.value=true}
async function publish(){
 if(saving.value&&!saveTask)return
 if(!await save(true)||dirty.value)return
 const id=did.value,generation=loadingGeneration
 saving.value=true
 try{
  await api.publishDocument(id,{revision:form.revision,change_note:changeNote.value})
  if(generation!==loadingGeneration)return
  publishOpen.value=false;ElMessage.success('文档已发布')
  if(dirty.value){conflict.value=true;ElMessage.warning('发布期间的新修改已保留在本地，请导出后重新载入合并');return}
  allowLeave=true;await router.push(`/knowledge/documents/${id}`)
 }catch(e){if(generation===loadingGeneration&&e.response?.status===409)conflict.value=true}
 finally{if(generation===loadingGeneration)saving.value=false}
}
async function submitForReview(){if(!await save(true)||dirty.value)return;try{doc.value=await api.submitReview(did.value,{revision:form.revision});ElMessage.success('已提交异人复核');}catch{}}
async function decideReview(action){if(!reviewValid.value||reviewing.value)return;reviewing.value=true;try{await api.decideReview(did.value,reviewId.value,{action,note:reviewNote.value});ElMessage.success(action==='approve'?'复核通过并已发布':'已退回修改');allowLeave=true;await router.push(action==='approve'?`/knowledge/documents/${did.value}`:'/knowledge/governance')}catch{}finally{reviewing.value=false}}
function downloadMarkdown(){exportMarkdown(editing.value?form.title:displayTitle.value,editing.value?form.markdown:displayMarkdown.value)}
async function upload(event){const file=event.target.files?.[0];if(!file)return;try{const attachment=await api.uploadAttachment(did.value,file);doc.value.attachments.push(attachment);insertAttachment(attachment);await nextTick();await save(true);ElMessage.success('附件已上传并插入草稿')}catch{}finally{event.target.value=''}}
function insertAttachment(file){
 const label=file.filename.replace(/[\[\]\\]/g,'_')
 const reference=`${file.content_type.startsWith('image/')?'!':''}[${label}](/api/knowledge/attachments/${file.id})`
 if(!form.markdown.includes(`/api/knowledge/attachments/${file.id}`)) form.markdown=`${form.markdown.replace(/\s*$/,'')}\n${reference}\n`
}
async function removeFile(file){try{await ElMessageBox.confirm('仅未被草稿或任何历史版本引用的附件可删除。','删除附件');await api.deleteAttachment(did.value,file.id);doc.value.attachments=doc.value.attachments.filter(a=>a.id!==file.id)}catch{}}
async function downloadAttachment(file,draft=false){try{const blob=await request.get(`/knowledge/attachments/${file.id}`,{responseType:'blob',params:{draft:draft||undefined}});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=file.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch{}}
async function toggleFavorite(){try{if(doc.value.is_favorite)await api.unfavoriteDocument(did.value);else await api.favoriteDocument(did.value);doc.value.is_favorite=!doc.value.is_favorite}catch{}}
async function selectVersion(number){const current=++versionGeneration,generation=loadingGeneration,id=did.value;try{const data=await api.getVersion(id,number);if(current===versionGeneration&&generation===loadingGeneration){selectedVersion.value=data;diff.value=null}}catch{}}
async function compare(){try{diff.value=await api.compareVersions(did.value,compareLeft.value,compareRight.value)}catch{}}
async function restoreVersion(){try{await ElMessageBox.confirm('恢复将替换当前草稿，已发布内容与历史版本保持不变。','恢复历史版本',{confirmButtonText:'恢复为草稿',cancelButtonText:'取消'});const current=await api.getDocument(did.value,{draft:true});await api.restoreVersion(did.value,selectedVersion.value.number,{revision:current.draft.revision});await router.push(`/knowledge/documents/${did.value}/edit`)}catch{}}
function relationPath(r){return r.kind==='application'?{path:'/applications',query:{app_id:r.id,tab:'knowledge'}}:{path:'/cmdb/assets',query:{resource_id:r.id,tab:'knowledge'}}}
async function inspectTarget(){try{targetPreview.value=await api.getTarget(relation.kind,relation.target_id)}catch{targetPreview.value=null}}
watch(()=>[relation.kind,relation.target_id],()=>targetPreview.value=null)
async function addRelation(){try{doc.value.relations=await api.addRelation(did.value,relation);relationOpen.value=false;ElMessage.success('关联已保存')}catch{}}
async function removeRelation(r){try{await ElMessageBox.confirm('解除文档与业务对象的关联？','解除关联');await api.removeRelation(did.value,r.relation_id);doc.value.relations=doc.value.relations.filter(x=>x.relation_id!==r.relation_id)}catch{}}
function openGovernance(){Object.assign(governance,{owner_id:doc.value.owner_id,verified_at:doc.value.verified_at,review_due:doc.value.review_due});governanceOpen.value=true}
async function saveGovernance(){try{doc.value=await api.updateGovernance(did.value,{...governance,revision:doc.value.revision});governanceOpen.value=false;ElMessage.success('治理信息已更新')}catch{}}
async function lifecycle(action){try{await ElMessageBox.confirm(action==='archive'?'归档后阅读、搜索、收藏和附件入口均不可见。':'删除后可通过回收站恢复为草稿。',action==='archive'?'归档文档':'删除文档',{type:'warning'});await api.transitionDocument(did.value,action,{revision:doc.value.revision});await router.push(action==='delete'?'/knowledge/trash':'/knowledge/governance')}catch{}}
watch(moveOpen,async value=>{if(value){try{moveSpaces.value=(await api.listSpaces({page_size:100})).items.filter(s=>s.capabilities.write);Object.assign(moveForm,{space_id:doc.value.space_id,folder_id:doc.value.folder_id,title:`${displayTitle.value}（副本）`});await loadMoveFolders(false)}catch{}}})
async function loadMoveFolders(clear=true){try{if(clear)moveForm.folder_id=null;moveFolders.value=await api.listFolders(moveForm.space_id)}catch{}}
async function move(){try{await ElMessageBox.confirm('确认移动？目标空间成员将按原有角色获得该文档访问权。','移动文档');doc.value=await api.moveDocument(did.value,{space_id:moveForm.space_id,folder_id:moveForm.folder_id,revision:doc.value.revision});moveOpen.value=false;load()}catch{}}
async function copy(){try{const data=await api.copyDocument(did.value,{...moveForm});moveOpen.value=false;await router.push(`/knowledge/documents/${data.id}/edit`)}catch{}}
function keydown(e){if(editing.value&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();save()}}
function beforeUnload(e){if(dirty.value){e.preventDefault();e.returnValue=''}}
onMounted(()=>{window.addEventListener('beforeunload',beforeUnload);window.addEventListener('keydown',keydown)})
onBeforeUnmount(()=>{loadingGeneration++;versionGeneration++;clearTimeout(timer);window.removeEventListener('beforeunload',beforeUnload);window.removeEventListener('keydown',keydown)})
async function guardLeave(){if(!dirty.value||allowLeave){allowLeave=false;return true}try{await ElMessageBox.confirm('存在未保存内容，离开将丢失本地修改。建议先保存或导出 Markdown。','离开编辑页',{confirmButtonText:'仍然离开',cancelButtonText:'继续编辑',type:'warning'});return true}catch{return false}}
onBeforeRouteLeave(guardLeave)
onBeforeRouteUpdate(guardLeave)
</script>
<style scoped>
.kc-page:not(.kc-reader){max-width:1600px;margin:auto;padding-bottom:40px}
.kc-review-panel{max-width:1000px;margin:22px auto}.kc-review-meta{display:flex;gap:20px;flex-wrap:wrap;color:var(--text-secondary);font-size:12px;margin-bottom:12px}.kc-review-panel>.el-alert{margin-bottom:12px}.kc-review-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:16px}.kc-breadcrumb{display:flex;gap:10px;font-size:12px;color:var(--text-tertiary);padding-bottom:18px}.kc-breadcrumb a{color:var(--text-secondary);text-decoration:none}.kc-document-header{display:flex;gap:20px;justify-content:space-between;align-items:center;border-bottom:1px solid var(--divider);padding-bottom:20px}.kc-caption{font-size:11px;color:var(--text-tertiary)}.kc-document-header h1{font-size:25px;line-height:1.4;margin:6px 0;overflow-wrap:anywhere}.kc-document-header p{font-size:12px;color:var(--text-secondary);margin:0}.kc-document-actions{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}.kc-muted{font-size:11px;color:var(--text-tertiary)}
.kc-edit-meta{display:grid;grid-template-columns:2fr 1fr 1fr 1.5fr;gap:10px;margin:20px 0 12px}.kc-save-bar{display:flex;gap:10px;align-items:center;margin:14px 0}.kc-save-bar>span{margin-right:auto;font-size:12px;color:var(--text-secondary)}.kc-save-bar small{color:var(--text-tertiary)}.danger{color:var(--color-danger)!important}.kc-secret-tip{margin-bottom:12px}.kc-hidden{position:absolute;width:1px;height:1px;clip:rect(0,0,0,0)}.kc-attachment-list{margin-top:20px;font-size:12px;color:var(--text-secondary)}.kc-attachment-list>div{display:flex;gap:10px;align-items:center;padding:6px 0}.kc-attachment-list small{margin-right:auto}.kc-history{display:grid;grid-template-columns:270px minmax(0,1fr);gap:28px;margin-top:22px}.kc-history-list{border-right:1px solid var(--divider);padding-right:18px}.kc-history-list h2{font-size:15px;margin:0 0 14px}.kc-history-list button{display:grid;gap:6px;width:100%;text-align:left;padding:12px;border:1px solid var(--divider);background:var(--bg-container);color:var(--text-primary);margin-bottom:8px;border-radius:5px;cursor:pointer}.kc-history-list button.selected{border-color:var(--color-primary)}.kc-history-list strong{font-size:12px}.kc-history-list span,.kc-history-list small{font-size:11px;color:var(--text-tertiary)}.kc-history-detail{min-width:0}.kc-compare-controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:25px}.kc-compare-controls .el-select{width:90px}.kc-diff{overflow:auto;background:var(--bg-page-muted);padding:14px;border:1px solid var(--border-color);border-radius:6px}.kc-diff pre{font-size:12px;line-height:1.7;margin:0;white-space:pre-wrap;overflow-wrap:anywhere}.kc-diff .added{color:var(--color-success);background:color-mix(in srgb,var(--color-success) 8%,transparent)}.kc-diff .removed{color:var(--color-danger);background:color-mix(in srgb,var(--color-danger) 8%,transparent)}@media(max-width:850px){.kc-document-header{align-items:flex-start;flex-direction:column}.kc-document-actions{justify-content:flex-start}.kc-edit-meta{grid-template-columns:1fr 1fr}.kc-edit-meta>:first-child{grid-column:1/-1}.kc-save-bar{flex-wrap:wrap}.kc-history{grid-template-columns:1fr}.kc-history-list{border-right:0;max-height:240px;overflow:auto}}@media(max-width:500px){.kc-edit-meta{grid-template-columns:1fr}}

.kc-page.kc-reader {
  container-type: inline-size;
  padding: var(--content-pad-y) var(--content-pad-x) 40px;
  overflow-wrap: anywhere;
}
.kc-reader .kc-breadcrumb { flex-wrap: wrap; gap: 6px 10px; padding-bottom: 16px; }
.kc-reader .kc-breadcrumb a:hover { color: var(--color-primary); }

/* Measure the remaining workspace after the global navigation has taken its share. */
.kc-reading-layout {
  display: grid;
  grid-template-columns: clamp(168px, 32cqw - 224px, 272px) minmax(0, 1fr) clamp(184px, 32cqw - 208px, 296px);
  grid-template-areas: 'tree header info' 'tree body info';
  grid-template-rows: auto 1fr;
  gap: 20px clamp(16px, 4cqw - 32px, 28px);
  align-items: start;
}
.kc-reading-layout .kc-document-header, .kc-reading-body {
  width: 100%;
  min-width: 0;
  max-width: 920px;
  justify-self: center;
}
.kc-reading-layout .kc-document-header { grid-area: header; flex-wrap: wrap; gap: 12px; padding: 4px 0 16px; }
.kc-reading-layout .kc-caption { color: var(--color-primary-light); font-size: 12px; }
.kc-reading-layout h1 { margin: 5px 0 8px; }
.kc-reading-layout .kc-document-actions { justify-content: flex-start; gap: 8px; }
.kc-reading-layout .el-button { margin-left: 0; font-size: 13px; }
.kc-reading-layout .kc-document-actions .el-button { padding-inline: 10px; }
.kc-reading-body { grid-area: body; }
.kc-reading-body :deep(.knowledge-markdown) { font-size: 15px; line-height: 1.85; }
.kc-reading-body :deep(.knowledge-markdown > :first-child) { margin-top: 0; }
.kc-reading-body :deep(:is(ul,ol)) { padding-inline-start: 1.6em; }
.kc-reading-body :deep(li + li) { margin-top: 4px; }
.kc-reading-body :deep(pre), .kc-reading-body :deep(table) { max-width: 100%; overflow-x: auto; }
.kc-attachments { margin-top: 30px; border-top: 1px solid var(--divider); padding-top: 16px; }
.kc-attachments h3 { font-size: 14px; }
.kc-attachments .el-button { display: flex; margin: 6px 0; white-space: normal; height: auto; text-align: left; max-width: 100%; }
.kc-attachments :deep(.el-button > span) { min-width: 0; }

.kc-reading-tree, .kc-reading-aside {
  position: sticky;
  top: 16px;
  max-height: calc(100dvh - var(--header-h) - 32px);
  overflow: auto;
  min-width: 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-secondary);
}
.kc-reading-layout h3 { font-size: 13px; margin: 0; color: var(--text-primary); }
.kc-reading-layout nav, .kc-reading-tree :deep(.el-tree) { overflow: auto; scrollbar-width: thin; }
.kc-reading-tree {
  grid-area: tree;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 12px;
  border-radius: 6px;
  background: var(--bg-container);
}
.kc-reading-tree :deep(.el-tree) { background: transparent; color: inherit; max-height: 24dvh; flex-shrink: 0; }
.kc-reading-tree :deep(.el-tree-node__label) { font-size: 13px; }
.kc-reading-tree h3:not(:first-child) { border-top: 1px solid var(--divider); padding-top: 14px; margin-top: 6px; }
.kc-reading-tree nav { flex-shrink: 0; max-height: min(50dvh, max(96px, 76dvh - 260px)); }
.kc-reading-layout aside a { color: inherit; text-decoration: none; display: block; }
.kc-reading-tree nav a { padding: 7px 8px; border-radius: 4px; }
.kc-reading-tree nav a:hover { background: var(--surface-hover); }
.kc-reading-tree nav a.active {
  font-weight: 600;
  color: var(--color-primary-light);
  background: var(--color-primary-soft);
  box-shadow: inset 3px 0 var(--color-primary);
}
.kc-reading-tree .kc-space-link { color: var(--text-tertiary); font-size: 12px; padding: 4px 0; }
.kc-reading-aside { grid-area: info; border-left: 1px solid var(--divider); padding: 4px 0 4px 14px; }
.kc-reading-aside section { display: grid; gap: 8px; grid-template-columns: minmax(0,1fr); }
.kc-reading-aside section + section { margin-top: 16px; border-top: 1px solid var(--divider); padding-top: 16px; }
.kc-reading-aside nav { max-height: 32dvh; }
.kc-reading-aside a { padding-block: 3px; }
.kc-reading-layout aside a:hover { color: var(--color-primary); }
.kc-reading-aside small, .kc-reading-layout .kc-muted { font-size: 12px; color: var(--text-tertiary); margin: 0; }
.kc-relation { display: flex; align-items: center; gap: 6px; }
.kc-relation > :first-child { flex: 1; min-width: 0; }
.kc-relation small { display: block; }
.kc-reading-aside dl { display: grid; grid-template-columns: auto minmax(0,1fr); gap: 8px; font-size: 12px; margin: 0; }
.kc-reading-aside dt { color: var(--text-tertiary); }
.kc-reading-aside dd { margin: 0; text-align: right; }
.kc-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.kc-tags .el-tag { max-width: 100%; white-space: normal; height: auto; line-height: 1.5; }
.kc-tags :deep(.el-tag__content) { min-width: 0; }
.kc-reading-aside section > .el-button { justify-self: start; padding: 2px 0; height: auto; line-height: 1.6; }

/* Preserve 760px for prose before adding the second side rail. */
@container (width < 1144px) {
  .kc-reading-layout {
    grid-template-columns: 176px minmax(0,1fr);
    grid-template-areas: 'tree header' 'tree body' 'tree info';
  }
  .kc-reading-aside {
    position: static;
    max-height: none;
    border: 0;
    border-top: 1px solid var(--divider);
    padding: 16px 0;
    display: grid;
    grid-template-columns: repeat(2, minmax(0,1fr));
    align-items: start;
    gap: 20px;
  }
  .kc-reading-aside section + section { margin: 0; padding: 0; border: 0; }
}
@container (max-width: 719px) {
  .kc-reading-layout { grid-template-columns: minmax(0,1fr); grid-template-areas: 'header' 'body' 'info' 'tree'; }
  .kc-reading-tree { position: static; max-height: none; }
  .kc-reading-layout h1 { font-size: 22px; }
}
@container (max-width: 439px) {
  .kc-reading-aside { grid-template-columns: minmax(0,1fr); }
}
</style>
