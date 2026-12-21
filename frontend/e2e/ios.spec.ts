import { test, devices, expect, type Page } from '@playwright/test'
import type { Run } from '../app/src/types'

// Opt-in, using the isolated demo with synthetic data. Desktop WebKit is not an iOS device.
test.skip(
  !process.env.IOS_QA ||
    !process.env.PHONE_DEMO ||
    !process.env.FIT_QA_USER ||
    !process.env.FIT_QA_PASS,
  '需要专用手机测试实例和本地 WebKit',
)
test.use({
  ...devices['iPhone 15 Pro Max'],
  browserName: 'webkit',
  channel: undefined,
  trace: 'off',
  screenshot: 'off',
})

const entry = '/?entry=iphone'
const tab = (p: Page, name: string) => p.locator('.dock').getByRole('link', { name, exact: true }).tap()
async function snapshot(p: Page, name: string) {
  if (process.env.IOS_SCREENSHOTS)
    await p.screenshot({ path: '../.local/ios/' + name + '.png', animations: 'disabled', scale: 'css' })
}
async function login(p: Page) {
  await expect(p.locator('input[name=email]')).toHaveValue('')
  await p.locator('input[name=email]').fill(process.env.FIT_QA_USER!)
  await p.locator('input[name=password]').fill(process.env.FIT_QA_PASS!)
  await p.getByRole('button', { name: '登录', exact: true }).tap()
  await expect(p.locator('.app-mode')).toHaveCount(0)
  await expect(p.getByText('今日行动', { exact: true })).toBeVisible()
}
async function fits(p: Page) {
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
  ).toBeLessThanOrEqual(0)
}
async function insets(p: Page, top: number, bottom: number, side = 0) {
  await p.evaluate(
    ([t, b, s]) => {
      for (const [name, amount] of Object.entries({ top: t, bottom: b, left: s, right: s }))
        document.documentElement.style.setProperty('--safe-' + name, amount + 'px')
    },
    [top, bottom, side],
  )
}
test('WebKit 登录续期、横竖屏与模拟安全区、键盘和退出', async ({ page, context }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.name))
  const storeable = new Set<string>()
  page.on('response', (r) => {
    const url = new URL(r.url())
    if (url.pathname.startsWith('/api/') && !r.headers()['cache-control']?.includes('no-store'))
      storeable.add(url.pathname)
  })
  await page.goto(entry)
  expect(await page.evaluate(() => window.isSecureContext)).toBe(false)
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute(
    'href',
    '/apple-touch-icon.png',
  )
  await expect(page.locator('.install-info summary')).toBeVisible()
  await fits(page)
  await snapshot(page, 'login')
  await page.locator('.install-info summary').tap()
  await expect(page.locator('.install-info ol')).toContainText('作为网页 App 打开')
  await page.locator('.install-info summary').tap()
  await login(page)
  const before = (await context.cookies()).find((c) => c.name === 'day_refresh')
  expect(before?.httpOnly).toBe(true)
  expect(before?.sameSite).toBe('Strict')
  expect(before?.path).toBe('/api/v1/auth')
  const refresh = page.waitForResponse((r) => r.url().endsWith('/auth/refresh') && r.status() === 200)
  await page.reload()
  await refresh
  await expect(page.locator('.dock')).toBeVisible()
  await expect(page.locator('.app-mode')).toHaveCount(0)
  const after = (await context.cookies()).find((c) => c.name === 'day_refresh')
  expect(!!after && after.value !== before?.value).toBe(true)
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
  await page.setViewportSize({ width: 430, height: 932 })
  await insets(page, 59, 34)
  await fits(page)
  await expect
    .poll(() => page.locator('.app-heading').evaluate((e) => e.getBoundingClientRect().top))
    .toBeGreaterThanOrEqual(59)
  expect(
    await page
      .locator('.dock a')
      .first()
      .evaluate((e) => e.getBoundingClientRect().bottom),
  ).toBeLessThanOrEqual(932 - 34)
  await snapshot(page, 'today')
  await tab(page, 'AI 助手')
  const input = page.getByLabel('输入问题')
  await expect(input).toHaveCSS('font-size', '16px')
  await input.tap()
  await page.evaluate(() => {
    Object.defineProperty(visualViewport!, 'height', { value: 465, configurable: true })
    Object.defineProperty(visualViewport!, 'offsetTop', { value: 20, configurable: true })
    visualViewport!.dispatchEvent(new Event('resize'))
  })
  await expect(page.locator('.dock')).toBeHidden()
  await expect
    .poll(() =>
      page.locator('.coach-input').evaluate((e) => Math.round(e.getBoundingClientRect().bottom)),
    )
    .toBe(485)
  await input.fill('中文输入检查')
  await input.blur()
  await page.evaluate(() => {
    Reflect.deleteProperty(visualViewport!, 'height')
    Reflect.deleteProperty(visualViewport!, 'offsetTop')
    visualViewport!.dispatchEvent(new Event('resize'))
  })
  await expect(page.locator('.dock')).toBeVisible()
  await expect(input).toHaveValue('中文输入检查')
  await fits(page)
  await tab(page, '训练')
  await page.setViewportSize({ width: 932, height: 430 })
  await insets(page, 0, 21, 59)
  await page.getByRole('button', { name: '教程', exact: true }).tap()
  await page.locator('.read-list button').first().tap()
  const modal = page.getByRole('dialog')
  await expect(modal.locator('.reading-text')).toBeVisible()
  await fits(page)
  await expect
    .poll(() =>
      modal.evaluate((el) => {
        const r = el.getBoundingClientRect()
        return r.x >= 59 && r.right <= innerWidth - 59 && r.y >= 0 && r.bottom <= innerHeight + 1
      }),
    )
    .toBe(true)
  await snapshot(page, 'landscape')
  await page.getByRole('button', { name: '关闭', exact: true }).tap()
  await page.setViewportSize({ width: 430, height: 739 })
  await insets(page, 0, 0)
  await tab(page, '我的')
  await page.getByRole('button', { name: '退出登录' }).tap()
  await expect(page.locator('[name=email]')).toHaveValue('')
  expect((await context.cookies()).some((c) => c.name === 'day_refresh')).toBe(false)
  await page.reload()
  await expect(page.locator('[name=email]')).toBeVisible()
  expect(storeable.size).toBe(0)
  expect(errors).toEqual([])
})

