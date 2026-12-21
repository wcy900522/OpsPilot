import assert from 'node:assert/strict'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'
import { preview } from 'vite'

const live = process.argv[2] === 'live'
const out = resolve(process.argv[3] || '../output/playwright/login-flow')
await mkdir(out, { recursive: true })
const origin = live ? 'http://129.211.221.190' : 'http://127.0.0.1:18343'
const server = live ? null : await preview({ configFile: false, build: { outDir: resolve(process.argv[2] || 'dist') },
  preview: { host: '127.0.0.1', port: 18343, strictPort: true } })
const result = { live, errors: [], screens: [], passed: false }
let browser
try {
  browser = await chromium.launch({ args: ['--no-proxy-server', '--host-resolver-rules=MAP 129.211.221.190 127.0.0.1', '--renderer-process-limit=1'] })
  const context = await browser.newContext({ reducedMotion: 'no-preference' })
  context.on('page', page => {
    page.setDefaultTimeout(12000)
    page.on('console', m => { if (m.type() === 'error') result.errors.push(m.text()) })
    page.on('pageerror', e => result.errors.push(e.message))
    page.on('response', r => { if (r.status() >= 400) result.errors.push(r.status()) })
    page.on('request', r => { if (new URL(r.url()).pathname.startsWith('/api/')) result.errors.push('unexpected API request') })
  })
  const page = await context.newPage()
  const toggle = page.locator('.insight-footer .appearance-button')
  const canvas = page.locator('.login-flow')
  const sample = () => canvas.evaluate(c => {
    const ctx = c.getContext('2d')
    let hash = 0
    const counts = []
    for (const y of [0, Math.floor(c.height * 0.78)]) {
      const { data } = ctx.getImageData(0, y, c.width, Math.floor(c.height * 0.22))
      let count = 0
      for (let i = 3; i < data.length; i += 4) {
        if (data[i] > 15) count++
        hash = (hash * 31 + data[i] + data[i - 2]) | 0
      }
      counts.push(count)
    }
    return { hash, counts, palette: getComputedStyle(c).getPropertyValue('--flow-pulse').trim() }
  })
  await page.goto(origin + '/login')
  await toggle.waitFor()
  assert.equal(await page.locator('.appearance-button').count(), 1)
  for (const [width, height] of [[1440, 900], [1920, 1080], [1024, 768], [901, 768], [812, 375], [390, 844], [350, 720], [320, 640]]) {
    await page.setViewportSize({ width, height })
    for (const theme of ['dark', 'light']) {
      if (await page.locator('html').getAttribute('data-theme') !== theme) await toggle.click()
      await page.waitForFunction(t => document.documentElement.dataset.theme === t, theme)
      await page.evaluate(() => document.fonts.ready)
      await page.waitForTimeout(480)
      const geometry = await page.evaluate(() => {
        const rect = sel => document.querySelector(sel).getBoundingClientRect()
        const b = rect('.appearance-button'), tag = rect('.insight-footer > span:last-of-type'), c = rect('canvas')
        return { right: b.left >= tag.right && b.right <= innerWidth, aligned: Math.abs(b.y+b.height/2-tag.y-tag.height/2) < 1,
          overflow: document.documentElement.scrollWidth-innerWidth, full: c.x === 0 && c.y === 0 && c.width === innerWidth && c.height === innerHeight,
          hit: document.elementFromPoint(b.x+22, b.y+22)?.closest('button') === document.querySelector('.appearance-button') }
      })
      const a = await sample()
      await page.waitForTimeout(260)
      const b = await sample()
      const screen = { width, theme, ...geometry, ...a, moving: a.hash !== b.hash }
      result.screens.push(screen)
      await page.screenshot({ path: resolve(out, `${theme}-${width}.png`) })
      assert(geometry.right && geometry.aligned && geometry.full && geometry.hit && !geometry.overflow, JSON.stringify(screen))
      assert(a.counts.every(n => n > width) && screen.moving, JSON.stringify(screen))
      assert.equal(a.palette, theme === 'light' ? '#0369a1' : '#b4f9f2')
    }
  }
  await page.reload()
  await toggle.waitFor()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.waitForSelector('html[data-motion-active=false]')
  await page.waitForTimeout(150)
  const frozen = await sample()
  await page.waitForTimeout(300)
  assert.deepEqual(await sample(), frozen)
  await toggle.press('Enter')
  await page.waitForSelector('html[data-theme=dark]')
  assert.notEqual((await sample()).hash, frozen.hash)
  const second = await context.newPage()
  await second.goto(origin + '/login')
  await second.locator('.appearance-button').press('Space')
  await page.waitForSelector('html[data-theme=light]')
  await second.close()
  await page.goto(origin + '/cmdb/assets')
  await toggle.waitFor()
  assert.equal(new URL(page.url()).searchParams.get('redirect'), '/cmdb/assets')
  assert.deepEqual(result.errors, [])
  result.passed = true
  console.log(result.screens.length, 'screens passed, keyboard, tab sync, reduced motion, redirect OK')
} finally {
  await browser?.close()
  server?.httpServer.close()
  await writeFile(resolve(out, 'checks.json'), JSON.stringify(result, null, 2))
}
