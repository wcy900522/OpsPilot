async page => {
  const checks = [], errors = [], layouts = [];
  page.on('pageerror', error => errors.push(error.message));
  const check = (name, pass, detail) => {
    checks.push({name, pass, ...(detail ? {detail} : {})});
    if (!pass) throw new Error(name);
  };
  const settled = () => page.waitForFunction(() =>
    [...document.querySelectorAll('.query-feedback')].every(node => node.getAttribute('aria-busy') === 'false'));
  const visit = async path => {
    await page.goto('http://127.0.0.1:5184' + path);
    await page.locator('.ui-workbench').waitFor();
    await settled();
  };
  const card = name => page.locator('.account-card').filter({has: page.locator('.ac-name', {hasText: name})});
  try {
    await visit('/cmdb/accounts');
    check('账号数量口径：云端5项与库存6项分别展示',
      await card('阿里云核对').locator('.ac-metric-value').first().innerText() === '5'
      && (await card('阿里云核对').innerText()).includes('保留库存 6 项'));
    check('真实零值保留为0', await card('腾讯云真实零值').locator('.ac-metric-value').first().innerText() === '0');
    check('失败显示未知且保留22项库存',
      await card('UCloud读取失败').locator('.ac-metric-value').first().innerText() === '—'
      && (await card('UCloud读取失败').innerText()).includes('保留库存 22 项'));
    check('部分成功明确标注', (await card('火山云部分读取').innerText()).includes('已获取资源（部分）'));
    check('执行中显示未知', await card('同步执行中').locator('.ac-metric-value').first().innerText() === '—');
    check('尚未同步时间明确', (await card('尚未同步账号').innerText()).includes('尚未同步'));
    await card('UCloud读取失败').locator('.ac-inventory-note a').click();
    await page.waitForURL('**/cmdb/sync-tasks?account_id=11');
    await settled();
    check('账号跳转携带筛选参数', new URL(page.url()).searchParams.get('account_id') === '11');
    await page.waitForFunction(() => window.__syncRequests.some(r => r.path === '/api/sync-tasks' && r.params.account_id === '11'));
    check('账号筛选传递后端', await page.locator('.el-table__row').count() === 2);
    await page.evaluate(() => document.querySelector('#app').__vue_app__.config.globalProperties.$router.push('/cmdb/sync-tasks?account_id=7'));
    await page.waitForFunction(() => window.__syncRequests.some(r => r.path === '/api/sync-tasks' && r.params.account_id === '7'));
    await settled();
    check('同一页面切换账号查询生效', await page.locator('.el-table__row').count() === 1
      && (await page.locator('.el-table__row').innerText()).includes('华为云范围核对'));

    await visit('/cmdb/sync-tasks');
    const table = page.locator('.el-table__body-wrapper');
    const row = id => table.locator('.el-table__row').filter({has: page.locator('td:first-child .cell', {hasText: String(id)})});
    for (const [id, expected] of [[106, '—'], [105, '0'], [104, '—'], [103, '—']]) {
      check('任务' + id + '资源数显示' + expected, (await row(id).locator('td').nth(5).innerText()).trim() === expected);
    }
    check('未开通范围使用提示样式', await row(108).locator('.scope-cell').count() === 1);
    await row(108).locator('.error-cell').click();
    const drawer = page.locator('.el-drawer');
    await drawer.waitFor();
    check('成功任务可查看扫描范围与厂商原生区域', (await drawer.innerText()).includes('中国-香港 [ap-southeast-1]'));
    check('范围提示不显示失败明细', !(await drawer.innerText()).includes('失败明细'));
    check('未接入产品提示保留库存', (await drawer.innerText()).includes('接口暂未接入，保留历史库存'));
    await drawer.locator('.el-drawer__close-btn').click();
    await drawer.waitFor({state: 'hidden'});
    await row(107).locator('.error-cell').click();
    await drawer.waitFor();
    check('部分失败分别展示失败与范围', (await drawer.innerText()).includes('失败明细')
      && (await drawer.innerText()).includes('扫描范围与提示'));
    check('权限错误不会被解释为零资源', (await drawer.innerText()).includes('不能据此认定资源为零'));
    await drawer.locator('.el-drawer__close-btn').click();
    await drawer.waitFor({state: 'hidden'});
    await row(102).locator('.error-cell').click();
    await drawer.waitFor();
    check('历史错误兼容展示', (await drawer.innerText()).includes('旧任务原始错误'));
    await drawer.locator('.el-drawer__close-btn').click();
    await drawer.waitFor({state: 'hidden'});
    for (const path of ['/cmdb/accounts', '/cmdb/sync-tasks']) {
      await visit(path);
      for (const width of [1440, 980, 390]) {
        await page.setViewportSize({width, height: width === 390 ? 844 : 900});
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        const size = await page.evaluate(() => ({document: document.documentElement.scrollWidth,
          content: document.querySelector('.content').scrollWidth, client: document.querySelector('.content').clientWidth}));
        layouts.push({path, width, ...size});
        check(path + ' ' + width + 'px无页面溢出', size.document <= width && size.content <= size.client + 1, size);
        if (width !== 980) await page.screenshot({path: 'output/playwright/cloud-sync-20261106/' + path.split('/').at(-1) + '-' + width + '.png'});
      }
      for (const scenario of ['empty', 'error', 'forbidden']) {
        await visit(path + '?scenario=' + scenario);
        check(path + ' ' + scenario + '状态明确', scenario === 'empty'
          ? await page.locator('.query-feedback__error').count() === 0
          : await page.locator('.query-feedback__error').first().isVisible());
        check(path + ' ' + scenario + '不展示旧结果', await page.locator('.account-card, .el-table__row').count() === 0);
      }
    }
    check('页面无脚本异常', errors.length === 0);
  } catch (error) {
    return {checks, errors, layouts, failure: error.message, url: page.url()};
  }
  return {checks, errors, layouts};
}
