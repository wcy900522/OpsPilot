async(page)=>{
  const checks=[],errors=[],failures=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('requestfailed',r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
  const verify=(name,pass)=>{checks.push({name,pass});if(!pass)throw new Error(name)};
  await page.goto('http://127.0.0.1:5190/login');
  await page.getByRole('heading',{name:'登录控制台',exact:true}).waitFor();
  verify('背景为不可交互的装饰层',await page.locator('.login-backdrop').evaluate(el=>el.getAttribute('aria-hidden')==='true'&&getComputedStyle(el).pointerEvents==='none'));
  verify('背景包含云、集群与服务器拓扑',await page.locator('.infrastructure-map use').count()===7);
  for(const [width,height] of [[1920,1080],[1440,900],[1366,768],[980,720],[820,720],[390,844],[375,667],[844,390]]){
    await page.setViewportSize({width,height});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    verify(`${width}x${height} 无横向溢出`,await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.body.scrollWidth<=innerWidth));
    const button=page.getByRole('button',{name:'登录',exact:true});
    await button.scrollIntoViewIfNeeded();
    verify(`${width}x${height} 登录按钮可操作`,await button.isVisible()&&await button.isEnabled());
    verify(`${width}x${height} 表单位于背景上方`,await button.evaluate(el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}));
    await page.screenshot({path:`output/playwright/login-background-20261110/login-${width}x${height}.png`,fullPage:true});
  }
  await page.setViewportSize({width:1440,height:900});
  await page.getByRole('button',{name:'登录',exact:true}).click();
  await page.getByText('请输入密码',{exact:true}).waitFor();
  verify('空密码校验正常',await page.getByText('请输入密码',{exact:true}).isVisible());
  const password=page.getByRole('textbox',{name:'密码',exact:true});
  await password.fill('preview-only');
  await password.focus();
  verify('键盘可聚焦密码框',await password.evaluate(el=>document.activeElement===el));
  await password.fill('');
  await page.emulateMedia({reducedMotion:'reduce'});
  verify('减少动态效果时关闭背景动画',await page.locator('.signal-packets,.node-aura').evaluateAll(els=>els.every(el=>getComputedStyle(el).animationName==='none')));
  await page.emulateMedia({reducedMotion:'no-preference'});
  verify('正常模式保留轻量流光动画',await page.locator('.signal-packets').evaluate(el=>getComputedStyle(el).animationName.includes('link-flow')));
  verify('无脚本异常',errors.length===0);
  verify('无资源请求失败',failures.length===0);
  return {checks,errors,failures,authenticatedBusinessFlowsTested:false};
}
