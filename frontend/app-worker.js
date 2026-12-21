// Build placeholders are replaced by pwa-build.mjs. No runtime cache writes.
const prefix = 'day100-public-'
const version = prefix + '__BUILD_ID__'
const assets = new Set(__PUBLIC_URLS__)
const types = {
  js: /^(application|text)\/javascript/,
  css: /^text\/css/,
  png: /^image\/png/,
  svg: /^image\/svg\+xml/,
  html: /^text\/html/,
  woff2: /^font\/woff2/,
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const responses = await Promise.all(
        [...assets].map(async (path) => {
          const res = await fetch(path, { credentials: 'omit', cache: 'reload', redirect: 'error' })
          const type = types[path.split('.').pop()]
          if (
            !res.ok ||
            !type.test(res.headers.get('content-type') || '') ||
            /private|no-store/i.test(res.headers.get('cache-control') || '')
          ) {
            throw new Error('Day100 static resource unavailable')
          }
          return [path, res]
        }),
      )
      const bucket = await caches.open(version)
      await Promise.all(responses.map(([path, res]) => bucket.put(path, res)))
    })(),
  )
})

// Keep the previous worker while users have unsaved forms or an active stream.
self.addEventListener('message', (event) => {
  if (event.data === 'APPLY_RELEASE') event.waitUntil(self.skipWaiting())
})
self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys()
      await Promise.all(
        keys.filter((k) => k.startsWith(prefix) && k !== version).map((k) => caches.delete(k)),
      )
      await self.clients.claim()
    })(),
  )
})
self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (
    request.method !== 'GET' ||
    url.origin !== self.location.origin ||
    request.headers.has('authorization') ||
    request.headers.has('range') ||
    /text\/event-stream/i.test(request.headers.get('accept') || '') ||
    /^\/(?:api|health|android-launch|Day100\.apk)(?:\/|$)/i.test(url.pathname)
  )
    return
  if (request.mode === 'navigate') {
    // No page or navigation response is written to Cache Storage.
    event.respondWith(
      fetch(request).catch(async () => {
        const fallback = await caches.match('/offline.html', { cacheName: version })
        return fallback || Response.error()
      }),
    )
    return
  }
  if (url.search || !assets.has(url.pathname)) return
  event.respondWith(
    caches.match(url.pathname, { cacheName: version }).then((hit) => hit || fetch(request)),
  )
})
