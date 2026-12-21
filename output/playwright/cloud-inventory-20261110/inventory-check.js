async page=>{
const checks=[],errors=[];page.on('pageerror',e=>errors.push(e.message));
const verify=(name,pass,detail)=>{checks.push({name,pass,detail});if(!pass)throw Error(name)};
const drawer=page.locator('.el-drawer:visible');
const catalogRows=()=>drawer.locator('.el-table__body-wrapper .el-table__row');
const ready=async()=>page.waitForFunction(()=>[...document.querySelectorAll('.list-context')].some(e=>e.textContent.includes('当前页')));
const open=async()=>{await page.getByRole('button',{name:'资源类型目录',exact:true}).click();await drawer.waitFor();await catalogRows().first().waitFor()};
const search=async text=>{await drawer.getByRole('textbox',{name:'搜索资源类型目录',exact:true}).fill(text);await drawer.getByRole('textbox',{name:'搜索资源类型目录',exact:true}).press('Enter');await page.waitForTimeout(180)};
try{
await page.goto('http://127.0.0.1:5189/cloud-resource-center/domains');await ready();
verify('注册域名单独入口可访问',await page.getByRole('heading',{name:'注册域名',exact:true}).isVisible());
verify('注册域名专用筛选传到后端',await page.evaluate(()=>window.__inventoryRequests.some(r=>r.path==='/api/cloud-resource-center/resources'&&r.params.resource_type==='DOMAIN')));
verify('注册域名5项完整显示',await page.locator('.list-content > .el-table .el-table__body-wrapper .el-table__row').count()===5);
verify('类型列显示中文注册域名',await page.locator('.list-content > .el-table .el-table__body-wrapper .el-table__row').first().innerText().then(t=>t.includes('注册域名')));
await page.screenshot({path:'output/playwright/cloud-inventory-20261110/domains-1440.png'});
await page.evaluate(()=>document.querySelector('#app').__vue_app__.config.globalProperties.$router.push('/cloud-resource-center/dns'));await page.waitForTimeout(250);await ready();
verify('DNS托管域名与注册域名分开查询',await page.evaluate(()=>window.__inventoryRequests.some(r=>r.path==='/api/cloud-resource-center/resources'&&r.params.resource_type==='DNS')));
verify('DNS托管5项完整显示',await page.locator('.list-content > .el-table .el-table__body-wrapper .el-table__row').count()===5);
await open();
verify('类型目录保留零资源类型',(await drawer.innerText()).includes('零资源'));
verify('类型目录解释授权与未开通的区别',(await drawer.innerText()).includes('不代表服务未开通或权限完整'));
verify('目录首批分页为50项',await catalogRows().count()===50);
await search('ACS::VPC::RouteTable');
verify('支持搜索厂商原始类型',await catalogRows().count()===1);
verify('原始类型对应资源已发现',(await catalogRows().first().innerText()).includes('已发现资源'));
await catalogRows().first().getByRole('button',{name:'查看资源',exact:true}).click();await drawer.waitFor({state:'hidden'});await page.waitForTimeout(250);await ready();
verify('目录可跳转到对应云厂商和类型',new URL(page.url()).pathname==='/cloud-resource-center/resources'&&new URL(page.url()).searchParams.get('cloud_type')==='aliyun'&&!!new URL(page.url()).searchParams.get('resource_type'));
verify('目录跳转保留云账号范围',new URL(page.url()).searchParams.get('account_id')==='1');
verify('扩展资源列表有真实返回',await page.locator('.list-content > .el-table .el-table__body-wrapper .el-table__row').count()===1);
verify('扩展类型显示中文厂商名称',!(await page.locator('.list-content > .el-table .el-table__body-wrapper .el-table__row').first().innerText()).includes('ALIYUN::'));
await open();await search('ACS::');
verify('目录包含大量零资源类型',await catalogRows().getByText('本次未发现',{exact:true}).count()>0);
const zero=catalogRows().filter({has:page.getByText('本次未发现',{exact:true})}).first();
verify('真实空结果显示0',await zero.locator('td').nth(4).innerText()==='0');
await page.setViewportSize({width:1440,height:900});await page.screenshot({path:'output/playwright/cloud-inventory-20261110/type-catalog-1440.png'});
await search('');
await drawer.locator('.catalog-filters .el-select').nth(0).click();await page.getByRole('option',{name:'volcengine',exact:true}).click();
await drawer.locator('.catalog-filters .el-select').nth(1).click();await page.getByRole('option',{name:'服务未开通',exact:true}).click();await page.waitForTimeout(220);
verify('未开通服务的类型依然保留',await catalogRows().count()===50);
verify('未开通数量为未知不是0',await catalogRows().first().locator('td').nth(4).innerText()==='—');
verify('未开通状态准确',await catalogRows().first().innerText().then(t=>t.includes('服务未开通')));
for(const width of [980,390]){await page.setViewportSize({width,height:width===390?844:900});await page.waitForTimeout(250);verify('目录 '+width+'px无整页横向溢出',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('.el-drawer__body').scrollWidth<=document.querySelector('.el-drawer__body').clientWidth+1));await page.screenshot({path:`output/playwright/cloud-inventory-20261110/type-catalog-${width}.png`});}
await drawer.locator('.el-drawer__close-btn').click();await drawer.waitFor({state:'hidden'});
await page.setViewportSize({width:1440,height:900});
await page.goto('http://127.0.0.1:5189/cloud-resource-center/resources');await ready();await open();
await search('service::cvm');
verify('官方SDK服务目录显示尚未接入',await catalogRows().first().innerText().then(t=>t.includes('尚未接入')));
verify('未接入的目录不伪造资源跳转',await catalogRows().getByRole('button',{name:'查看资源',exact:true}).count()===0);
verify('未接入目录数量保持未知',await catalogRows().first().locator('td').nth(4).innerText()==='—');
await drawer.locator('.el-drawer__close-btn').click();await drawer.waitFor({state:'hidden'});
await page.goto('http://127.0.0.1:5189/cloud-resource-center/resources?scenario=error');await ready();await page.getByRole('button',{name:'资源类型目录',exact:true}).click();await drawer.waitFor();await drawer.getByText('资源类型目录读取失败，请重试。',{exact:true}).waitFor();
verify('目录读取失败显示真实错误',await drawer.getByText('资源类型目录读取失败，请重试。',{exact:true}).isVisible());
verify('失败不会沿用旧目录',await catalogRows().count()===0);
verify('无页面脚本异常',errors.length===0,errors);
}catch(e){return {checks,errors,failure:e.message,url:page.url()}}
return {checks,errors,mockedRequests:true};
}
