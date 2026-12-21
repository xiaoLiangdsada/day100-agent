import { createContext, useContext, useEffect, type ReactNode } from 'react'
import { X, ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Profile, Goal, Board, Status } from './types'
import { Button } from './components/ui/button'
export { Button }
export type Hub = {
  profile: Profile
  goals: Goal[]
  gid: number
  board?: Board
  select: (id: number) => void
  openRun: (id: number) => void
  notify: (msg: string) => void
  act: (fn: () => Promise<unknown>, refresh?: boolean) => Promise<void>
  busy: boolean
}
export const Context = createContext<Hub | null>(null)
export function useHub() {
  return useContext(Context)!
}
export const labels: Record<Status, string> = {
  PENDING: '排队中',
  RUNNING: '运行中',
  WAITING_CONFIRMATION: '等待确认',
  SUCCESS: '已完成',
  FAILED: '失败',
  CANCELLED: '已取消',
}
export const kinds: Record<string, string> = {
  plan: '目标规划',
  review: '周期复盘',
  daily: '滚动行动',
  memory: '记忆提取',
  assistant: 'AI 助手',
  teaching: '教学视频',
  checkin: '每日打卡',
  summary: '目标总结',
}
export const taskLabels: Record<string, string> = {
  PENDING: '待开始',
  IN_PROGRESS: '进行中',
  COMPLETED: '已完成',
  DEFERRED: '已延期',
  SKIPPED: '已跳过',
}
export const pad = (n: number) => String(n).padStart(2, '0')
export function dayOffset(day: string, offset: number) {
  const d = new Date(day + 'T12:00:00Z')
  d.setUTCDate(d.getUTCDate() + offset)
  return d.toISOString().slice(0, 10)
}
export function dayLabel(day: string) {
  return new Date(day + 'T12:00:00').toLocaleDateString('zh-CN', {
    month: 'long',
    day: 'numeric',
    weekday: 'long',
  })
}
export const time = (value: string, timezone: string) =>
  new Date(value).toLocaleString('zh-CN', { timeZone: timezone, hour12: false })
export const minutes = (value: number) =>
  value < 60
    ? value + ' 分钟'
    : Math.floor(value / 60) + ' 小时' + (value % 60 ? ' ' + (value % 60) + ' 分钟' : '')
export function Modal({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') close()
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [close])
  return (
    <div
      className="backdrop"
      onClick={(e) => {
        if (e.currentTarget === e.target) close()
      }}
    >
      <section className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="row modal-head">
          <h2>{title}</h2>
          <Button aria-label="关闭" size="icon" variant="ghost" onClick={close}>
            <X />
          </Button>
        </div>
        <div className="modal-body stack">{children}</div>
      </section>
    </div>
  )
}
export function Head({ title, to, children }: { title: string; to?: string; children?: ReactNode }) {
  return (
    <div className="row">
      <h2>{title}</h2>
      {to ? (
        <Link to={to} className="link">
          查看全部 <ChevronRight size={15} />
        </Link>
      ) : (
        children
      )}
    </div>
  )
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>
}
export function Records({ data }: { data: Record<string, string> }) {
  const names: Record<string, string> = {
    achievements: '今日成果',
    unfinished: '待完成',
    problem: '遇到的问题',
    suggestion: '明日建议',
    result: '总结',
    evidence: '成果依据',
    next_step: '下一步',
  }
  return (
    <div className="records">
      {Object.entries(data).map(([k, v]) => (
        <div key={k}>
          <strong>{names[k] || k}</strong>
          {v}
        </div>
      ))}
    </div>
  )
}
