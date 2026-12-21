import { test, expect, type Page } from '@playwright/test'

const admin = process.env.ADMIN_URL || 'http://127.0.0.1:8100'
const app = process.env.E2E_URL || 'http://127.0.0.1:8102'
const screenshot = async (page: Page, name: string) => {
  if (process.env.SCREENSHOTS)
    await page.screenshot({ path: '../.local/console/' + name + '.png', animations: 'disabled' })
}
async function login(page: Page, role: 'admin' | 'operator') {
  await page.goto(admin + '/content/exercise')
  await page.getByLabel('工作邮箱').fill(role + '@day100.example.org')
  await page
    .locator('[name=password]')
    .fill((role === 'admin' ? process.env.ADMIN_PASSWORD : process.env.OPERATOR_PASSWORD)!)
  await page.getByRole('button', { name: '登录后台' }).click()
  await expect(page.locator('tbody tr').first()).toBeVisible()
}
test('管理员发布、修改、下架、删除并还原动作，App 同步', async ({ page, context }) => {
  test.skip(
    !process.env.DEMO_PASSWORD || !process.env.ADMIN_PASSWORD || !!process.env.PHONE_DEMO,
    '仅本机开发数据',
  )
  const mobile = await context.newPage()
  const prefix = '验收动作' + Date.now()
  const renamed = prefix + '修订'
  const dialog = page.getByRole('dialog')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const row = page.locator('tbody tr').filter({ hasText: prefix })
  const manage = async (name: string) => {
    await row.getByRole('button', { name, exact: true }).click()
    await dialog.getByRole('button', { name: '确认' + name, exact: true }).click()
    await expect(dialog).toHaveCount(0)
  }
  const search = async () => {
    await page.getByLabel('搜索内容').fill(prefix)
    await button('查询').click()
    await expect(row).toHaveCount(1)
  }
  const check = async (visible: boolean) => {
    await mobile.reload()
    await mobile.getByLabel('搜索动作').fill(prefix)
    if (visible) await expect(mobile.locator('.fit-library button')).toHaveCount(1)
    else await expect(mobile.getByText(/没有符合条件的动作/)).toBeVisible()
  }
  await login(page, 'admin')
  await expect(page.locator('.cms-info img').first()).toHaveJSProperty('complete', true)
  await screenshot(page, 'exercise-admin')
  await mobile.setViewportSize({ width: 390, height: 844 })
  await mobile.goto(app + '/training?tab=library')
  await mobile.getByLabel('邮箱').fill('demo@day100.example.org')
  await mobile.locator('[name=password]').fill(process.env.DEMO_PASSWORD!)
  await mobile.getByRole('button', { name: '登录', exact: true }).click()
  await expect(mobile.getByLabel('搜索动作')).toBeVisible()
  const endpoint = admin + '/api/v1/admin/content/exercise'
  try {
    await button('新增动作').click()
    await dialog.getByLabel('动作名称').fill(prefix)
    await dialog.getByLabel('目标肌群').fill('测试肌群')
    await dialog.getByLabel('步骤1', { exact: true }).fill('步骤示例一')
    await dialog.getByLabel('步骤2', { exact: true }).fill('步骤示例二')
    await dialog.getByLabel('注意事项').fill('仅供功能验收')
    await dialog
      .getByLabel('上传图片')
      .setInputFiles('app/public/movements/bodyweight-squat/start.webp')
    await expect(dialog.getByAltText('预览图1')).toBeVisible()
    await dialog.getByRole('button', { name: '预览', exact: true }).click()
    await expect(dialog.getByText('步骤示例二')).toBeVisible()
    await dialog.getByRole('button', { name: '返回编辑' }).click()
    await button('保存草稿').click()
    await expect(dialog).toHaveCount(0)
    await search()
    await check(false)
    await manage('上架')
    await button('重置').click()
    await page.locator('.cms-tabs button').filter({ hasText: '已上架' }).click()
    await search()
    await check(true)
    await row.getByRole('button', { name: '编辑', exact: true }).click()
    await dialog.getByLabel('动作名称').fill(renamed)
    await button('保存并更新 App').click()
    await expect(row).toContainText(renamed)
    await check(true)
    await mobile.locator('.fit-library button').click()
    await expect(mobile.getByRole('dialog')).toContainText(renamed)
    await expect(mobile.getByRole('dialog')).toContainText('步骤示例二')
    await mobile
      .getByRole('dialog')
      .locator('img')
      .evaluate((img: HTMLImageElement) => img.decode())
    await manage('下架')
    await check(false)
    await page.locator('.cms-tabs button').filter({ hasText: '已下架' }).click()
    await manage('删除')
    await page.locator('.cms-tabs button').filter({ hasText: '回收站' }).click()
    await manage('还原')
    await page.locator('.cms-tabs button').filter({ hasText: '草稿' }).click()
    await row.getByRole('button', { name: /版本记录/ }).click()
    await expect(dialog.getByText(/V6 · 还原/)).toBeVisible()
    await dialog.locator('details').last().locator('summary').click()
    await dialog.getByRole('button', { name: '恢复此版本' }).click()
    await dialog.getByRole('button', { name: '确认恢复' }).click()
    await expect(dialog).toHaveCount(0)
    await expect(row.locator('b')).toHaveText(prefix)
    await manage('删除')
    await check(false)
  } finally {
    // A failed assertion must not leave the test's temporary movement on the App.
    const result = await page.request.get(endpoint + '?q=' + encodeURIComponent(prefix))
    if (result.ok())
      for (const r of (await result.json()).data.items) {
        if (![prefix, renamed].includes(r.title)) continue
        if (r.state === 'published') {
          const off = await page.request.post(endpoint + '/batch', {
            data: { action: 'offline', items: [{ id: r.id, revision: r.revision }] },
          })
          expect(off.ok()).toBeTruthy()
          r.revision++
        }
        expect(
          (await page.request.delete(endpoint + '/' + r.id + '?revision=' + r.revision)).ok(),
        ).toBeTruthy()
      }
  }
})

