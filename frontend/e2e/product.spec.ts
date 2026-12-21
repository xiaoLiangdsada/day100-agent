import { test, expect, type Page } from '@playwright/test'

async function shot(page: Page, name: string) {
  if (process.env.SCREENSHOTS)
    await page.screenshot({ path: '../.local/' + name + '.png', fullPage: true })
}

test('演示账号在桌面与手机下浏览', async ({ page }) => {
  test.skip(!process.env.DEMO_PASSWORD, '需初始化演示数据')
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await expect(page.getByText('欢迎回来')).toBeVisible()
  await shot(page, 'auth')
  await page.getByLabel('邮箱').fill('demo@day100.example.org')
  await page.locator('[name=password]').fill(process.env.DEMO_PASSWORD!)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const link = (name: string) => page.getByRole('link', { name, exact: true })
  await expect(page.getByText('今日行动', { exact: true })).toBeVisible()
  await expect(page.getByText('用户管理')).toHaveCount(0)
  expect((await page.request.get('/api/v1/admin/me')).status()).toBe(404)
  await page.reload()
  await expect(page.getByText('今日行动', { exact: true })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.evaluate(() => document.fonts.ready.then(() => true))
  if (process.env.SCREENSHOTS) await page.screenshot({ path: '../.local/console/app.png' })
  await page.getByLabel('通知').click()
  await expect(page.getByText('消息与待办')).toBeVisible()
  await page.getByLabel('关闭', { exact: true }).click()
  for (const name of [
    '百日路线图',
    '每日行动',
    '复盘中心',
    '计划调整',
    'AI 助手',
    '训练',
    '我的',
    '个人设置与记忆',
  ]) {
    if (['百日路线图', '每日行动', '复盘中心', '计划调整'].includes(name)) await link('计划').click()
    await link(name).click()
    await expect(page.locator('.app-heading h1')).toHaveText(name.replace('与记忆', ''))
    await page.evaluate(() => document.fonts.ready.then(() => true))
    expect(await page.evaluate(() => document.documentElement.scrollWidth), name).toBeLessThanOrEqual(
      390,
    )
  }
  await link('我的').click()
  await page.getByRole('button', { name: '退出登录' }).click()
  await expect(page.getByText('欢迎回来')).toBeVisible()
  expect(errors).toEqual([])
})

test('注册、补充、审批、执行、打卡、复盘和版本历史', async ({ page }) => {
  const email = 'qa-' + Date.now() + '@example.com'
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const link = (name: string) => page.getByRole('link', { name, exact: true })
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  const events: string[] = []
  page.on('response', (r) => {
    if (r.url().includes('/events') && r.status() === 200) events.push(r.url())
  })
  await page.goto('/')
  await button('立即注册').click()
  await page.getByLabel('怎么称呼你').fill('验收测试')
  await page.getByLabel('邮箱').fill(email)
  await page.locator('[name=password]').fill('QA-' + crypto.randomUUID())
  await button('注册并登录').click()
  await link('创建第一个目标').click()
  await page.getByRole('button', { name: /编程开发/ }).click()
  await button('下一步').click()
  await page.getByLabel('目标标题').fill('Java 转型 AI 应用开发')
  await page.getByLabel('预期成果').fill('交付一套独立运行的智能体系统')
  await button('下一步').click()
  await page.getByLabel('当前能力').fill('熟悉 Java')
  await button('开始分析').click()
  await expect(button('确认计划')).toBeEnabled()
  await shot(page, 'confirm')
  await button('确认计划').click()
  await button('回到今天').click()
  await expect(page.getByText('今日行动', { exact: true })).toBeVisible()
  await button('开始').first().click()
  await button('进行中').click()
  await page.getByLabel('实际耗时（分钟）').fill('25')
  await page.getByLabel('完成说明与备注').fill('Python 实验验证通过')
  await button('完成任务').click()
  await button('记录打卡').click()
  await page.getByLabel('遇到的困难').fill('工作繁忙')
  await page.getByLabel('明日可用（分钟）').fill('30')
  await button('提交打卡').click()
  await button('查看复盘').click()
  await button('生成每周复盘').click()
  await expect(button('确认调整')).toBeEnabled()
  await button('确认调整').click()
  await button('查看调整历史').click()
  await expect(page.getByText('当前 V2')).toBeVisible()
  await link('计划').click()
  await link('百日路线图').click()
  await page.getByRole('button', { name: /V1/ }).click()
  await expect(page.locator('.panel .pill').first()).toHaveText('V1')
  await link('AI 助手').click()
  await button('我今天应该做什么？').click()
  await button('发送').click()
  await expect(page.locator('.reply')).toContainText('最近七天')
  await expect(page.getByRole('link', { name: '运行记录' })).toHaveCount(0)
  await page.reload()
  await expect(page.locator('.reply').first()).toContainText('最近七天')
  expect(errors).toEqual([])
  expect(events.length).toBeGreaterThan(0)
})
