import { expect, test } from '@playwright/test'

test.use({
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  isMobile: true,
  deviceScaleFactor: 2,
})

test('局域网手机触控演示', async ({ page }) => {
  test.skip(!process.env.PHONE_DEMO || !process.env.DEMO_PASSWORD, '仅在独立手机演示实例上运行')
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  expect(await page.evaluate(() => window.isSecureContext)).toBe(false)
  await expect(page.getByLabel('邮箱')).toHaveValue('')
  await expect(page.getByRole('button', { name: '立即注册' })).toBeVisible()
  await page.getByLabel('邮箱').fill('demo@day100.example.org')
  await page.locator('[name=password]').fill(process.env.DEMO_PASSWORD!)
  await page.getByRole('button', { name: '登录', exact: true }).tap()
  await expect(page.getByText('今日行动', { exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByText('今日行动', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'AI 助手', exact: true }).tap()
  const prompt = page.getByRole('button', { name: /我今天(训练到哪里了|应该做什么)？/ }).first()
  await prompt.tap()
  await page.getByLabel('发送').tap()
  await expect(page.locator('.reply:visible').last()).toContainText(/最近七天|百日居家力量训练/)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('link', { name: '训练', exact: true }).tap()
  await page.getByRole('button', { name: '教程', exact: true }).tap()
  await page.locator('.read-list button').first().tap()
  await expect(page.getByRole('dialog').locator('.reading-text')).toBeVisible()
  await page.getByRole('button', { name: '关闭', exact: true }).tap()
  await page.getByRole('button', { name: '动作库', exact: true }).tap()
  await page.getByLabel('搜索动作').fill('徒手深蹲')
  await page.locator('.fit-library button').first().tap()
  await expect(page.getByRole('dialog').locator('img')).toHaveCount(2)
  await expect(page.getByRole('dialog').locator('video')).toHaveAttribute(
    'src',
    /\/lessons\/bodyweight-squat\.mp4/,
  )
  await expect(page.getByRole('dialog').locator('a[target]')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  expect(errors).toEqual([])
})
