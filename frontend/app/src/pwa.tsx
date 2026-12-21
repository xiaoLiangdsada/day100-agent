import { useEffect, useState } from 'react'
import { Download, Share, Smartphone } from 'lucide-react'

const standalone = () =>
  matchMedia('(display-mode: standalone)').matches ||
  (navigator as Navigator & { standalone?: boolean }).standalone === true

const iphoneEntry = new URLSearchParams(location.search).get('entry') === 'iphone'
// Preserve the network-loaded Android shell across sign-out and session expiry.
// A fresh navigation to the packaged index has no LAN address space in WebView.
const androidLaunch = location.pathname === '/android-launch'
export const appEntry = androidLaunch ? '/android-launch' : iphoneEntry ? '/?entry=iphone' : '/'
export function reloadApp() {
  if (androidLaunch) location.replace(appEntry)
  else location.reload()
}
const onApple =
  /iPhone|iPad|iPod/.test(navigator.userAgent) ||
  (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
const embedded = /; wv\)/.test(navigator.userAgent) || androidLaunch
const eligible =
  import.meta.env.PROD && !embedded && window.isSecureContext && 'serviceWorker' in navigator
let waiting: ServiceWorker | undefined
let applying = false
const change = 'day100-release'

export function registerApp() {
  if (!eligible) return
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (applying) location.reload()
    else {
      waiting = undefined
      window.dispatchEvent(new Event(change))
    }
  })
  navigator.serviceWorker
    .register('/sw.js', { scope: '/', updateViaCache: 'none' })
    .then((reg) => {
      const signal = () => {
        if (reg.waiting && navigator.serviceWorker.controller) {
          waiting = reg.waiting
          window.dispatchEvent(new Event(change))
        }
      }
      const observe = () => {
        const worker = reg.installing
        if (!worker) return
        worker.addEventListener('statechange', () => {
          if (worker.state === 'installed') signal()
        })
      }
      signal()
      observe()
      reg.addEventListener('updatefound', observe)
      let checked = Date.now()
      document.addEventListener('visibilitychange', () => {
        if (
          document.visibilityState === 'visible' &&
          navigator.onLine &&
          Date.now() - checked > 3600000
        ) {
          checked = Date.now()
          void reg.update().catch(() => console.warn('Day100 更新检查暂不可用'))
        }
      })
    })
    .catch(() => console.warn('Day100 静态缓存暂不可用，仍可在线访问'))
}

export function AppAccess() {
  const [pending, setPending] = useState(!!waiting)
  useEffect(() => {
    const listener = () => setPending(!!waiting)
    listener()
    window.addEventListener(change, listener)
    return () => window.removeEventListener(change, listener)
  }, [])
  const ios = (onApple || iphoneEntry) && !embedded
  return (
    <>
      {pending && (
        <div className="install-info">
          <p>有新版本可用。请先保存填写中的内容，再刷新此窗口。</p>
          <button
            type="button"
            className="link"
            onClick={() => {
              applying = true
              waiting?.postMessage('APPLY_RELEASE')
            }}
          >
            <Download size={16} />
            更新并重新打开
          </button>
        </div>
      )}
      {ios &&
        (standalone() ? (
          <small className="installed">
            <Smartphone size={15} />
            已从主屏幕打开
          </small>
        ) : (
          <details className="install-info">
            <summary>
              <Share size={16} />
              添加到 iPhone 主屏幕
            </summary>
            <ol>
              <li>用 Safari 打开本页，轻点分享按钮。</li>
              <li>选择“添加到主屏幕”。如有“作为网页 App 打开”，请打开它。</li>
              <li>轻点“添加”，再从主屏幕打开 Day100。首次进入可能需要重新登录。</li>
            </ol>
            <p>
              {window.isSecureContext
                ? '计划、打卡和 AI 对话需要联网。'
                : '当前为局域网在线体验，请与运行服务的电脑保持同一 Wi-Fi 连接。'}
            </p>
          </details>
        ))}
    </>
  )
}
