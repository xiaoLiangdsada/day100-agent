import { test, expect, type Page } from '@playwright/test'
test.use({ baseURL: process.env.ADMIN_URL || 'http://127.0.0.1:8100' })

const snapshot = async (page: Page, name: string) => {
  if (!process.env.SCREENSHOTS) return
  await page.waitForLoadState('networkidle')
  await page.screenshot({
    path: '../.local/console/' + name + '.png',
    animations: 'disabled',
    fullPage: true,
  })
}
async function login(page: Page, role: 'admin' | 'operator', password: string) {
  await page.goto('/roadmap')
  await expect(
    page.getByRole('heading', { name: /登录管理后台|手机演示后台|主站管理后台/ }),
  ).toBeVisible()
  await expect(page.getByText(/创建账号|立即注册/)).toHaveCount(0)
  if (role === 'admin') await snapshot(page, 'login')
  await page.getByLabel('工作邮箱').fill(role + '@day100.example.org')
  await page.locator('[name=password]').fill(password)
  await page.getByRole('button', { name: '登录后台' }).click()
  await expect(page.getByText('运营趋势')).toBeVisible()
}

test('管理员查看用户、目标、运行与审计并注销', async ({ page }) => {
  test.skip(!process.env.ADMIN_PASSWORD, '需本地后台账号')
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  const go = async (name: string) => page.getByRole('link', { name, exact: true }).click()
  await login(page, 'admin', process.env.ADMIN_PASSWORD!)
  expect((await page.request.get('/api/v1/me')).status()).toBe(404)
  await snapshot(page, 'overview')
  await page.getByRole('button', { name: '近 30 天' }).click()
  await expect(page.getByRole('button', { name: '近 30 天' })).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await expect(page.getByText('运营趋势')).toBeVisible()
  await go('用户管理')
  await expect(page.locator('tbody tr').first()).toBeVisible()
  await snapshot(page, 'users')
  await page.getByLabel('搜索昵称、邮箱或用户编号').fill('demo@day100.example.org')
  await page.getByRole('button', { name: '查询' }).click()
  await expect(page.getByRole('button', { name: '查看详情', exact: true })).toHaveCount(1)
  await page.getByRole('button', { name: '查看详情', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('demo@day100.example.org')
  expect(page.url()).not.toContain('demo')
  await page.getByLabel('关闭详情').click()
  const details = page.waitForResponse((r) => r.url().includes('/api/v1/admin/users/'))
  await page.getByRole('button', { name: '查看详情', exact: true }).click()
  expect((await details).status()).toBe(200)
  await expect(page.getByRole('dialog')).toContainText('demo@day100.example.org')
  await page.getByLabel('关闭详情').click()
  await go('目标与计划')
  await expect(page.locator('tbody tr').first()).toBeVisible()
  await go('Agent 运行')
  await page.getByText('运行详情', { exact: true }).first().click()
  await expect(page.getByRole('dialog')).toContainText('执行轨迹')
  await page.getByLabel('关闭详情').click()
  await go('访问审计')
  await expect(page.getByText('查看用户详情').first()).toBeVisible()
  await go('角色与权限')
  await page.getByLabel('退出登录').click()
  await expect(
    page.getByRole('heading', { name: /登录管理后台|手机演示后台|主站管理后台/ }),
  ).toBeVisible()
  expect((await page.request.get('/api/v1/admin/me')).status()).toBe(401)
  expect(errors).toEqual([])
})

test('只读运营无法查看个人资料与审计', async ({ page }) => {
  test.skip(!process.env.OPERATOR_PASSWORD, '需本地运营账号')
  await login(page, 'operator', process.env.OPERATOR_PASSWORD!)
  await expect(page.getByRole('link', { name: '访问审计' })).toHaveCount(0)
  await page.getByRole('link', { name: '用户管理' }).click()
  await expect(page.getByLabel('输入用户编号')).toBeVisible()
  await expect(page.locator('tbody tr').first()).toBeVisible()
  await expect(page.locator('tbody')).not.toContainText('@')
  await expect(page.getByRole('button', { name: '查看详情', exact: true })).toHaveCount(0)
  for (const path of ['users/1', 'audit']) {
    expect((await page.request.get('/api/v1/admin/' + path)).status()).toBe(403)
  }
  await page.getByLabel('退出登录').click()
  await expect(
    page.getByRole('heading', { name: /登录管理后台|手机演示后台|主站管理后台/ }),
  ).toBeVisible()
})
