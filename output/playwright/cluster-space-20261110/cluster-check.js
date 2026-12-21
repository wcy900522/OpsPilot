async(page)=>{
  const checks=[],errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
  const view='/kubernetes/overview';
  const open=async()=>{await page.goto('http://127.0.0.1:5191'+view);await page.locator('.orbit-node').first().waitFor()};
  await open();
  verify('五个资源域全部显示',await page.locator('.orbit-node').count()===5);
  verify('当前集群数量保持正确',JSON.stringify(await page.locator('.orbit-node>strong').allTextContents())===JSON.stringify(['6','12','39','40','16']));
  verify('Pod 数量独立显示',await page.locator('.orbit-pods b').textContent()==='137');
  verify('正常集群默认启用光流',await page.locator('.orbit-signal').count()===5&&await page.locator('.cluster-orbit').evaluate(el=>el.classList.contains('is-moving')));
  const signal=page.locator('.orbit-signal').first();
  const before=await signal.evaluate(el=>getComputedStyle(el).strokeDashoffset);
  await page.waitForTimeout(180);
  verify('光流实际随时间推进',await signal.evaluate(el=>getComputedStyle(el).strokeDashoffset)!==before);
  await page.getByRole('button',{name:'暂停动效',exact:true}).click();
  verify('暂停关闭所有持续动效',await page.locator('.orbit-signal').count()===0&&!await page.locator('.cluster-orbit').evaluate(el=>el.classList.contains('is-moving')));
  await page.getByRole('button',{name:'播放动效',exact:true}).click();
  await page.locator('.orbit-node').first().hover();
  verify('悬停高亮对应连线',await page.locator('.orbit-link.highlighted').count()===1);
  await page.locator('.orbit-node').nth(1).focus();
  verify('键盘聚焦高亮对应连线',await page.locator('.orbit-link.highlighted').count()===1);
  for(const [width,height] of [[1920,1080],[1440,1000],[1280,900],[1024,768],[768,1024],[390,844],[375,667]]){
    await page.setViewportSize({width,height});
    await page.locator('.cluster-orbit').scrollIntoViewIfNeeded();
    await page.waitForTimeout(80);
    await page.locator('.spatial-panel').screenshot({path:`output/playwright/cluster-space-20261110/cluster-${width}.png`});
    verify(`${width}px 场景无溢出或节点重叠`,await page.locator('.orbit-scene').evaluate(el=>{
      const scene=el.getBoundingClientRect(),rects=[...el.querySelectorAll('.orbit-node,.orbit-core,.orbit-pods')].map(e=>e.getBoundingClientRect());
      return rects.every(r=>r.left>=scene.left-.5&&r.right<=scene.right+.5&&r.top>=scene.top&&r.bottom<=scene.bottom)&&rects.every((a,i)=>rects.slice(i+1).every(b=>a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top));
    }));
    await page.locator('.spatial-panel').screenshot({path:`output/playwright/cluster-space-20261110/cluster-${width}.png`});
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.emulateMedia({reducedMotion:'reduce'});
  verify('系统减少动画时关闭光流和旋转',await page.locator('.orbit-signal').count()===0&&!await page.locator('.cluster-orbit').evaluate(el=>el.classList.contains('is-moving')));
  await page.emulateMedia({reducedMotion:'no-preference'});
  for(const mode of ['demo','reduced','work']){
    await page.evaluate(mode=>window.dispatchEvent(new StorageEvent('storage',{key:'ich-ui-motion',newValue:mode})),mode);
    await page.waitForFunction(mode=>mode==='demo'?document.querySelector('.cluster-orbit').classList.contains('is-demo'):mode==='reduced'?!document.querySelector('.cluster-orbit').classList.contains('is-moving'):document.querySelector('.cluster-orbit').classList.contains('is-moving'),mode);
    verify(`跟随驾驶舱 ${mode} 动效偏好`,await page.locator('.orbit-signal').count()===(mode==='reduced'?0:5));
  }
  await page.locator('.cluster-track button').nth(1).click();
  verify('不可用集群显示静态快照',await page.getByRole('button',{name:'静态快照',exact:true}).isDisabled()&&await page.locator('.orbit-signal').count()===0);
  await page.locator('.cluster-track button').nth(2).click();
  verify('已停用集群显示静态快照',await page.getByRole('button',{name:'静态快照',exact:true}).isDisabled()&&await page.locator('.orbit-signal').count()===0);
  await page.locator('.cluster-track button').nth(3).click();
  verify('受限节点数量和零 Pod 正确显示',await page.locator('.orbit-node>strong').first().textContent()==='受限'&&await page.locator('.orbit-pods b').textContent()==='0'&&await page.locator('.pod-matrix i').count()===0);
  await page.locator('.cluster-track button').first().click();
  const destinations=['nodes','namespaces','workloads/deployments','network/services','storage/persistentvolumeclaims'];
  for(let i=0;i<5;i++){
    await page.locator('.orbit-node').nth(i).click();
    await page.waitForURL(url=>url.pathname===`/kubernetes/${destinations[i]}`);
    verify(`${destinations[i]} 跳转保留集群上下文`,new URL(page.url()).searchParams.get('cluster_id')==='41');
    await open();
  }
  await page.evaluate(()=>{window.__fleetScenario='error'});
  await page.getByRole('button',{name:'刷新态势'}).click();
  await page.locator('.fleet-error').waitFor();
  verify('读取失败保留原集群快照',await page.locator('.orbit-node').count()===5);
  await page.evaluate(()=>{window.__fleetScenario='empty'});
  await page.getByRole('button',{name:'刷新态势'}).click();
  await page.getByText('当前账号没有可访问的 Kubernetes 集群',{exact:true}).waitFor();
  verify('无集群时不显示资源场景',await page.locator('.cluster-orbit').count()===0);
  verify('无脚本异常',errors.length===0);
  return {checks,errors,mockedApi:true,authenticatedProductionTested:false};
}
