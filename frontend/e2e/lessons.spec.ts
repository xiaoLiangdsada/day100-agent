import { expect, test, type Page } from '@playwright/test'
import type { Run } from '../app/src/types'

test.skip(!process.env.PHONE_DEMO || !process.env.LESSONS_LIVE, '仅用于启用真实模型的独立验收环境')
test.use({
  viewport: { width: 430, height: 739 },
  isMobile: true,
  hasTouch: true,
  trace: 'off',
  screenshot: 'off',
})
test.setTimeout(270000)

async function capture(page: Page, name: string) {
  if (process.env.IOS_SCREENSHOTS)
    await page.screenshot({
      path: '../.local/feedback/' + name + '.png',
      scale: 'css',
      animations: 'disabled',
    })
}
async function play(page: Page) {
  const lesson = page.locator('.task-lesson')
  const video = lesson.locator('video')
  await expect(video).toBeVisible()
  await expect(video).toHaveAttribute('playsinline', '')
  await expect(lesson.locator('a[target]')).toHaveCount(0)
  await video.scrollIntoViewIfNeeded()
  await video.evaluate(async (e) => {
    e.muted = true
    await e.play()
  })
  await expect.poll(() => video.evaluate((e) => e.videoWidth > 0 && e.currentTime > 0.35)).toBeTruthy()
  await video.evaluate((e) => {
    e.pause()
    e.currentTime = Math.min(e.duration / 2, 4)
  })
  await expect.poll(() => video.evaluate((e) => e.seeking)).toBeFalsy()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(430)
  return (await video.getAttribute('src'))!
}
async function ask(page: Page, label: string, prompt: string) {
  const tab = page.locator('.dock').getByRole('link', { name: 'AI 助手', exact: true })
  await tab.tap()
  await expect(page.locator('.app-mode')).toHaveCount(0)
  await page.getByLabel('输入问题').fill(prompt)
  const completed: Run[] = []
  page.on('response', async (r) => {
    if (!/\/runs\/\d+$/.test(r.url()) || !r.ok()) return
    const body = await r.json().catch(() => null)
    if (body?.data?.kind === 'assistant' && body.data.status === 'SUCCESS') completed.push(body.data)
  })
  const submitted = page.waitForResponse((r) => r.url().endsWith('/jobs/assistant') && r.ok())
  await page.getByRole('button', { name: '发送', exact: true }).tap()
  const id = (await (await submitted).json()).data.id
  await expect.poll(() => completed.some((r) => r.id === id), { timeout: 120000 }).toBeTruthy()
  const run = completed.find((r) => r.id === id)!
  expect(run.mode).not.toBe('mock')
  expect(run.calls?.some((c) => c.node === 'Assistant')).toBeTruthy()
  await expect(page.locator('.mine').last()).toContainText(prompt)
  await expect(page.locator('.reply').last()).not.toContainText(
    /动作库|外部平台|未找到.*视频|没有.*视频/,
  )
  const answer = await play(page)
  await capture(page, label + '-assistant')
  console.log(label, 'answer', answer, 'model calls', run.calls?.length)
  return answer
}
test('英语首日任务与助手使用同一节课，创建过程无需补问', async ({ page }) => {
  const btn = (name: string) => page.getByRole('button', { name, exact: true })
  const link = (name: string) => page.getByRole('link', { name, exact: true })
  await page.goto('/?entry=iphone')
  await btn('立即注册').tap()
  await page.getByLabel('怎么称呼你').fill('英语练习验收')
  await page.getByLabel('邮箱').fill('qa-lessons-' + Date.now() + '@example.com')
  await page.locator('[name=password]').fill('QA-' + crypto.randomUUID())
  await btn('注册并登录').tap()
  await link('AI 助手').tap()
  await expect(page.locator('.assistant-wait')).toContainText('先告诉我你的目标')
  await page.locator('.assistant-wait a').first().tap()
  await expect(btn('下一步')).toBeDisabled()
  await expect(btn('下一步')).toBeInViewport({ ratio: 1 })
  await expect(page.locator('.directions button').last()).toBeInViewport({ ratio: 1 })
  await capture(page, 'wizard')
  await page.getByRole('button', { name: /学习成长/ }).tap()
  await btn('下一步').tap()
  await page.getByLabel('目标标题').fill('3个月学习英语')
  await page.getByLabel('预期成果').fill('读准英语字母，能拼读简单单词并用英语自我介绍')
  await expect(btn('下一步')).toBeInViewport({ ratio: 1 })
  await btn('下一步').tap()
  await btn('零基础').tap()
  await page.getByLabel('每日可投入时间（分钟）').selectOption('30')
  await expect(btn('开始分析')).toBeInViewport({ ratio: 1 })
  await capture(page, 'time')
  let ready: Run | undefined
  page.on('response', async (r) => {
    if (!/\/runs\/\d+$/.test(r.url()) || !r.ok()) return
    const run = (await r.json().catch(() => null))?.data
    if (run?.kind === 'plan' && run.status === 'WAITING_CONFIRMATION') ready = run
  })
  const started = Date.now()
  await btn('开始分析').tap()
  await expect(btn('确认计划')).toBeEnabled({ timeout: 150000 })
  console.log(
    'plan ready (ms)',
    Date.now() - started,
    'calls',
    ready?.calls?.map((c) => [c.node, c.duration_ms]),
  )
  expect(ready?.mode).not.toBe('mock')
  expect(ready?.output.analysis?.ability).toBe('零基础')
  expect(ready?.output.analysis?.questions || []).toEqual([])
  await btn('确认计划').tap()
  await btn('回到今天').tap()
  const today = await play(page)
  expect(today).toMatch(/\/lessons\/english-/)
  await capture(page, 'english-today')
  expect(await ask(page, 'english', '给我一个教学视频，讲讲今天的任务怎么学')).toBe(today)
})
test('训练任务在今天与问答内播放并讲解注意事项', async ({ page }) => {
  test.skip(!process.env.FIT_QA_USER || !process.env.FIT_QA_PASS)
  await page.goto('/?entry=iphone')
  await page.locator('[name=email]').fill(process.env.FIT_QA_USER!)
  await page.locator('[name=password]').fill(process.env.FIT_QA_PASS!)
  await page.getByRole('button', { name: '登录', exact: true }).tap()
  const today = await play(page)
  await capture(page, 'fit-today')
  expect(await ask(page, 'fit', '我今天训练到哪里了？给我下一项动作讲解和教学视频')).toBe(today)
  await expect(page.locator('.task-lesson ol li').first()).toBeVisible()
  await expect(page.locator('.lesson-caution')).toContainText('注意')
})
