import fs from'node:fs';import path from'node:path';import{createRequire}from'node:module';const require=createRequire(path.resolve('frontend/package.json'));const{parse}=require('@vue/compiler-sfc');const{parse:js}=require('@babel/parser');const MagicString=require('magic-string');const stage=process.argv[2];const coverage=JSON.parse(fs.readFileSync('output/playwright/ui-assets-costs-20261105/coverage.json'));let changes=0;
for(const[name,record]of Object.entries(coverage.pages)){
 if(record.stage!==stage)continue;const filename='frontend/src/views/'+name,source=fs.readFileSync(filename,'utf8'),sfc=parse(source).descriptor;if(!sfc.scriptSetup)continue;const script=sfc.scriptSetup.content,ast=js(script,{sourceType:'module',plugins:['typescript']}),edit=new MagicString(script);let count=0;
 function visit(n,guarded=false){if(!n||typeof n!=='object')return;if(['ArrowFunctionExpression','FunctionExpression','FunctionDeclaration'].includes(n.type))guarded=n.params?.some(p=>p.name==='_isCurrentQuery')||false;
 if(guarded&&n.type==='ExpressionStatement'&&n.expression.type==='AssignmentExpression'&&n.expression.operator==='='){
 const rhs=n.expression.right;let awaited=false;function check(v){if(!v||typeof v!=='object')return;if(v.type==='AwaitExpression')awaited=true;for(const[k,x]of Object.entries(v)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(x))x.forEach(check);else if(x&&typeof x==='object')check(x)}}check(rhs);
 if(awaited){const value='_queriedValue'+count++;edit.overwrite(n.start,n.end,`{const ${value} = ${script.slice(rhs.start,rhs.end)};\n if (!_isCurrentQuery()) return;\n ${script.slice(n.expression.left.start,n.expression.left.end)} = ${value};}`)}
 }
 for(const[k,v]of Object.entries(n)){if(['loc','extra','comments'].includes(k))continue;if(Array.isArray(v))v.forEach(x=>visit(x,guarded));else if(v&&typeof v==='object')visit(v,guarded)}
 }visit(ast);if(count){fs.writeFileSync(filename,source.slice(0,sfc.scriptSetup.loc.start.offset)+edit.toString()+source.slice(sfc.scriptSetup.loc.end.offset));changes+=count}
}
console.log('Protected direct awaited assignments:',changes)