test('模板编排、教程、方向、问题与公告入口，运营只读', async ({ page }) => {
  test.skip(!process.env.ADMIN_PASSWORD || !process.env.OPERATOR_PASSWORD, '需员工账号')
  await login(page, 'admin')
  const link = (name: string) => page.getByRole('link', { name, exact: true })
  const dialog = page.getByRole('dialog')
  for (const name of ['训练模板', '教程文章', '目标方向', '助手快捷问题', '首页公告']) {
    await link(name).click()
    const row = page.locator('tbody tr').first()
    await row.getByRole('button', { name: '编辑', exact: true }).click()
    await expect(dialog).toBeVisible()
    if (name === '训练模板') {
      await expect(dialog.getByLabel('主训练1')).not.toHaveValue('')
      await screenshot(page, 'routine-edit')
    }
    await dialog.getByRole('button', { name: '预览', exact: true }).click()
    await expect(dialog.locator('.cms-preview h2')).toBeVisible()
    await dialog.getByRole('button', { name: '取消' }).click()
  }
  await link('训练动作').click()
  await page.locator('tbody tr').first().getByRole('button', { name: '编辑', exact: true }).click()
  await screenshot(page, 'movement-editor')
  await dialog.getByRole('button', { name: '取消' }).click()
  const references = page.locator('.cms-references').first()
  if (await references.count()) {
    await references.click()
    await expect(dialog.locator('.cms-ref-list strong').first()).toBeVisible()
    const swap = dialog.getByLabel('替代动作')
    if ((await swap.count()) && (await swap.locator('option').count()) > 1) {
      await swap.selectOption({ index: 1 })
      await dialog.getByRole('button', { name: '替换并下架', exact: true }).click()
      await expect(dialog.getByRole('button', { name: '确认替换并下架' })).toBeVisible()
      await screenshot(page, 'replacement')
      await dialog.getByRole('button', { name: '返回修改' }).click()
    }
    await dialog.getByRole('button', { name: '关闭详情' }).click()
  }
  await page.getByLabel('退出登录').click()
  await expect(
    page.getByRole('heading', { name: /登录管理后台|手机演示后台|主站管理后台/ }),
  ).toBeVisible()
  await login(page, 'operator')
  await expect(page.getByRole('button', { name: '新增动作' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: '编辑' })).toHaveCount(0)
  await page.locator('tbody tr').first().getByRole('button', { name: '预览', exact: true }).click()
  await expect(dialog.locator('.cms-preview')).toBeVisible()
  await expect(dialog.getByRole('button', { name: '编辑动作' })).toHaveCount(0)
})

