async (page) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.clock.install();
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.reload();
  await page.getByRole('button', { name: 'example.com', exact: true }).waitFor();
  await page.evaluate(() => { window.__sslScenario = { row: { owner: '最新负责人' } }; });
  await page.getByRole('button', { name: 'example.com', exact: true }).click();
  const drawer = page.locator('.el-drawer');
  await drawer.getByText('最新负责人', { exact: true }).waitFor();
  await page.screenshot({ path: 'output/playwright/ssl-certificates-followup-20261116/details-1440.png', animations: 'disabled' });

  await page.evaluate(() => { window.__sslScenario = { hideList: true, row: { owner: '后台更新负责人' } }; });
  await page.clock.fastForward(61000);
  await drawer.getByText('后台更新负责人', { exact: true }).waitFor();
  if (await page.locator('.domain-link').count()) throw new Error('List fixture should be empty');

  await page.evaluate(() => { window.__sslScenario = { hideList: true, fail: true }; });
  await page.clock.fastForward(61000);
  await drawer.getByRole('alert').waitFor();
  await drawer.getByText('数据不完整', { exact: true }).waitFor();
  await page.screenshot({ path: 'output/playwright/ssl-certificates-followup-20261116/detail-error-1440.png', animations: 'disabled' });
  await page.evaluate(() => { window.__sslScenario = { hideList: true, row: { owner: '重试成功负责人' } }; });
  await drawer.getByRole('button', { name: '重新读取' }).click();
  await drawer.getByText('重试成功负责人', { exact: true }).waitFor();
  if (await drawer.getByRole('alert').count()) throw new Error('Detail error should clear after retry');
  await page.clock.fastForward(4000);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: 'output/playwright/ssl-certificates-followup-20261116/details-390.png', animations: 'disabled' });
  const bounds = await drawer.boundingBox();
  if (!bounds || bounds.width > 390 || bounds.x < -1) throw new Error('Mobile drawer overflows viewport');
  if (errors.length) throw new Error(errors.join('\n'));
  return { freshDetailOnOpen: true, refreshWhenMissingFromList: true, explicitReadFailure: true,
    retryRestoresDetail: true, mobileDrawerFits: true, pageErrors: errors };
}
