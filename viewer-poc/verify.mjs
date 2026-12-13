import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import { setTimeout as delay } from 'node:timers/promises'
import { chromium } from 'playwright'

const endpoint = 'http://127.0.0.1:4178'
const output = '../data/viewer-poc-evidence'
// Serve .nii.gz as file bytes, with no Content-Encoding header for the browser to decode.
const server = spawn(process.env.PYTHON || 'python', ['-m', 'http.server', '4178', '--bind', '127.0.0.1', '--directory', 'dist'])
await mkdir(output, { recursive: true })
let browser
try {
  let started = false
  for (let attempt = 0; attempt < 50; attempt++) {
    try {
      started = (await fetch(endpoint)).ok
    } catch {
      // Wait for the static preview server to bind.
    }
    if (started) break
    await delay(100)
  }
  assert(started, 'Static preview did not start. Run npm run build first.')
  browser = await chromium.launch({
    channel: process.env.PLAYWRIGHT_CHANNEL || 'msedge',
    args: ['--enable-webgl', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  })
  const records = []
  for (const viewer of ['niivue', 'cornerstone']) {
    const page = await browser.newPage({ viewport: { width: 1000, height: 800 } })
    page.on('console', message => {
      if (message.type() === 'error') console.error(viewer, message.text())
    })
    page.on('pageerror', error => console.error(viewer, error))
    await page.goto(`${endpoint}?viewer=${viewer}`)
    await page.waitForFunction(() => document.querySelector('#status').matches('[data-ready], [data-error]'), {
    }, { timeout: 45000 })
    const status = page.locator('#status')
    assert.equal(await status.getAttribute('data-ready'), 'true', await status.textContent())
    const viewport = page.locator('#viewport')
    const screenshot = async () => {
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
      return viewport.screenshot({ animations: 'disabled' })
    }
    const planes = []
    for (const plane of ['axial', 'coronal', 'sagittal']) {
      await page.locator(`[data-plane="${plane}"]`).click()
      assert.equal(await page.locator(`[data-plane="${plane}"]`).getAttribute('aria-pressed'), 'true')
      const before = await screenshot()
      await writeFile(`${output}/${viewer}-${plane}.png`, before)
      await page.getByRole('button', { name: 'Next slice' }).click()
      assert.notDeepEqual(await screenshot(), before, `${viewer}: ${plane} slice did not change`)
      await page.getByRole('button', { name: 'Previous slice' }).click()
      const withOverlay = await screenshot()
      await page.getByRole('checkbox', { name: 'Expert mask' }).uncheck()
      const withoutOverlay = await screenshot()
      await writeFile(`${output}/${viewer}-${plane}-no-overlay.png`, withoutOverlay)
      assert.notDeepEqual(withOverlay, withoutOverlay, `${viewer}: ${plane} mask toggle did not change the image`)
      await page.getByRole('checkbox', { name: 'Expert mask' }).check()
      planes.push(plane)
    }
    records.push({ viewer, readyMs: Number(await status.getAttribute('data-load-ms')), planes })
    await page.close()
  }
  const report = { browser: browser.version(), renderer: 'Chromium SwiftShader', records }
  await writeFile(`${output}/browser-results.json`, JSON.stringify(report, null, 2))
  console.log(JSON.stringify(report, null, 2))
} finally {
  await browser?.close()
  server.kill()
}
