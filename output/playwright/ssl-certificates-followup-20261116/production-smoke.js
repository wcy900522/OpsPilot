async (page) => {
  const live = await page.context().newPage();
  const errors = [];
  live.on('pageerror', error => errors.push(error.message));
  await live.setViewportSize({ width: 1440, height: 960 });
  await live.goto('http://129.211.221.190/monitoring/certificates');
  await live.waitForURL('**/login?redirect=**');
  await live.locator('input').first().waitFor();
  const ready = await live.request.get('http://129.211.221.190/api/health/ready');
  const detail = await live.request.get('http://129.211.221.190/api/monitoring/certificates/1');
  if (ready.status() !== 200 || detail.status() !== 401) throw new Error('Production health/authorization failure');
  await live.screenshot({ path: 'output/playwright/ssl-certificates-followup-20261116/production-login-1440.png', animations: 'disabled' });
  if (errors.length) throw new Error(errors.join('\n'));
  await live.close();
  return { publicEntry: true, loginRedirect: true, ready: true, detailRequiresAuthentication: true, pageErrors: errors };
}