test('真实本机模型、SSE 断线续传与训练表', async ({ page }) => {
  test.skip(!process.env.IOS_LIVE, '需要已启动的本机模型和明确启用问答测试')
  test.setTimeout(180000)
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.name))
  await page.goto(entry)
  await login(page)
  await tab(page, 'AI 助手')
  const ask = page.getByLabel('输入问题')
  await expect(ask).toBeVisible()
  const stream = /\/runs\/\d+\/events$/
  const cursors: number[] = []
  let posts = 0
  page.on('request', (r) => {
    if (stream.test(r.url())) cursors.push(Number(r.headers()['last-event-id']))
    if (r.method() === 'POST' && r.url().endsWith('/jobs/assistant')) posts++
  })
  const first = page.waitForResponse((r) => stream.test(r.url()) && r.ok(), { timeout: 30000 })
  const accepted = page.waitForResponse((r) => r.url().endsWith('/jobs/assistant') && r.ok())
  const completed: Run[] = []
  page.on('response', async (r) => {
    if (/\/runs\/\d+$/.test(r.url()) && r.ok()) {
      const item: Run = (await r.json()).data
      if (item.kind === 'assistant' && item.status === 'SUCCESS') completed.push(item)
    }
  })
  await ask.fill('我今天训练到哪里了？接下来先练哪个动作？')
  await page.getByRole('button', { name: '发送', exact: true }).tap()
  const job: Run = (await (await accepted).json()).data
  const sse = await first
  expect(sse.headers()['content-type']).toContain('text/event-stream')
  expect(sse.headers()['cache-control']).toContain('no-store')
  await expect(page.locator('.coach-main [role=status]')).toBeVisible()
  await expect(page.locator('.coach-main [role=status]')).not.toHaveText('正在核对计划…')
  // Exercise the real stream, using synthetic page lifecycle events for backgrounding.
  await page.evaluate(() => {
    window.dispatchEvent(new Event('pagehide'))
    window.dispatchEvent(new Event('pageshow'))
  })
  await expect.poll(() => cursors.length).toBeGreaterThan(1)
  expect(cursors[1]).toBeGreaterThan(0)
  await expect.poll(() => completed.some((r) => r.id === job.id), { timeout: 135000 }).toBe(true)
  const run = completed.find((r) => r.id === job.id)!
  expect(run.mode).toBe('openai')
  expect(run.tokens).toBeGreaterThan(0)
  expect(run.calls?.some((c) => c.model === 'qwen3-4b-instruct' && c.output_tokens > 0)).toBe(true)
  expect(posts).toBe(1)
  console.log(
    'Verified run',
    run.id,
    run.mode,
    run.tokens,
    'tokens',
    run.events?.length,
    'events, cursors',
    cursors,
  )
  const table = page.getByRole('table', { name: '训练进度' }).first()
  await expect(table.locator('.fit-value').first()).toContainText('240')
  await expect(table.locator('tr.is-next')).toContainText('手臂画圈')
  await expect(page.locator('.reply:visible').last()).toContainText('手臂画圈')
  await fits(page)
  await snapshot(page, 'assistant')
  await table.locator('tr.is-next button').first().tap()
  const tutorial = page.getByRole('dialog')
  await expect(tutorial).toContainText('手臂画圈')
  await expect(tutorial.locator('img').first()).toBeVisible()
  await snapshot(page, 'tutorial')
  expect(errors).toEqual([])
})
