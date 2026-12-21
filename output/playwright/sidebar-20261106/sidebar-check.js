async page => {
 const checks=[],errors=[],metrics=[];
 page.on('pageerror',e=>errors.push(e.message));
 const check=(name,pass,detail)=>{checks.push({name,pass,detail});if(!pass)throw Error(name)};
 const sidebar=page.locator('.sidebar'),nav=sidebar.locator('.menu-container');
 const root=sidebar.locator('.el-menu-vertical');
 const group=name=>(["工作负载","网络","存储","配置中心"].includes(name)?sidebar.locator('.el-sub-menu[aria-label="容器平台"]'):sidebar).locator(`.el-sub-menu[aria-label="${name}"]`);
 const title=name=>group(name).locator(':scope > .el-sub-menu__title');
 const settle=()=>page.waitForTimeout(260);
 const dimensions=()=>page.evaluate(()=>{const s=document.querySelector('.sidebar'),n=s.querySelector('.menu-container'),b=s.querySelector('.logo');return {width:s.getBoundingClientRect().width,scroll:n.scrollHeight,client:n.clientHeight,x:n.scrollWidth,navWidth:n.clientWidth,brand:b.getBoundingClientRect().toJSON(),main:document.querySelector('.main-container').getBoundingClientRect().toJSON(),body:document.documentElement.scrollWidth}});
 try {
 await page.goto('http://127.0.0.1:5186/cmdb/accounts');
 await page.locator('.account-card').first().waitFor();await settle();
 const before=await dimensions();
 check('展开宽度保留224px',before.width===224);
 // Close active ancestors to exercise an entirely closed menu without changing defaults.
 for(const el of await root.locator(':scope > .el-sub-menu.is-opened > .el-sub-menu__title').all())await el.click();
 await settle();
 check('所有一级菜单可收起',await root.locator(':scope > .el-sub-menu.is-opened').count()===0);
 await sidebar.screenshot({path:'output/playwright/sidebar-20261106/after-closed.png'});
 await title('容器平台').click();await settle();
 check('一级行高42px',await title('容器平台').evaluate(el=>el.offsetHeight)===42);
 check('一级文字14px/500',await title('容器平台').evaluate(el=>getComputedStyle(el).fontSize==='14px'&&getComputedStyle(el).fontWeight==='500'));
 const second=await title('工作负载').evaluate(el=>({h:el.offsetHeight,p:parseFloat(getComputedStyle(el).paddingLeft)}));
 check('二级行高36px',second.h===36,second);
 check('二级较一级缩进22px',second.p-await title('容器平台').evaluate(el=>parseFloat(getComputedStyle(el).paddingLeft))===22);
 for(const [name,n] of [['工作负载',7],['网络',5],['存储',3],['配置中心',2]]) {
   await title(name).click();await settle();
   check(name+'展开且箭头同步旋转',await group(name).evaluate(el=>el.classList.contains('is-opened')&&getComputedStyle(el.querySelector(':scope > .el-sub-menu__title .el-sub-menu__icon-arrow')).transform==='matrix(-1, 0, 0, -1, 0, 0)'));
   const rows=await group(name).locator('.el-menu-item').evaluateAll(els=>els.map(el=>{const s=getComputedStyle(el),i=el.querySelector('.el-icon'),t=el.querySelector('span');const a=el.getBoundingClientRect(),b=t.getBoundingClientRect(),c=i.getBoundingClientRect();return {name:el.getAttribute('aria-label'),height:a.height,font:s.fontSize,padding:parseFloat(s.paddingLeft),icon:getComputedStyle(i).fontSize,baseline:Math.abs((b.top+b.bottom-c.top-c.bottom)/2),fits:b.right<=a.right-10}}));
   metrics.push({name,rows});
   check(name+'全部子菜单完整',rows.length===n);
   check(name+'三级行高34px/字体13px/图标16px',rows.every(x=>x.height===34&&x.font==='13px'&&x.icon==='16px'),rows);
   check(name+'统一缩进且文字完整居中',rows.every(x=>x.padding===second.p+22&&x.baseline<1&&x.fits),rows);
   await title(name).scrollIntoViewIfNeeded();
   await sidebar.screenshot({path:`output/playwright/sidebar-20261106/after-${name}.png`});
 }
 check('多个分组可以同时展开',await group('容器平台').locator('.el-sub-menu.is-opened').count()===4);
 await title('工作负载').scrollIntoViewIfNeeded();
 await sidebar.screenshot({path:'output/playwright/sidebar-20261106/after-expanded.png'});
 const after=await dimensions();
 check('品牌和主体位置保持稳定',before.brand.y===after.brand.y&&before.brand.height===after.brand.height&&before.main.x===after.main.x&&before.main.width===after.main.width);
 check('侧栏无横向滚动且内容不遮挡滚动条',after.x<=after.navWidth&&after.body<=1440,after);
 // Active / hover styles and actual router navigation.
 const pod=sidebar.locator('.el-menu-item[aria-label="Pod"]');
 await pod.click();await page.waitForURL('**/kubernetes/workloads/pods');await settle();
 check('原路由跳转和选中项正常',await pod.evaluate(el=>el.classList.contains('is-active')));
 const active=await pod.evaluate(el=>({bg:getComputedStyle(el).backgroundColor,color:getComputedStyle(el).color}));
 await pod.hover();await settle();
 check('Hover不会覆盖Active',await pod.evaluate((el,a)=>getComputedStyle(el).backgroundColor===a.bg&&getComputedStyle(el).color===a.color,active));
 const deployment=sidebar.locator('.el-menu-item[aria-label="Deployment"]');
 await deployment.hover();await settle();
 check('普通Hover与Active区分',await deployment.evaluate((el,a)=>getComputedStyle(el).backgroundColor!==a.bg,active));
 await page.reload();await pod.waitFor();await settle();
 check('刷新自动展开活动祖先分组',await group('容器平台').evaluate(el=>el.classList.contains('is-opened'))&&await group('工作负载').evaluate(el=>el.classList.contains('is-opened')));
 check('刷新活动项定位在导航视窗内',await pod.evaluate(el=>{const a=el.getBoundingClientRect(),b=document.querySelector('.menu-container').getBoundingClientRect();return a.top>=b.top&&a.bottom<=b.bottom}));
 for(const height of [520,720,900]) {
   await page.setViewportSize({width:1440,height});await settle();
   await nav.evaluate(el=>el.scrollTop=el.scrollHeight);
   const d=await dimensions();
   check(height+'高度导航独立滚动到底部',await nav.evaluate(el=>Math.abs(el.scrollHeight-el.clientHeight-el.scrollTop)<2));
   check(height+'高度品牌固定/无横向溢出',d.brand.y===0&&d.brand.height===56&&d.x<=d.navWidth);
   await sidebar.screenshot({path:`output/playwright/sidebar-20261106/after-bottom-${height}.png`});
 }
 await page.getByRole('button',{name:'折叠导航',exact:true}).click();await settle();
 check('收起宽度保留64px',(await dimensions()).width===64);
 check('收起图标居中',await root.locator(':scope > .el-sub-menu > .el-sub-menu__title').first().evaluate(el=>{const a=el.getBoundingClientRect(),i=el.querySelector('.el-icon').getBoundingClientRect();return Math.abs((a.left+a.right-i.left-i.right)/2)<1}));
 await root.locator(':scope > .el-sub-menu[aria-label="容器平台"] > .el-sub-menu__title').hover();
 await page.locator('.el-menu--popup:visible').first().waitFor();check('收起悬浮菜单保持可访问',await page.locator('.el-menu--popup:visible').first().isVisible());
 await page.mouse.move(600,300);
 await sidebar.screenshot({path:'output/playwright/sidebar-20261106/after-collapsed.png'});
 await page.getByRole('button',{name:'展开导航',exact:true}).click();await settle();
 check('恢复展开宽度及选中项',(await dimensions()).width===224&&await pod.evaluate(el=>el.classList.contains('is-active')));
 await page.setViewportSize({width:980,height:720});await settle();check('窄窗口沿用自动折叠行为',(await dimensions()).width===64);
 await page.setViewportSize({width:1440,height:900});await settle();
 await title('工作负载').click();await settle();
 const transition=await title('工作负载').locator('.el-sub-menu__icon-arrow').evaluate(el=>getComputedStyle(el).transitionDuration);
 check('箭头过渡200ms',transition==='0.2s',transition);
 await page.emulateMedia({reducedMotion:'reduce'});await settle();
 check('尊重系统减少动画偏好',await title('工作负载').locator('.el-sub-menu__icon-arrow').evaluate(el=>parseFloat(getComputedStyle(el).transitionDuration)<0.01));
 await page.emulateMedia({reducedMotion:'no-preference'});await settle();
 await page.evaluate(()=>document.querySelector('#app').__vue_app__.config.globalProperties.$pinia._s.get('auth').setUser({id:9002,username:'sidebar-viewer',role:'viewer',permissions:['k8s:read'],must_change_password:false}));
 await settle();
 check('原权限过滤保留：受限用户无访问授权和终端审计',await sidebar.locator('[aria-label="访问授权"], [aria-label="终端审计"]').count()===0);
 check('原权限过滤保留：容器资源菜单可访问',await sidebar.locator('[aria-label="Pod"]').count()===1);
 check('无脚本异常',errors.length===0,errors);
 }catch(e){return {checks,errors,metrics,failure:e.message,url:page.url()}}
 return {checks,errors,metrics,mockedRequests:true};
}
