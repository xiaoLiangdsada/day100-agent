import { test, expect } from '@playwright/test'
test.skip(
  !process.env.IOS_QA || !process.env.FIT_QA_USER || !process.env.FIT_QA_PASS,
  '仅限有微课样例的独立测试用户',
)
test.use({ viewport: { width: 430, height: 932 }, hasTouch: true, screenshot: 'off', trace: 'off' })
test('个人课程、播放器、切换章节与连续播放', async ({ page: p }) => {
  test.setTimeout(215000)
  const errors: string[] = []
  p.on('pageerror', (e) => errors.push(e.name))
  await p.goto('/?entry=iphone')
  await p.locator('input[name=email]').fill(process.env.FIT_QA_USER!)
  await p.locator('input[name=password]').fill(process.env.FIT_QA_PASS!)
  await p.getByRole('button', { name: '登录', exact: true }).click()
  await p.locator('.dock').getByRole('link', { name: 'AI 助手', exact: true }).click()
  await expect(p.getByText('＋ 新对话')).toBeVisible()
  await p.getByText('我的微课 · 创建与播放').click()
  const select = p.getByLabel('我的课程', { exact: true })
  const course = p.locator('details.course[open]').first()
  await expect(select).toBeVisible()
  const id = await select
    .locator('option')
    .filter({ hasText: 'Python 装饰器' })
    .first()
    .getAttribute('value')
  await select.selectOption(id!)
  await course.getByRole('button', { name: /播放教学视频/ }).click()
  const v = course.getByLabel('专属教学视频')
  await expect.poll(() => v.evaluate((el: HTMLVideoElement) => el.duration)).toBeGreaterThan(20)
  await v.evaluate((el: HTMLVideoElement) => el.play())
  await expect.poll(() => v.evaluate((el: HTMLVideoElement) => el.currentTime)).toBeGreaterThan(0.5)
  await course.getByRole('button', { name: /4 写出装饰器/ }).click()
  await expect.poll(() => v.evaluate((el: HTMLVideoElement) => el.currentTime)).toBeGreaterThan(10)
  await expect(course.getByText('4. 写出装饰器', { exact: true })).toBeVisible()
  await v.scrollIntoViewIfNeeded()
  await p.screenshot({ path: '../.local/stage3/playing.png', scale: 'css' })
  await expect
    .poll(() => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth))
    .toBeLessThanOrEqual(0)
  const transcript = course.getByText('完整图文教程与字幕')
  await transcript.scrollIntoViewIfNeeded()
  await transcript.tap()
  await expect(course.getByText('独立验收', { exact: false }).last()).toBeVisible()
  await v.evaluate((el: HTMLVideoElement) => {
    el.playbackRate = 8
  })
  await expect
    .poll(() => v.evaluate((el: HTMLVideoElement) => el.ended), { timeout: 81000 })
    .toBeTruthy()
  const english = await select
    .locator('option')
    .filter({ hasText: '英语口语' })
    .first()
    .getAttribute('value')
  await select.selectOption(english!)
  await course.getByRole('button', { name: /播放教学视频/ }).click()
  await expect.poll(() => v.evaluate((el: HTMLVideoElement) => el.duration)).toBeGreaterThan(20)
  await v.evaluate(async (el: HTMLVideoElement) => {
    el.playbackRate = 8
    await el.play()
  })
  await expect
    .poll(() => v.evaluate((el: HTMLVideoElement) => el.ended), { timeout: 90000 })
    .toBeTruthy()
  expect(errors).toEqual([])
})

test('教学管理查看审核样片与素材版本', async ({ page: p }) => {
  test.skip(!process.env.ADMIN_PASSWORD || !process.env.ADMIN_URL, '需要管理端')
  await p.setViewportSize({ width: 1440, height: 980 })
  await p.goto(process.env.ADMIN_URL!)
  await p.getByLabel('工作邮箱').fill('admin@day100.example.org')
  await p.locator('[name=password]').fill(process.env.ADMIN_PASSWORD!)
  await p.getByRole('button', { name: '登录后台' }).click()
  await p.getByRole('link', { name: '教学与审核' }).click()
  await expect(p.getByRole('heading', { name: '教学与审核' })).toBeVisible()
  await p.getByText('查看待审动作样片').first().click()
  const vid = p.locator('.teach-admin video').first()
  await vid.evaluate((v: HTMLVideoElement) => v.play())
  await expect.poll(() => vid.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(0.4)
  await vid.evaluate((v: HTMLVideoElement) => {
    v.playbackRate = 8
  })
  await expect
    .poll(() => vid.evaluate((v: HTMLVideoElement) => v.ended), { timeout: 20000 })
    .toBeTruthy()
  await p.getByRole('button', { name: '素材与授权' }).click()
  await expect(p.getByText(/动作视频 · push-up/)).toBeVisible()
  await expect(p.getByText(/中文音频 · melo/)).toBeVisible()
  await p.getByRole('button', { name: '退出登录' }).click()
})
