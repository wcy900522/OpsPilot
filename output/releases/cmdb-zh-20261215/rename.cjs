const fs = require('node:fs')
const path = require('node:path')
const {execFileSync} = require('node:child_process')
const changes = [
  ["          menuTitle: 'CMDB 资产',", "          menuKeywords: ['CMDB 资产'],"],
  ["          title: 'CMDB',", "          title: '资产管理',"],
  ['<span>CMDB</span>', '<span>资产管理</span>'],
  ['label="CMDB 资源"', 'label="资产台账资源"'],
  ['CMDB云资源', '云资源'],
  ['CMDB资源', '云资源'],
  ['绑定 CMDB 已同步云资源', '绑定资产台账中已同步的云资源'],
  ['不会修改 CMDB 中的云资源数据', '不会修改资产台账中的云资源数据'],
  ['选择已同步的 CMDB 云资源', '选择已同步的云资源'],
  ['按类型关联 CMDB、应用', '按类型关联资产、应用'],
  ['AlertManager、CMDB、应用', 'AlertManager、资产、应用'],
  ['自动读取 CMDB 服务器资源', '自动读取资产台账中的服务器资源'],
  ['CMDB 档案', '资产档案'],
  ['选择 CMDB 服务器后提交执行', '从资产台账选择服务器后提交执行'],
  ['查看 CMDB 资产 #', '查看资产档案 #'],
]
const files = fs.readdirSync('/work/my_cmdb/backups/cmdb-zh-20261215', {recursive:true}).filter(file => /\.(vue|ts)$/.test(file))
const patch = ['*** Begin Patch']
for(const base of ['cloudcmdb/frontend/src', 'cloudcmdb/output/releases/cmdb-zh-20261215/frontend/src']) {
  for(const file of files) {
    const name = path.join(base,file)
    const lines = fs.readFileSync(name,'utf8').split('\n')
    const diff = []
    for(const line of lines) {
      const result = changes.reduce((text,[from,to]) => text.replace(from,to),line)
      if(result!==line) diff.push('@@','-'+line,'+'+result)
    }
    if(diff.length) patch.push('*** Update File: '+name, ...diff)
  }
}
execFileSync('apply_patch',[],{input:[...patch,'*** End Patch',''].join('\n'),stdout:'inherit',stdio:['pipe','inherit','inherit']})
