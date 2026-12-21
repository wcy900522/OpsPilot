// Compile all knowledge SFCs and platform integration templates against Vue.
const fs=require('fs'), path=require('path'), assert=require('assert')
const {parse,compileScript,compileTemplate,compileStyle}=require('@vue/compiler-sfc')
const root=path.resolve(__dirname,'../..')
const files=['src/views/applications/ApplicationList.vue','src/views/cmdb/Assets.vue',...['src/views/knowledge','src/components/knowledge'].flatMap(folder=>fs.readdirSync(path.join(root,folder)).filter(name=>name.endsWith('.vue')).map(name=>`${folder}/${name}`))]
for(const file of files){const source=fs.readFileSync(path.join(root,file),'utf8');const {descriptor,errors}=parse(source,{filename:file});assert.deepStrictEqual(errors,[],file);const script=compileScript(descriptor,{id:file});const template=compileTemplate({source:descriptor.template.content,filename:file,id:file,compilerOptions:{bindingMetadata:script.bindings}});assert.deepStrictEqual(template.errors,[],file);for(const style of descriptor.styles){const result=compileStyle({source:style.content,filename:file,id:file,scoped:style.scoped});assert.deepStrictEqual(result.errors,[],file)}}
console.log(`${files.length} Vue components compiled successfully`)
