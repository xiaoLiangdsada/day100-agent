import { useState, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, PlayCircle } from 'lucide-react'
import { api, useRun, active } from '../api'
import { Button, useHub } from '../shared'
import type { Run } from '../types'
import './course.css'

type Chapter = { title: string; text: string; visual?: string; start?: number; end?: number }
type Result = {
  id: number
  goal_id: number | null
  task_id: number | null
  exercise_id: string
  title: string
  state: string
  mode: string
  progress: number
  label: string
  error: string
  review: string
  strategy: string
  playable: boolean
  chapters: Chapter[]
  seconds: number
  bytes: number
  limitation: string
  reused?: boolean
}
type Props = { task?: number; exercise?: string; topic?: string; library?: boolean; thread?: number }
const complete = (r: Result) => ['SUCCESS', 'FAILED', 'CANCELLED'].includes(r.state)
const clock = (seconds = 0) =>
  Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0')

export function Course(props: Props) {
  const [open, toggle] = useState(false)
  return (
    <details className="course" onToggle={(e) => toggle(e.currentTarget.open)}>
      <summary>
        <BookOpen size={17} />
        {props.library
          ? '我的微课 · 创建与播放'
          : props.task
            ? '开始学习 · 生成专属教学视频'
            : '为这个问题生成教学视频'}
      </summary>
      {open && <Workspace {...props} />}
    </details>
  )
}

