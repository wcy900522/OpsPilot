export const types={general:'通用文档',deployment:'部署手册',incident:'故障处理',change:'变更方案',postmortem:'故障复盘',architecture:'架构说明',configuration:'配置说明',operations:'运维手册',backup:'备份恢复'}
export const states={draft:'草稿',published:'已发布',archived:'已归档',deleted:'回收站'}
export const roles={admin:'空间管理员',publisher:'文档发布者',editor:'文档编辑者',reader:'文档阅读者'}
export const time=value=>value?new Date(value).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'—'
export function treeFolders(rows){const map=new Map(rows.map(x=>[x.id,{...x,children:[]}])) ;const result=[];for(const item of map.values()){if(item.parent_id&&map.has(item.parent_id))map.get(item.parent_id).children.push(item);else result.push(item)}return result}
export function attachmentId(url){return /^\/api\/knowledge\/attachments\/([a-f0-9]{32})$/.exec(url||'')?.[1]}
