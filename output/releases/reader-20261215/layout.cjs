// Generate matching patches for the two SFC baselines, preserving unrelated, minified lines.
const fs=require('node:fs')
const file=process.argv[2]+'/src/views/knowledge/KnowledgeDocument.vue'
const original=fs.readFileSync(file,'utf8').split('\n')
const index=original.findIndex(l=>l.includes('<div v-else class="kc-reading-layout">'))
const css=original.findIndex(l=>l.startsWith('.kc-page{'))
const changes=new Map()
changes.set(0,original[0].replace('class="kc-page"',`class="kc-page" :class="{ 'kc-reader': reading }"`))
changes.set(2,original[2].replace('<template v-else-if="doc">',`<div v-else-if="doc" :class="{ 'kc-reading-layout': reading }">\n `))
changes.set(index+1,' </div>')
const line=original[index]
const tree=line.slice(line.indexOf('<el-tree'),line.indexOf('<h3>空间文档')).replace('<el-tree ','<el-tree v-if="folderTree.length" ')
const article=line.slice(line.indexOf('<article'),line.indexOf('</article>')+10).replaceAll('><','>\n     <')
const side=line.slice(line.indexOf('<aside class="kc-reading-aside"'),line.lastIndexOf('</aside>')+8).replace('<h3>本文目录</h3>','<h3>本文目录</h3><nav v-if="outline.length" aria-label="本文目录">').replace('<small v-if="!outline.length">','</nav><small v-else>').replace('class="kc-tags"','v-if="doc.tags.length" class="kc-tags"').replaceAll('><','>\n     <')
changes.set(index,` <template v-else>
   <aside class="kc-reading-tree" aria-label="知识空间">
     <h3>空间目录</h3>
     ${tree}
     <span v-else class="kc-muted">暂无目录</span>
     <h3>空间文档</h3>
     <nav v-if="spaceDocuments.length" aria-label="空间文档">
       <router-link v-for="item in spaceDocuments" :key="item.id" :class="{active:item.id===did}" :to="\`/knowledge/documents/\${item.id}\`">{{item.title}}</router-link>
     </nav>
     <span v-else class="kc-muted">暂无文档</span>
     <router-link class="kc-space-link" :to="\`/knowledge/spaces/\${doc.space_id}\`">查看空间全部文档 →</router-link>
   </aside>
   ${article}
   ${side}
 </template>`)
const route=original.findIndex(l=>l.startsWith('const route='))
changes.set(route,original[route]+`\nconst reading = computed(() => route.name === 'KnowledgeDocument')`)
changes.set(css,original[css].replace('.kc-page{max-width:1600px;margin:auto;padding-bottom:40px}',`.kc-page:not(.kc-reader){max-width:1600px;margin:auto;padding-bottom:40px}\n`).replace(/\.kc-reading-layout.*?\.kc-edit-meta\{/,'.kc-muted{font-size:11px;color:var(--text-tertiary)}\n.kc-edit-meta{').replace(/@media\(max-width:1250px\).*?@media\(max-width:850px\)/,'@media(max-width:850px)').replace(/\.kc-reading-layout.*?\.kc-edit-meta\{/,'.kc-edit-meta{').replace('.kc-reading-aside{grid-template-columns:1fr}','')+'\n'+fs.readFileSync(__dirname+'/reader.css','utf8').trimEnd())
if(index<0||css<0||route<0||original[index+1].trim()!=='</template>') throw Error(file)
console.log('*** Begin Patch\n*** Update File: '+file)
for(const [i,replacement] of [...changes].sort((a,b)=>a[0]-b[0])) console.log('@@\n-'+original[i]+'\n+'+replacement.split('\n').join('\n+'))
console.log('*** End Patch')
