import { useEffect, useState } from 'react'
import { QueryClient, useQuery } from '@tanstack/react-query'
import type { Run, Step } from './types'

const root = '/api/v1'

// Local Wi-Fi demos often use HTTP. getRandomValues is available outside secure contexts.
export function newNonce(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}

let token = ''
let refreshing: Promise<string> | null = null
export const cache = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: true, staleTime: 10000 } },
})
export function setToken(t: string) {
  token = t
}
export class SessionExpired extends Error {}
const privateRequest: RequestInit = {
  cache: 'no-store',
  credentials: 'same-origin',
  // Keep Fetch's default mode. For POST, WebKit can otherwise send Origin: null
  // under our no-referrer policy. All paths here are relative to /api/v1.
  redirect: 'error',
}
async function refresh() {
  if (!refreshing)
    refreshing = fetch(root + '/auth/refresh', { ...privateRequest, method: 'POST' })
      .then(async (r) => {
        if (r.status === 401) {
          token = ''
          throw new SessionExpired('请登录')
        }
        if (!r.ok) throw new Error('暂时无法更新登录状态')
        token = (await r.json()).data.token
        return token
      })
      .finally(() => {
        refreshing = null
      })
  return refreshing
}
export async function send(path: string, init: RequestInit = {}) {
  const previous = token
  const request = () =>
    fetch(root + path, {
      ...init,
      ...privateRequest,
      headers: { ...init.headers, ...(token ? { Authorization: 'Bearer ' + token } : {}) },
    })
  const r = await request()
  if (r.status !== 401 || path.startsWith('/auth/')) return r
  try {
    if (token === previous) await refresh()
  } catch (e) {
    if (e instanceof SessionExpired) window.dispatchEvent(new Event('signedout'))
    throw e
  }
  return request()
}
export async function api<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? 'GET' : 'POST',
): Promise<T> {
  const r = await send(path, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.headers.get('content-type')?.includes('application/json')) throw new Error('暂时无法连接服务')
  const data = await r.json()
  if (!r.ok || data.code) throw new Error(data.message || '操作失败')
  return data.data
}
export function useData<T>(path: string, enabled = true) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled,
    ...(path.startsWith('/content') || path === '/exercises' || path === '/teaching-assets/availability'
      ? { staleTime: 0, refetchOnMount: 'always' as const }
      : {}),
    refetchInterval:
      path.startsWith('/content') || path === '/exercises' || path === '/teaching-assets/availability'
        ? 20000
        : path.startsWith('/runs?')
          ? 15000
          : /^\/goals\/\d+(\/brief)?$/.test(path) || path === '/me'
            ? 60000
            : false,
  })
}
export const refreshAll = () => cache.invalidateQueries()
export const active = (r?: Run) => r?.status === 'PENDING' || r?.status === 'RUNNING'
export function useRun(id: number) {
  const path = '/runs/' + id
  const q = useData<Run>(path, !!id)
  const [live, setLive] = useState<{ id: number; events: Step[] }>({ id: 0, events: [] })
  const [answer, streamText] = useState({ id: 0, text: '' })
  const running = active(q.data)
  const result = q.data?.status
  const goalId = q.data?.goal_id
  // A fast worker can finish between the board request and the first run read.
  // Refresh only after observing the committed result, including when no SSE was opened.
  useEffect(() => {
    if (!id || !result || running) return
    void cache.invalidateQueries({
      predicate: ({ queryKey: [key] }) =>
        typeof key === 'string' &&
        (key.startsWith('/goals?') ||
          key === '/goals/' + goalId ||
          key.startsWith('/goals/' + goalId + '/') ||
          key.startsWith('/runs?') ||
          key.startsWith('/conversations') ||
          key === '/notifications'),
    })
  }, [id, result, running, goalId])
  useEffect(() => {
    if (!id || !running) return
    const events = [...(cache.getQueryData<Run>([path])?.events || [])]
    let cursor = events.at(-1)?.id || 0
    let stream: AbortController | undefined
    let retry: number | undefined

    function pause() {
      window.clearTimeout(retry)
      stream?.abort()
      stream = undefined
    }
    function resume() {
      if (document.hidden || !navigator.onLine) return pause()
      if (!stream) {
        window.clearTimeout(retry)
        stream = new AbortController()
        void watch(stream)
      }
    }
    async function watch(ctrl: AbortController) {
      // The server sends a heartbeat every 12 seconds. Reopen stalled connections.
      let timer: number | undefined
      function heartbeat() {
        window.clearTimeout(timer)
        timer = window.setTimeout(() => ctrl.abort(), 36000)
      }
      heartbeat()
      try {
        const r = await send(path + '/events', {
          headers: { Accept: 'text/event-stream', 'Last-Event-ID': String(cursor) },
          signal: ctrl.signal,
        })
        if (!r.ok || !r.body || !r.headers.get('content-type')?.startsWith('text/event-stream')) return
        const reader = r.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''
        while (!ctrl.signal.aborted) {
          const { value, done } = await reader.read()
          if (done || ctrl.signal.aborted) break
          heartbeat()
          const frames = (buffer + decoder.decode(value, { stream: true })).split(/\r?\n\r?\n/)
          buffer = frames.pop() || ''
          for (const frame of frames) {
            const data = frame
              .split(/\r?\n/)
              .filter((line) => line.startsWith('data:'))
              .map((line) => line.slice(5).trimStart())
              .join('\n')
            if (!data) continue
            if (frame.includes('event: answer')) {
              const part = JSON.parse(data)
              streamText((old) => ({
                id,
                text: (old.id === id ? old.text.slice(0, part.offset) : '') + part.text,
              }))
              continue
            }
            const step: Step = JSON.parse(data)
            if (step.id <= cursor) continue
            cursor = step.id
            events.push(step)
            setLive({ id, events: [...events] })
            if (!['RUNNING', 'PENDING'].includes(step.status)) return
          }
        }
      } catch {
        // Read the committed state below. No POST or model invocation is retried.
      } finally {
        window.clearTimeout(timer)
        ctrl.abort()
        if (stream === ctrl) {
          await cache.invalidateQueries({ queryKey: [path] })
          if (stream === ctrl) {
            stream = undefined
            if (active(cache.getQueryData<Run>([path]))) retry = window.setTimeout(resume, 1500)
          }
        }
      }
    }
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('pagehide', pause)
    window.addEventListener('pageshow', resume)
    window.addEventListener('offline', pause)
    window.addEventListener('online', resume)
    resume()
    return () => {
      pause()
      document.removeEventListener('visibilitychange', resume)
      window.removeEventListener('pagehide', pause)
      window.removeEventListener('pageshow', resume)
      window.removeEventListener('offline', pause)
      window.removeEventListener('online', resume)
    }
  }, [running, id, path])
  return {
    run: q.data,
    streamed: running && answer.id === id ? answer.text : '',
    error: q.error,
    events: running && live.id === id ? live.events : q.data?.events || [],
  }
}