test('公告跳转、文章正文、助手提问与方向默认值同步到 App', async ({ page, context }) => {
  test.skip(
    !process.env.ADMIN_PASSWORD || !process.env.DEMO_PASSWORD || !!process.env.PHONE_DEMO,
    '仅本机开发数据',
  )
  const unique = '验收' + Date.now()
  const mobile = await context.newPage()
  await mobile.setViewportSize({ width: 390, height: 844 })
  await login(page, 'admin')
  const entries = [
    ['article', { category: '分类', body: '验收正文' + unique }],
    [
      'direction',
      { icon: 'book', summary: '验收说明', example: '验收目标', outcome: '验收成果', minutes: 18 },
    ],
    ['prompt', { scope: 'all' }],
    ['banner', { scope: 'all', body: '打开教程', target: '/training?tab=learn' }],
  ] as const
  const ours: { url: string; id: number; title: string }[] = []
  try {
    for (const [kind, payload] of entries) {
      const url = admin + '/api/v1/admin/content/' + kind
      const title = unique + kind
      const draft = await page.request.post(url, { data: { title, payload, rank: 0 } })
      expect(draft.ok()).toBeTruthy()
      const { id, revision } = (await draft.json()).data
      ours.push({ url, id, title })
      expect(
        (
          await page.request.post(url + '/batch', {
            data: { action: 'publish', items: [{ id, revision }] },
          })
        ).ok(),
      ).toBeTruthy()
    }
    await mobile.goto(app + '/')
    await mobile.getByLabel('邮箱').fill('demo@day100.example.org')
    await mobile.locator('[name=password]').fill(process.env.DEMO_PASSWORD!)
    await mobile.getByRole('button', { name: '登录', exact: true }).click()
    await mobile.getByRole('link', { name: new RegExp(unique + 'banner') }).click()
    await mobile.getByLabel('搜索教程').fill(unique)
    await mobile.locator('.read-list button').click()
    await expect(mobile.getByRole('dialog')).toContainText('验收正文' + unique)
    await mobile.getByRole('button', { name: '关闭', exact: true }).click()
    await mobile.getByRole('link', { name: 'AI 助手', exact: true }).click()
    await mobile.getByRole('button', { name: unique + 'prompt' }).click()
    await expect(mobile.getByLabel('输入问题')).toHaveValue(unique + 'prompt')
    await mobile.goto(app + '/create')
    await mobile.getByRole('button', { name: new RegExp(unique + 'direction') }).click()
    const step = mobile.getByRole('button', { name: '下一步', exact: true })
    await step.click()
    await expect(mobile.getByLabel('目标标题')).toHaveValue('验收目标')
    await expect(mobile.getByLabel('预期成果')).toHaveValue('验收成果')
    await step.click()
    await expect(mobile.getByLabel('每日可投入时间（分钟）')).toHaveValue('18')
  } finally {
    for (const { url, id, title } of ours.reverse()) {
      const current = await page.request.get(url + '/' + id)
      expect(current.ok()).toBeTruthy()
      const item = (await current.json()).data
      expect(item.title).toBe(title)
      let revision = item.revision
      if (item.state === 'published') {
        expect(
          (
            await page.request.post(url + '/batch', {
              data: { action: 'offline', items: [{ id, revision }] },
            })
          ).ok(),
        ).toBeTruthy()
        revision++
      }
      expect((await page.request.delete(url + '/' + id + '?revision=' + revision)).ok()).toBeTruthy()
    }
  }
  await mobile.goto(app + '/')
  await expect(mobile.getByText('今日行动', { exact: true })).toBeVisible()
  await expect(mobile.getByText(unique + 'banner')).toHaveCount(0)
})
