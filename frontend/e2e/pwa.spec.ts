import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'
import { readdir, readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test.skip(
  !process.env.PWA_QA || !process.env.QA_USER || !process.env.QA_PASS,
  '专用测试账号，需本机安全上下文',
)
test.use({
  trace: 'off',
  screenshot: 'off',
  browserName: process.env.PWA_ENGINE === 'webkit' ? 'webkit' : 'chromium',
})

test('App 静态资源升级、认证后缓存隔离、离线提示和重新连接', async ({ page, context }) => {
  // Seed two namespaces before the App has registered a worker.
  await page.goto('/health')
  expect(await page.evaluate(() => window.isSecureContext)).toBe(true)
  await page.evaluate(async () => {
    await caches.open('day100-public-old')
    await caches.open('independent')
  })
  await page.goto('/?entry=iphone')
  await page.waitForFunction(() => !!navigator.serviceWorker.controller)
  const manifest = await page.request.get('/manifest.webmanifest')
  expect(manifest.headers()['content-type']).toContain('application/manifest+json')
  const data = await manifest.json()
  expect(data).toMatchObject({ id: '/', scope: '/', start_url: '/', display: 'standalone' })
  const worker = await page.request.get('/sw.js')
  expect(worker.headers()['content-type']).toContain('javascript')
  expect(worker.headers()['cache-control']).toContain('no-cache')
  for (const icon of data.icons) {
    const response = await page.request.get(icon.src)
    expect(response.ok()).toBe(true)
    expect(response.headers()['content-type']).toContain(icon.type)
  }
  const buckets = await page.evaluate(async () => await caches.keys())
  expect(buckets).toContain('independent')
  expect(buckets).not.toContain('day100-public-old')
  const current = buckets.find((b) => b.startsWith('day100-public-'))!
  expect(current).toMatch(/^day100-public-[a-f0-9]{20}$/)
  const paths = () =>
    page.evaluate(
      async (name) =>
        (await (await caches.open(name)).keys()).map((r) => new URL(r.url).pathname).sort(),
      current,
    )
  const before = await paths()
  expect(before).toContain('/offline.html')
  expect(before).toContain('/apple-touch-icon.png')
  expect(before.some((path) => path.startsWith('/assets/'))).toBe(true)
  expect(
    before.every((p) =>
      /^\/(offline\.html|apple-touch-icon\.png|icons\/[\w-]+\.png|icon\.svg|assets\/[\w-]+\.(css|js|woff2))$/.test(
        p,
      ),
    ),
  ).toBe(true)
  await page.locator('input[name=email]').fill(process.env.QA_USER!)
  await page.locator('input[name=password]').fill(process.env.QA_PASS!)
  const profile = page.waitForResponse((r) => r.url().endsWith('/api/v1/me') && r.ok())
  await page.getByRole('button', { name: '登录', exact: true }).click()
  expect((await profile).headers()['cache-control']).toContain('no-store')
  await expect(page.locator('.dock')).toBeVisible()
  await page.locator('.dock a[href="/assistant"]').click()
  await expect(page.getByLabel('输入问题')).toBeVisible()
  expect(await paths()).toEqual(before)
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
  await context.setOffline(true)
  expect(
    await page.evaluate(async () => {
      try {
        await fetch('/api/v1/me', { cache: 'no-store' })
        return false
      } catch {
        return true
      }
    }),
  ).toBe(true)
  await page.goto('/training')
  await expect(page.getByRole('heading', { name: '暂时无法连接' })).toBeVisible()
  await expect(page.locator('.pocket')).toHaveCount(0)
  expect(await paths()).toEqual(before)
  await context.setOffline(false)
  await page.getByRole('link', { name: '重新连接' }).click()
  await expect(page.locator('.dock')).toBeVisible()
  expect(new URL(page.url()).pathname).toBe('/training')
  await page.locator('.dock a[href="/mine"]').click()
  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page.locator('input[name=email]')).toBeVisible()
  expect(await paths()).toEqual(before)
})

test('已填表单保留到用户确认更新，再清理上一版缓存', async ({ page }) => {
  // Serve two revisions of the built worker on a temporary loopback origin only.
  const files = new Map<string, Buffer>()
  for (const folder of ['', 'icons/', 'assets/']) {
    for (const name of await readdir('dist/app/' + folder)) {
      if (/\.(?:js|css|png|svg|html|webmanifest)$/.test(name)) {
        files.set('/' + folder + name, await readFile('dist/app/' + folder + name))
      }
    }
  }
  const types: Record<string, string> = {
    html: 'text/html',
    js: 'application/javascript',
    css: 'text/css',
    svg: 'image/svg+xml',
    png: 'image/png',
    webmanifest: 'application/manifest+json',
  }
  let version = 'initial'
  const server = createServer((req, res) => {
    const pathname = new URL(req.url!, 'http://localhost').pathname
    if (pathname.startsWith('/api/')) {
      res.writeHead(401, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end('{}')
      return
    }
    const file = pathname === '/' ? '/index.html' : pathname
    const data = files.get(file)
    if (!data) {
      res.writeHead(404).end()
      return
    }
    res.writeHead(200, { 'Content-Type': types[file.split('.').pop()!], 'Cache-Control': 'no-cache' })
    res.end(
      file === '/sw.js'
        ? data.toString().replace(/prefix \+ '[a-f0-9]{20}'/, "prefix + '" + version + "'")
        : data,
    )
  })
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  try {
    const { port } = server.address() as AddressInfo
    await page.goto('http://127.0.0.1:' + port + '/?entry=iphone')
    await page.waitForFunction(() => !!navigator.serviceWorker.controller)
    const email = page.locator('input[name=email]')
    await email.fill('draft@example.invalid')
    version = 'upgraded'
    await page.evaluate(async () => {
      await (await navigator.serviceWorker.ready).update()
    })
    const apply = page.getByRole('button', { name: '更新并重新打开' })
    await expect(apply).toBeVisible()
    await expect(email).toHaveValue('draft@example.invalid')
    expect(await page.evaluate(() => caches.keys())).toContain('day100-public-initial')
    await Promise.all([page.waitForEvent('load'), apply.click()])
    await expect(email).toBeVisible()
    await expect(apply).toHaveCount(0)
    await expect.poll(() => page.evaluate(() => caches.keys())).toEqual(['day100-public-upgraded'])
  } finally {
    server.close()
    server.closeAllConnections()
  }
})
