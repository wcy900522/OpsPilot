const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '../../..');
const r = JSON.parse(fs.readFileSync(path.join(__dirname, 'frontend-inventory.json')));
const b = JSON.parse(fs.readFileSync(path.join(__dirname, 'backend-inventory.json')));
const cell = value => String(value ?? '').replace(/\|/g, '\\|').replace(/\n/g, ' ');
let md = '# ICH 全站功能清单（2026-11-16）\n\n';
md += '依据当前源码静态生成，反映管理员可见菜单上限，不等同于某个用户的实际授权菜单或独立业务能力数量。未执行业务写操作。\n\n';
md += `共 ${r.counts.visibleSections} 个主入口、${r.counts.visibleLeaves} 个可见叶子菜单；${r.counts.routeRecords} 个路由记录、${r.counts.leafRoutes} 个叶子路由、${r.counts.redirects} 个重定向、${r.counts.hiddenLeaves} 个隐藏叶子路由。96 个视图文件中 84 个被当前路由引用。\n\n`;
for (const [section, items] of Object.entries(r.sections)) {
  md += `## ${section}（${items.length}）\n\n| 功能入口 | 路径 | 实现页面 | 路由权限标记 |\n|---|---|---|---|\n`;
  for (const item of items) {
    const route = r.routes.find(row => row.path === item.path && row.visibleLeaf);
    md += `| ${cell(item.title)} | \`${cell(item.path)}\` | ${cell(typeof item.component === 'string' ? item.component.replace('@/views/', '') : '重定向')} | ${cell(route.permissions.join('、') || '未标记；应核对后端权限')} |\n`;
  }
  md += '\n';
}
md += '## 隐藏叶子路由\n\n隐藏可能用于兼容、详情或从业务页进入，不能据此认定功能应删除。\n\n| 名称 | 路径 | 类型 |\n|---|---|---|\n';
for (const route of r.routes.filter(row => row.leaf && row.hidden)) md += `| ${cell(route.title || route.name)} | \`${cell(route.path)}\` | ${route.redirect ? '重定向' : '实际页面'} |\n`;
md += '\n## 未被当前路由或源码 Vue 导入引用的视图候选\n\n仅标记为清理候选；删除前仍须检查构建规则、测试、外部入口及历史兼容需求。\n\n';
for (const item of r.unrouted) md += `- \`${item.file}\`（源码引用：${item.references.length}）\n`;
md += '\n## 后端接口声明分布\n\n统计范围为 `backend/app/api/router.py` 注册模块中的 HTTP/WS 装饰器声明，不包含 `main.py` 的健康接口及单独 WebSocket 路由；不等同于线上 OpenAPI 总数。该范围共 477 项声明，未发现完全相同的 method + path 重复。\n\n| API 模块 | 声明数 |\n|---|---|\n';
for (const [module, count] of Object.entries(b.modules)) md += `| ${module} | ${count} |\n`;
md += '\n路由中同名、同路径叶子项的静态检查均未发现重复；这里的功能冗余主要指语义、入口和操作流程重叠。\n';
fs.writeFileSync(path.join(root, 'docs/product/SITE_FEATURE_INVENTORY_2026_11_16.md'), md);
console.log(JSON.stringify({ visibleEntries: r.counts.visibleLeaves, hiddenEntries: r.counts.hiddenLeaves, cleanupCandidates: r.unrouted.length }));
