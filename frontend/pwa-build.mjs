import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

// Emitted for the App build only. URLs and revision belong to this exact Vite build.
export function appWorker() {
  return {
    name: 'day100-app-worker',
    apply: 'build',
    enforce: 'post',
    writeBundle({ dir }, bundle) {
      const template = readFileSync(new URL('./app-worker.js', import.meta.url), 'utf8')
      const paths = [
        'offline.html',
        'apple-touch-icon.png',
        'icon.svg',
        'icons/day100-192.png',
        'icons/day100-512.png',
        'icons/day100-maskable-512.png',
        ...Object.keys(bundle).filter((p) => /^assets\/[\w-]+\.(js|css|woff2)$/.test(p)),
      ].sort()
      const hash = createHash('sha256')
        .update(template)
        .update(readFileSync(join(dir, 'index.html')))
      for (const path of paths) hash.update(path).update(readFileSync(join(dir, path)))
      const worker = template
        .replace('__BUILD_ID__', hash.digest('hex').slice(0, 20))
        .replace('__PUBLIC_URLS__', JSON.stringify(paths.map((path) => '/' + path)))
      writeFileSync(join(dir, 'sw.js'), worker)
    },
  }
}