function Workspace({ task, exercise, topic = '', library, thread }: Props) {
  const { gid } = useHub()
  const [title, change] = useState(topic.slice(0, 100))
  const [chosen, choose] = useState(0)
  const [busy, setBusy] = useState(false)
  const [msg, notice] = useState('')
  const [page, setPage] = useState(1)
  const path = '/teaching?size=40&page=' + page + (task ? '&task_id=' + task : '')
  const list = useQuery({
    queryKey: [path],
    queryFn: () => api<Result[]>(path),
    staleTime: 0,
    refetchInterval: (q) => (q.state.data?.some((row) => !complete(row)) ? 3400 : false),
  })
  const rows = (list.data || []).filter(
    (r) =>
      r.review !== 'withdrawn' &&
      (!exercise || exercise === r.exercise_id || r.id === chosen) &&
      (library || task || exercise || r.title === title || r.id === chosen),
  )
  const current = rows.find((r) => r.id === chosen) || rows[0]
  async function run(url: string, payload: object) {
    if (busy) return
    setBusy(true)
    notice('')
    try {
      const r = await api<Result>(url, payload)
      setPage(1)
      choose(r.id)
      notice(r.reused ? '已找到相同设置的课程，可直接继续。' : '')
      await list.refetch()
    } catch (e) {
      notice((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="stack compact">
      {library && <small>按主题生成，也可以从每日行动进入，让课程采用任务进度与要求。</small>}
      <form
        className="stack compact"
        onSubmit={(e) => {
          e.preventDefault()
          const f = new FormData(e.currentTarget)
          void run('/teaching', {
            topic: task || exercise ? '' : title.trim(),
            exercise_id: exercise || '',
            task_id: task,
            goal_id: task || (!library && gid) ? gid : undefined,
            level: f.get('level'),
            preference: f.get('preference'),
            pace: Number(f.get('pace')),
          })
        }}
      >
        {!task && !exercise && (
          <input
            aria-label="教学主题"
            required
            maxLength={100}
            placeholder="例如 Python 装饰器、英语自我介绍"
            value={title}
            onChange={(e) => change(e.target.value)}
          />
        )}
        <details>
          <summary>调整水平、偏好和语速</summary>
          <div className="stack compact">
            <input
              name="level"
              maxLength={80}
              placeholder="目前水平，例如有 Java 基础"
              aria-label="目前水平"
            />
            <input
              name="preference"
              maxLength={240}
              placeholder="学习偏好，例如多举生活中的例子"
              aria-label="学习偏好"
            />
            <select name="pace" aria-label="讲解语速" defaultValue="1">
              <option value=".85">慢速讲解</option>
              <option value="1">正常语速</option>
              <option value="1.2">快速讲解</option>
            </select>
          </div>
        </details>
        <Button size="sm" disabled={busy || (!exercise && !task && !title.trim())}>
          <PlayCircle size={16} />
          生成图文和视频
        </Button>
        <small>先出图文，视频在后台合成。相同内容会复用，动作教学需完成专业审核。</small>
      </form>
      {rows.length > 0 && (
        <label>
          我的课程
          <select
            aria-label="我的课程"
            value={current?.id}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {rows.map((r) => (
              <option key={r.id} value={r.id}>
                #{r.id} · {r.title} · {r.label}
              </option>
            ))}
          </select>
        </label>
      )}
      {(page > 1 || list.data?.length === 40) && (
        <div className="row">
          <button className="link" disabled={page === 1} onClick={() => setPage(page - 1)}>
            上一页
          </button>
          <span>第 {page} 页</span>
          <button
            className="link"
            disabled={list.data?.length !== 40}
            onClick={() => setPage(page + 1)}
          >
            下一页
          </button>
        </div>
      )}
      {(msg || list.error) && <p role="status">{msg || list.error?.message}</p>}
      {current && (
        <>
          <div className="row wrap">
            <strong>{current.title}</strong>
            <small role="status">
              {current.label} · {current.progress}%
            </small>
          </div>
          {current.mode === 'mock' && <small>演示脚本 · 未调用真实模型</small>}
          {current.limitation && <small>{current.limitation}</small>}
          {!complete(current) && (
            <>
              <progress value={current.progress} max={100} />
              <button
                className="link"
                onClick={() => void run('/teaching/' + current.id + '/cancel', {})}
                disabled={busy}
              >
                取消生成
              </button>
            </>
          )}
          {current.error && <p className="error">{current.error}</p>}
          {['CANCELLED', 'FAILED'].includes(current.state) && (
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => void run('/teaching/' + current.id + '/retry', {})}
            >
              重新尝试
            </Button>
          )}
          {current.state === 'SUCCESS' && !current.playable && (
            <p>
              {current.review === 'pending'
                ? '正在等待动作专业复核，暂不开放跟练。'
                : '这节课暂不可用，请选择其他课程。'}
            </p>
          )}
          {!!current.chapters.length && (
            <Study
              key={current.id}
              course={current}
              thread={current.goal_id === gid ? thread : undefined}
            />
          )}
        </>
      )}
    </div>
  )
}

function Study({ course: r, thread }: { course: Result; thread?: number }) {
  const video = useRef<HTMLVideoElement>(null)
  const [src, show] = useState('')
  const [loading, load] = useState(false)
  const [chapter, pick] = useState(0)
  const [issue, report] = useState('')
  const [id, follow] = useState(0)
  const [cid, remember] = useState(thread)
  const [waiting, wait] = useState(false)
  const { run, error, streamed } = useRun(id)
  const part = r.chapters[chapter]
  const base = '/teaching/' + r.id
  const tick = useRef(0)
  async function watch() {
    load(true)
    report('')
    try {
      await api(base + '/playback', {})
      show('/api/v1/auth/media/' + r.id)
    } catch (e) {
      report((e as Error).message)
    } finally {
      load(false)
    }
  }
  async function retryNative() {
    if (!src.includes('?')) {
      try {
        const { play } = await api<{ play: string }>('/auth/media/' + r.id + '/native', {})
        show('/api/v1/auth/media/' + r.id + '?play=' + encodeURIComponent(play))
        return
      } catch (e) {
        show('')
        report((e as Error).message)
        return
      }
    }
    show('')
    report('本次授权过期或播放器不支持该格式，请重新点播放。')
  }
  function seek(n: number) {
    tick.current = r.chapters[n].start || 0
    pick(n)
    if (video.current) video.current.currentTime = tick.current
  }
  async function submit(form: HTMLFormElement, ask: boolean) {
    const f = new FormData(form)
    wait(true)
    report('')
    try {
      if (ask) {
        const job = await api<Run>(base + '/ask', {
          message: f.get('question'),
          chapter: chapter + 1,
          seconds: tick.current,
          conversation_id: cid,
        })
        remember(job.conversation_id)
        follow(job.id)
      } else {
        await api(base + '/feedback', { category: f.get('category'), text: f.get('feedback') })
        report('反馈已提交')
      }
      form.reset()
    } catch (e) {
      report((e as Error).message)
    } finally {
      wait(false)
    }
  }
  return (
    <div className="stack compact">
      {r.playable &&
        (src ? (
          <video
            aria-label="专属教学视频"
            ref={video}
            playsInline
            controls
            preload="metadata"
            src={src}
            onError={() => void retryNative()}
            onLoadedMetadata={(e) => {
              e.currentTarget.currentTime = tick.current
            }}
            onTimeUpdate={(e) => {
              tick.current = e.currentTarget.currentTime
              const n = r.chapters.findIndex((c) => (c.end || 0) > tick.current)
              if (n >= 0) pick(n)
            }}
          />
        ) : (
          <Button variant="outline" disabled={loading} onClick={() => void watch()}>
            <PlayCircle />
            {loading
              ? '正在加载…'
              : '播放教学视频 · ' + clock(r.seconds) + ' · ' + (r.bytes / 1048576).toFixed(1) + ' MB'}
          </Button>
        ))}
      <nav aria-label="教学章节">
        {r.chapters.map((c, n) => (
          <button
            className="chip"
            key={n}
            type="button"
            aria-current={chapter === n ? 'step' : undefined}
            onClick={() => seek(n)}
          >
            {n + 1} {c.title}
          </button>
        ))}
      </nav>
      <article>
        <small>
          {part.start === undefined ? '重点讲解' : clock(part.start) + ' — ' + clock(part.end)}
        </small>
        <h3>
          {chapter + 1}. {part.title}
        </h3>
        <p>{part.text}</p>
        {part.visual && <pre>{part.visual}</pre>}
      </article>
      <details>
        <summary>完整图文教程与字幕</summary>
        {r.chapters.map((c, n) => (
          <article key={n}>
            <button className="link" onClick={() => seek(n)}>
              {n + 1}. {c.title} {c.start !== undefined && clock(c.start)}
            </button>
            <p>{c.text}</p>
            {c.visual && <pre>{c.visual}</pre>}
          </article>
        ))}
      </details>
      <form
        className="stack compact"
        onSubmit={(e) => {
          e.preventDefault()
          void submit(e.currentTarget, true)
        }}
      >
        <input
          aria-label="针对当前章节提问"
          name="question"
          placeholder="刚才这一步为什么要这样做？"
          maxLength={900}
          required
        />
        <Button disabled={waiting || active(run)} variant="outline" size="sm">
          问 AI 助手 · 第 {chapter + 1} 节
        </Button>
      </form>
      {id > 0 && (
        <p role="status">
          {run?.output.answer || streamed || run?.error || error?.message || '正在结合课程回答…'}
        </p>
      )}
      {r.task_id && <small>完成练习后，在行动详情填写耗时和成果。</small>}
      <details>
        <summary>反馈或举报课程</summary>
        <form
          className="stack compact"
          onSubmit={(e) => {
            e.preventDefault()
            void submit(e.currentTarget, false)
          }}
        >
          <select aria-label="反馈类型" name="category">
            <option value="feedback">课程建议</option>
            <option value="error">内容错误</option>
            <option value="unsafe">安全隐患</option>
          </select>
          <textarea name="feedback" required maxLength={400} aria-label="反馈说明" />
          <Button disabled={waiting} size="sm">
            提交反馈
          </Button>
        </form>
      </details>
      {issue && <p role="status">{issue}</p>}
    </div>
  )
}
