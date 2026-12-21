import { QueryClient, useQuery } from '@tanstack/react-query'
export type Staff = {
  id: number
  name: string
  role: 'admin' | 'operator'
  mode: string
  model_source?: string
}
export type Paginated<T> = { page: number; size: number; total: number; items: T[] }
export type UserRow = {
  id: number
  name: string
  email: string | null
  demo: boolean
  created_at: string
  last_login: string | null
  goals: number
  active: number
  last_checkin: string | null
  checkins: number
}
export type Summary = {
  members: number
  new: number
  demos: number
  start: string
  end: string
  generated_at: string
  goals: Record<string, number>
  directions: Record<string, number>
  run_status: Record<string, number>
  runs: number
  calls: number
  tokens: number
  checkins: number
  checked_users: number
  done: number
  planned: number
  sets: number
  series: {
    day: string
    members: number
    checkins: number
    done: number
    runs: number
    failed: number
  }[]
}
export type PlanRow = {
  id: number
  user_id: number
  version: number | null
  status: string
  start: string
  fitness: boolean
  minutes: number
  done: number
  planned: number
}
export type Member = {
  id: number
  name: string
  email: string
  demo: boolean
  timezone: string
  created_at: string
  last_login: string | null
  sets: number
  completed: number
  runs: number
  checkins: number
  goal_count: number
  goals: {
    id: number
    title: string
    start: string
    minutes: number
    status: string
    version: number | null
  }[]
}
export type Run = {
  id: number
  user_id: number
  goal_id: number
  kind: string
  mode: string
  status: string
  created_at: string
  ended: string | null
  tokens: number
  calls: number
}
export type Detail = {
  id: number
  kind: string
  status: string
  mode: string
  attempts: number
  created_at: string
  ended: string | null
  nodes: { node: string; status: string; duration_ms: number; created_at: string }[]
  calls: {
    model: string
    node: string
    status: string
    duration_ms: number
    input_tokens: number
    output_tokens: number
  }[]
}
export type Audit = {
  id: number
  name: string
  role: string
  action: string
  target_id: number | null
  created_at: string
}
export const cache = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 10000, refetchOnWindowFocus: true } },
})
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}
export async function request<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
  method = body ? 'POST' : 'GET',
): Promise<T> {
  const res = await fetch('/api/v1/admin/' + path, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers:
      body instanceof Blob
        ? { 'Content-Type': body.type || 'application/octet-stream' }
        : body
          ? { 'Content-Type': 'application/json' }
          : {},
    body: body instanceof Blob ? body : body ? JSON.stringify(body) : undefined,
    signal,
  })
  if (!res.headers.get('content-type')?.includes('application/json'))
    throw new ApiError(
      res.status,
      res.status === 413 ? '图片或内容超出大小限制' : '暂时无法连接管理服务',
    )
  const json = await res.json()
  if (!res.ok) {
    if (res.status === 401 && path !== 'login' && cache.getQueryData(['me'])) {
      cache.clear()
      window.location.replace('/')
    }
    throw new ApiError(res.status, json.message)
  }
  return json.data
}
export function useReport<T>(path: string, interval = 0) {
  const detail = /^(users|runs)\/\d+$/.test(path)
  return useQuery<T>({
    ...(detail ? { gcTime: 0, staleTime: 0, refetchOnWindowFocus: false } : {}),
    queryKey: [path],
    queryFn: ({ signal }) => request<T>(path, undefined, signal),
    refetchInterval: interval || false,
  })
}
export function stamp(value?: string | null) {
  if (!value) return '—'
  if (value.length === 10) return value
  const d = new Date(value)
  return d.toLocaleString('sv-SE', { timeZone: 'Asia/Shanghai', hour12: false }).slice(0, 16)
}
export const count = (v: number) => v.toLocaleString('zh-CN')
export const states: Record<string, string> = {
  draft: '草稿',
  active: '进行中',
  archived: '已归档',
  completed: '已完成',
  rejected: '未采纳',
  SUCCESS: '成功',
  RUNNING: '运行中',
  FAILED: '失败',
  CANCELLED: '已取消',
  WAITING_CONFIRMATION: '待用户确认',
  PENDING: '排队中',
}
export const kinds: Record<string, string> = {
  plan: '目标规划',
  daily: '日程生成',
  assistant: '智能问答',
  teaching: '教学视频',
  memory: '记忆整理',
  summary: '阶段总结',
  checkin: '打卡反馈',
  review: '周期复盘',
}
export const roleName = (r: string) => (r === 'admin' ? '管理员' : '只读运营')
