import { test, expect, type Page } from '@playwright/test'

async function screenshot(page: Page, name: string) {
  if (process.env.SCREENSHOTS) {
    await page.evaluate(() => document.fonts.ready.then(() => true))
    await page.locator('.toast').waitFor({ state: 'hidden' })
    await page.screenshot({
      path: '../.local/fitness/' + name + '.png',
      fullPage: true,
      animations: 'disabled',
    })
  }
}

test('健身目标从审批到训练、助手、教程、打卡与复盘', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const link = (name: string) => page.getByRole('link', { name, exact: true })
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await button('立即注册').click()
  await page.getByLabel('怎么称呼你').fill('训练体验')
  await page.getByLabel('邮箱').fill('qa-fit-' + Date.now() + '@example.com')
  await page.locator('[name=password]').fill('QA-' + crypto.randomUUID())
  await button('注册并登录').click()
  await link('训练').click()
  await link('创建健身目标').click()
  await page.getByLabel('训练侧重').selectOption('全身均衡')
  await expect(page.locator('.fit-matching')).toContainText('已匹配训练模板')
  await button('下一步').click()
  await button('零基础').click()
  await page.getByLabel('每日可投入时间（分钟）').selectOption('24')
  await button('开始分析').click()
  await button('确认计划').click()
  await button('回到今天').click()
  await link('开始训练').click()
  await expect(page.getByText('原地踏步', { exact: true }).first()).toBeVisible()
  const submit = async (value: string, next: string) => {
    await page.locator('[name=value]').fill(value)
    await button('记录这一组').click()
    await expect(page.locator('.fit-player h2')).toHaveText(next)
    await expect(page.locator('[name=value]')).toHaveValue('')
  }
  await submit('220', '手臂画圈')
  await submit('55', '徒手深蹲')
  await submit('5', '徒手深蹲')
  await expect(page.getByText('建议休息')).toBeVisible()
  await page.evaluate(() => document.fonts.ready.then(() => true))
  await screenshot(page, 'player')
  await link('AI 助手').click()
  await button('我今天训练到哪里了？').click()
  await button('发送').click()
  await expect(page.locator('.reply')).toContainText('3/11')
  await expect(page.locator('.coach-step')).toContainText('第 2/2 组')
  await expect(page.getByRole('table', { name: '训练进度' })).toContainText('5次')
  await page.evaluate(() => document.fonts.ready.then(() => true))
  await screenshot(page, 'coach')
  await button('查看徒手深蹲教程').click()
  await expect(page.getByRole('dialog').locator('img')).toHaveCount(2)
  await expect(page.getByRole('dialog').locator('video')).toHaveAttribute(
    'src',
    /\/lessons\/bodyweight-squat\.mp4/,
  )
  await expect(page.getByRole('dialog').locator('a[target]')).toHaveCount(0)
  await screenshot(page, 'guide')
  await button('关闭').click()
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot(page, 'coach-mobile')
  const compose = await page.getByLabel('输入问题').boundingBox()
  const dock = await page.getByRole('navigation', { name: '主要功能' }).boundingBox()
  expect(compose!.y + compose!.height).toBeLessThanOrEqual(dock!.y)
  if (process.env.SCREENSHOTS) await page.screenshot({ path: '../.local/console/assistant.png' })
  const checkWidth = async () =>
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await checkWidth()
  await link('继续训练').click()
  await expect(page.locator('.fit-player h2')).toHaveText('徒手深蹲')
  await screenshot(page, 'player-mobile')
  await checkWidth()
  await submit('6', '靠墙俯卧撑')
  await button('撤销上一组').click()
  await expect(page.locator('.fit-player h2')).toHaveText('徒手深蹲')
  await button('动作库').click()
  await expect(page.locator('.fit-library button').first()).toBeVisible()
  const librarySize = await page.locator('.fit-library button').count()
  await page.getByLabel('搜索动作').fill('臀桥')
  await expect(page.locator('.fit-library button').nth(1)).toContainText('臀桥')
  await page.getByLabel('搜索动作').clear()
  await expect(page.locator('.fit-library button')).toHaveCount(librarySize)
  await checkWidth()
  await page.setViewportSize({ width: 1440, height: 980 })
  await button('下肢').click()
  await page.evaluate(() => document.fonts.ready.then(() => true))
  await screenshot(page, 'library')
  await button('今日训练').click()
  await submit('6', '靠墙俯卧撑')
  await link('AI 助手').click()
  await expect(page.getByText(/已同步最新/)).toBeVisible()
  await expect(page.locator('.coach-step')).toContainText('靠墙俯卧撑')
  await button('重新提问').click()
  await expect(page.locator('.coach-response:visible .reply')).toContainText('4/11')
  await link('继续训练').click()
  for (const next of [
    '靠墙俯卧撑',
    '鸟狗式',
    '鸟狗式',
    '站姿肩胛后收',
    '站姿肩胛后收',
    '扶墙小腿拉伸',
  ]) {
    await submit('6', next)
  }
  await page.locator('[name=value]').fill('30')
  await page.locator('[name=actual]').fill('21')
  await button('完成训练').click()
  await expect(page.getByText('今日训练已完成')).toBeVisible()
  await button('训练记录').click()
  await expect(page.getByText('11 / 11')).toBeVisible()
  await button('今日训练').click()
  await button('记录打卡').click()
  await expect(page.locator('[name=completed]')).toHaveValue(/11\/11/)
  await expect(page.locator('[name=actual]')).toHaveValue('21')
  await button('提交打卡').click()
  await button('查看复盘').click()
  await button('生成每周复盘').click()
  await expect(page.getByRole('dialog')).toContainText('实记 11 组')
  expect(errors).toEqual([])
})
