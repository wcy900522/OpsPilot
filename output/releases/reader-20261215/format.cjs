const fs=require('node:fs')
const file='cloudcmdb/frontend/src/views/knowledge/KnowledgeDocument.vue'
const release=file.replace('cloudcmdb/frontend','cloudcmdb/output/releases/reader-20261215/frontend')
const source=fs.readFileSync(file,'utf8')
const body=s=>s.slice(s.indexOf('   <article class="kc-reading-body">'),s.indexOf('\n </template>\n </div>'))
const style=s=>s.slice(s.indexOf('.kc-page.kc-reader'),s.lastIndexOf('</style>')).trimEnd()
let level=1
const formatted=body(source).split('\n').map(l=>{
 const str=l.trim()
 if(/^<\//.test(str))level--
 const result=' '.repeat(1+level*2)+str
 if(!/^<\//.test(str)&&!str.endsWith('/>')&&!str.endsWith('</'+str.match(/^<([\w-]+)/)?.[1]+'>'))level++
 return result
}).join('\n')
if(level!==1)throw Error('indentation')
function change(old,next){if(old!==next)console.log('@@\n-'+old.replaceAll('\n','\n-')+'\n+'+next.replaceAll('\n','\n+'))}
console.log('*** Begin Patch')
for(const path of [file,release]){
 const s=fs.readFileSync(path,'utf8')
 console.log('*** Update File: '+path)
 change(body(s),formatted)
 if(path===release){
   change('watch(()=>route.fullPath,load,{immediate:true})',source.slice(source.indexOf('// Preserve the rendered headings'),source.indexOf('\nwatch(formValue')))
   change(style(s),style(source))
 }
}
console.log('*** End Patch')
