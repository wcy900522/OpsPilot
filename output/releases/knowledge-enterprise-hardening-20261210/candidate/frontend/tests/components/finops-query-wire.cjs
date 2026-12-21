const assert = require('node:assert/strict')
const fs = require('node:fs')
const axios = require('axios')
const {transformSync} = require('esbuild')
const mod = {exports:{}}
const http = {get:(url, config) => new URL(axios.getUri({...config,url}), 'https://fixture.invalid')}
new Function('module','exports','require',transformSync(fs.readFileSync('src/api/finops.js','utf8'),{format:'cjs'}).code)(mod,mod.exports,()=>http)
for (const name of ['getCostAnalytics','getCostFlow','listCostLineItems','exportCostLineItems']) {
  const query = mod.exports[name]({currency:'USD',cloud_type:['aliyun','tencent']}).searchParams
  assert.deepEqual(query.getAll('cloud_type'),['aliyun','tencent']);assert.equal(query.has('cloud_type[]'),false)
  assert.equal(query.get('currency'),'USD')
}
console.log('four real request builders encode repeated FastAPI provider keys without network calls')
