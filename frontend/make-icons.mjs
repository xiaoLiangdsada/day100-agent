// Compile the existing SVG brand mark at each native app icon resolution.
// Run with node make-icons.mjs from frontend after installing Playwright's Chromium or Chrome.
import { chromium } from '@playwright/test'
import { mkdir, readFile, writeFile } from 'node:fs/promises'

const dir = new URL('./app/public/', import.meta.url)
const logo = await readFile(new URL('icon.svg', dir), 'utf8')
await mkdir(new URL('icons/', dir), { recursive: true })
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || undefined })
try {
  const page = await browser.newPage()
  for (const [size, file, scale] of [
    [180, 'apple-touch-icon', 1],
    [192, 'icons/day100-192', 1],
    [512, 'icons/day100-512', 1],
    [1024, 'icons/day100-1024', 1],
    [512, 'icons/day100-maskable-512', 0.86],
  ]) {
    const png = await page.evaluate(
      async ({ logo, size, scale }) => {
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = size
        const ctx = canvas.getContext('2d', { alpha: false })
        const img = new Image()
        img.src = 'data:image/svg+xml;charset=UTF-8,' + encodeURIComponent(logo)
        await img.decode()
        // Use a full bleed opaque background. iOS applies its own corner mask.
        ctx.fillStyle = '#18674f'
        ctx.fillRect(0, 0, size, size)
        const inset = (size * (1 - scale)) / 2
        ctx.drawImage(img, inset, inset, size * scale, size * scale)
        return canvas.toDataURL('image/png').split(',')[1]
      },
      { logo, size, scale },
    )
    await writeFile(new URL(file + '.png', dir), Buffer.from(png, 'base64'))
  }
} finally {
  await browser.close()
}
