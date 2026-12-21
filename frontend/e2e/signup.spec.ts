import { expect, test, devices } from '@playwright/test'

const mobile = process.env.PHONE_DEMO === '1'
// One synthetic account per run. Use the same flow on the main and mobile App.
test.skip(!process.env.SIGNUP_QA, '仅在明确开启账号创建的测试实例运行')
test.use({
  ...(mobile ? { ...devices['iPhone 15 Pro Max'], browserName: 'webkit' as const } : {}),
  trace: 'off',
  screenshot: 'off',
})

test('注册普通账号、刷新续期、退出、重复邮箱与重新登录', async ({ page, context }) => {
  const email = 'signup-' + crypto.randomUUID() + '@example.com'
  const password = crypto.randomUUID()
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const start = page.getByRole('link', { name: '创建第一个目标' })
  const field = page.locator('input[name=password]')
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.name))
  await page.goto(mobile ? '/?entry=iphone' : '/')
  await expect(button('立即注册')).toBeInViewport()
  await expect(page.getByLabel('邮箱')).toHaveValue('')
  await button('立即注册').click()
  await expect(field).toHaveAttribute('autocomplete', 'new-password')
  if (mobile && process.env.IOS_SCREENSHOTS) {
    await page.screenshot({
      path: '../.local/signup/register.png',
      animations: 'disabled',
      scale: 'css',
    })
  }
  const name = page.getByLabel('怎么称呼你')
  await name.fill('   ')
  expect(await name.evaluate((e) => (e as HTMLInputElement).validity.patternMismatch)).toBe(true)
  await name.fill('注册流程验收')
  await page.getByLabel('邮箱').fill(email)
  await field.fill(password)
  const registration = page.waitForResponse((r) => r.url().endsWith('/auth/register'))
  const profile = page.waitForResponse((r) => r.url().endsWith('/api/v1/me') && r.ok())
  await button('注册并登录').click()
  const result = await registration
  expect(result.status()).toBe(200)
  expect(result.headers()['cache-control']).toContain('no-store')
  const user = (await (await profile).json()).data
  expect(user.demo).toBe(false)
  expect(user.email === email).toBe(true)
  await expect(start).toBeVisible()
  await page.reload()
  await expect(start).toBeVisible()
  await page.locator('.dock a[href="/mine"]').click()
  await button('退出登录').click()
  await button('立即注册').click()
  await name.fill('重复邮箱验收')
  await page.getByLabel('邮箱').fill(email)
  await field.fill(password)
  await button('注册并登录').click()
  await expect(page.getByRole('alert')).toContainText('邮箱已注册')
  await button('返回登录').click()
  await expect(field).toHaveValue('')
  await expect(field).toHaveAttribute('autocomplete', 'current-password')
  await expect(page.getByRole('alert')).toHaveCount(0)
  await page.getByLabel('邮箱').fill(email)
  await field.fill(password)
  await button('登录').click()
  await expect(start).toBeVisible()
  expect((await context.cookies()).some((c) => c.name === 'day_refresh' && c.httpOnly)).toBe(true)
  expect(errors).toEqual([])
})
