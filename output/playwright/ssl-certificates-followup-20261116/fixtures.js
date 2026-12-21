async (page) => {
  const user = { id: 9001, username: 'ssl-ui-review', role: 'admin', permissions: [], must_change_password: false };
  await page.addInitScript(user => {
    sessionStorage.setItem('opspilot_token', 'ssl-fixture-only');
    sessionStorage.setItem('opspilot_user', JSON.stringify(user));
  }, user);
  const now = Date.now();
  const fixture = {
    reads: 0,
    row: {
      id: 1, domain: 'example.com', port: 443, name: '官网证书', owner: '证书负责人', notes: '',
      enabled: true, warning_days: 30, critical_days: 7, check_interval_hours: 6,
      status: 'warning', probe_status: 'ok', days_remaining: 20,
      subject: 'CN=example.com', issuer: 'CN=Example CA', serial_number: '1234',
      fingerprint: 'a'.repeat(64), san_domains: ['example.com', 'www.example.com'],
      not_before: new Date(now - 60 * 86400000).toISOString(),
      not_after: new Date(now + 20 * 86400000).toISOString(), verified: true, verification_error: null,
      last_error: null, notification_error: null, last_notified_at: null,
      last_checked_at: new Date(now).toISOString(), last_success_at: new Date(now).toISOString(),
      next_check_at: new Date(now + 6 * 3600000).toISOString(),
      created_at: new Date(now).toISOString(), updated_at: new Date(now).toISOString(),
    },
  };
  await page.unroute('**/api/**');
  await page.route('**/api/**', async route => {
    const url = route.request().url();
    const path = url.split('?')[0].replace(/^https?:\/\/[^/]+/, '');
    const send = (data, status = 200) => route.fulfill({
      status, contentType: 'application/json',
      body: JSON.stringify({ code: status === 200 ? 0 : status, message: status === 200 ? 'ok' : '模拟详情读取失败', data }),
    });
    if (path === '/api/auth/me') return send(user);
    if (path === '/api/monitoring/certificates/1') {
      fixture.reads += 1;
      const scenario = await page.evaluate(() => window.__sslScenario || {});
      const row = { ...fixture.row, ...(scenario.row || {}) };
      if (scenario.delay) await page.waitForTimeout(scenario.delay);
      return scenario.fail ? send(null, 503) : send(row);
    }
    if (path === '/api/monitoring/certificates') {
      const hidden = await page.evaluate(() => window.__sslScenario?.hideList === true);
      const items = hidden || url.includes('keyword=missing') ? [] : [fixture.row];
      return send({ items, total: items.length, page: 1, page_size: 20, pages: items.length });
    }
    return send([]);
  });
  await page.goto('http://127.0.0.1:5176/monitoring/certificates');
  return { fixtureOnly: true };
}
