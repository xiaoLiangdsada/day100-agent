import { Course } from '../components/Course'
import { TaskLesson } from '../components/TaskLesson'
import { Link, useSearchParams } from 'react-router-dom'
import { useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Check,
  Circle,
  Clock3,
  Flag,
  Play,
  PenLine,
  ArrowRight,
  CheckCheck,
} from 'lucide-react'
import { api, useData } from '../api'
import type { Task, Run, Board, Brief } from '../types'
import { Button, Head, Modal, dayOffset, dayLabel, useHub, taskLabels, Empty, Records } from '../shared'

export function Tasks({ tasks }: { tasks: Task[] }) {
  const [selected, setSelected] = useState<Task>()
  const { act, notify, busy, profile } = useHub()
  function change(task: Task, data: object) {
    void act(async () => {
      await api('/tasks/' + task.id, { ...data, revision: task.revision }, 'PATCH')
      setSelected(undefined)
      notify('行动已更新')
    })
  }
  if (!tasks.length) return <Empty>这天没有安排，留一点时间给自己。</Empty>
  return (
    <div>
      {tasks.map((t) => {
        const done = t.status === 'COMPLETED'
        const pending = ['PENDING', 'IN_PROGRESS'].includes(t.status)
        return (
          <div className={'task ' + (done ? 'done' : '')} key={t.id}>
            <button className="round" aria-label={'提交成果 ' + t.title} onClick={() => setSelected(t)}>
              {done ? <Check /> : <Circle />}
            </button>
            <button className="task-body" onClick={() => setSelected(t)}>
              <h3>{t.title}</h3>
              <div className="meta">
                <span>
                  <Clock3 />
                  {t.minutes} 分钟
                </span>
                <span className={t.priority === '高' ? 'urgent' : ''}>
                  <Flag />
                  {t.priority}优先级
                </span>
                <span>{t.kind}</span>
              </div>
            </button>
            {t.workout?.length && t.day === profile.today && pending ? (
              <Button size="sm" asChild>
                <Link to="/training">{t.status === 'PENDING' ? '开始训练' : '继续训练'}</Link>
              </Button>
            ) : !t.workout?.length && t.status === 'PENDING' && t.day <= profile.today ? (
              <Button
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => change(t, { status: 'IN_PROGRESS' })}
              >
                <Play />
                开始
              </Button>
            ) : (
              <button className={pending ? 'pill' : 'sub'} onClick={() => setSelected(t)}>
                {taskLabels[t.status]}
              </button>
            )}
          </div>
        )
      })}
      {selected && (
        <TaskDetails
          key={selected.id}
          task={selected}
          close={() => setSelected(undefined)}
          save={(data) => change(selected, data)}
        />
      )}
    </div>
  )
}
function TaskDetails({
  task: t,
  close,
  save,
}: {
  task: Task
  close: () => void
  save: (x: object) => void
}) {
  const { profile, busy, gid } = useHub()
  const { data: daily } = useData<Brief>('/goals/' + gid + '/brief?day=' + t.day)
  const [postpone, setPostpone] = useState('')
  const pending = ['IN_PROGRESS', 'PENDING'].includes(t.status)
  return (
    <Modal title="行动详情" close={close}>
      <h2>{t.title}</h2>
      <p>{t.description}</p>
      <div className="row">
        <span className="pill">{taskLabels[t.status]}</span>
        {t.day} · 预计 {t.minutes} 分钟
      </div>
      <div className="stack compact">
        {t.steps.map((x, i) => (
          <p key={i}>
            {i + 1}. {x}
          </p>
        ))}
      </div>
      <div className="callout">
        <CheckCheck />
        {t.criteria}
      </div>
      {daily && <TaskLesson brief={daily} task={t.id} />}
      {daily && !daily.rows.some((r) => r.task_id === t.id && (r.lesson || r.exercise_id)) && (
        <Course task={t.id} />
      )}
      {!!t.sources?.length && (
        <details className="line">
          <summary>计划采用的资料 · {t.sources.length}</summary>
          {t.sources.map((r) => (
            <div key={r.id}>
              <b>
                {r.title} · V{r.revision}
              </b>
              <p>{r.summary}</p>
            </div>
          ))}
        </details>
      )}
      {t.feedback && <p>行动反馈 · {t.feedback}</p>}
      {t.postponed_to && <p>已延期至 {t.postponed_to}</p>}
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault()
          const form = new FormData(e.currentTarget)
          const status = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement)?.value
          save({
            status: status || undefined,
            note: form.get('note'),
            actual: Number(form.get('actual')),
            link: form.get('link') || null,
            postponed_to: status === 'DEFERRED' ? postpone : undefined,
          })
        }}
      >
        <label>
          实际耗时（分钟）
          <input name="actual" type="number" defaultValue={t.actual} min="0" max="1440" required />
        </label>
        <label>
          完成说明与备注 · 提交练习成果
          <textarea name="note" defaultValue={t.note} maxLength={1200} />
        </label>
        <label>
          成果链接
          <input name="link" defaultValue={t.link} placeholder="https://" type="url" />
        </label>
        {pending && !t.workout?.length && (
          <details>
            <summary>延期或跳过</summary>
            <div className="stack compact">
              <input
                aria-label="延期日期"
                type="date"
                value={postpone}
                onChange={(e) => setPostpone(e.target.value)}
                min={dayOffset(t.day > profile.today ? t.day : profile.today, 1)}
              />
              <div className="row">
                <Button variant="outline" value="DEFERRED" disabled={!postpone || busy}>
                  确认延期
                </Button>
                <Button variant="ghost" value="SKIPPED" disabled={busy}>
                  跳过任务
                </Button>
              </div>
            </div>
          </details>
        )}
        <div className="row">
          <Button variant="outline" disabled={busy}>
            保存备注
          </Button>
          {pending && !!t.workout?.length && t.day === profile.today && (
            <Button asChild>
              <Link to="/training">逐组记录</Link>
            </Button>
          )}
          {pending && !t.workout?.length && t.day <= profile.today && (
            <Button disabled={busy} value="COMPLETED">
              <Check />
              完成任务
            </Button>
          )}
        </div>
      </form>
    </Modal>
  )
}
export function CheckinForm({ b, day }: { b: Board; day: string }) {
  const { act, busy, openRun } = useHub()
  const saved = b.checkins.find((v) => v.day === day)
  const todayTraining = day === b.today && !!b.goal.training
  const recovery = todayTraining
    ? b.tasks.find((t) => t.kind === '恢复' && ['PENDING', 'IN_PROGRESS'].includes(t.status))
    : undefined
  const { data: progress } = useData<Brief>('/goals/' + b.goal.id + '/brief', todayTraining)
  const [show, set] = useState(false)
  if (saved)
    return (
      <section className="panel stack">
        <Head title="当日已打卡">
          <span className="pill">{saved.score} / 5 分</span>
        </Head>
        <p>
          {saved.completed} · {saved.actual} 分钟
        </p>
        <Records data={saved.feedback} />
      </section>
    )
  if (
    todayTraining &&
    b.tasks.some((t) => t.workout?.length && ['IN_PROGRESS', 'PENDING'].includes(t.status))
  )
    return (
      <Link className="link" to="/training">
        完成训练或提前结束后打卡 <ArrowRight />
      </Link>
    )
  if (day > b.today || day < b.goal.start || b.goal.status !== 'active') return null
  return (
    <>
      <Button onClick={() => set(true)}>
        <PenLine />
        记录打卡
      </Button>
      {show && (
        <Modal title={dayLabel(day) + ' · 每日打卡'} close={() => set(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              const data = Object.fromEntries(new FormData(e.currentTarget))
              void act(async () => {
                const r = await api<Run>('/goals/' + b.goal.id + '/checkins', {
                  day,
                  ...data,
                  score: +data.score,
                  actual: +data.actual,
                  available: +data.available,
                  recovery_revision:
                    data.recovery_revision !== undefined ? +data.recovery_revision : undefined,
                })
                set(false)
                openRun(r.id)
              })
            }}
          >
            <label>
              今天完成了什么？
              <textarea
                required
                name="completed"
                maxLength={1200}
                defaultValue={
                  todayTraining && progress?.total_sets
                    ? '记录 ' +
                      progress.sets +
                      '/' +
                      progress.total_sets +
                      ' 组，' +
                      (progress.stopped ? '提前结束' : progress.next ? '尚未练完' : '已完成训练')
                    : day === b.today
                      ? b.tasks
                          .filter((t) => t.status === 'COMPLETED')
                          .map((t) => t.title)
                          .join('、')
                      : ''
                }
              />
            </label>
            <div className="two">
              <label>
                今日投入（分钟）
                <input
                  name="actual"
                  type="number"
                  min="0"
                  max="1440"
                  required
                  defaultValue={b.stats.series[day]?.actual || 0}
                />
              </label>
              <label>
                自我评分
                <select name="score" defaultValue="4">
                  {[5, 4, 3, 2, 1].map((v) => (
                    <option key={v} value={v}>
                      {v} 分
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label>
              遇到的困难
              <input name="difficulty" maxLength={1000} />
            </label>
            <label>
              今日成果
              <input name="achievement" maxLength={1000} />
            </label>
            <div className="two">
              <label>
                明日状态
                <input name="tomorrow" maxLength={500} />
              </label>
              <label>
                明日可用（分钟）
                <input
                  name="available"
                  type="number"
                  min="0"
                  max="720"
                  required
                  defaultValue={b.goal.minutes}
                />
              </label>
            </div>
            {recovery && (
              <label className="flex-row items-center">
                <input
                  type="checkbox"
                  name="recovery_revision"
                  value={recovery.revision}
                  style={{ minHeight: 18, width: 18, accentColor: 'var(--accent)' }}
                />
                同时完成今天的恢复与体感记录
              </label>
            )}
            <Button disabled={busy}>提交打卡</Button>
          </form>
        </Modal>
      )}
    </>
  )
}
export function Actions({ b }: { b: Board }) {
  const [params, setParams] = useSearchParams()
  const selected = params.get('day')
  const day =
    selected && /^\d{4}-\d{2}-\d{2}$/.test(selected) && !Number.isNaN(Date.parse(selected))
      ? selected
      : b.today
  const setDay = (value: string) => setParams({ day: value }, { replace: true })
  const { data } = useData<Task[]>('/goals/' + b.goal.id + '/tasks?day=' + day, day !== b.today)
  const tasks = day === b.today ? b.tasks : data || []
  const { act, openRun } = useHub()
  return (
    <div className="stack">
      <section className="panel stack">
        <div className="row wrap">
          <h2>{dayLabel(day)}</h2>
          <div className="flex items-center gap-2">
            <Button
              size="icon"
              variant="ghost"
              aria-label="前一天"
              onClick={() => setDay(dayOffset(day, -1))}
            >
              <ChevronLeft />
            </Button>
            <input
              type="date"
              aria-label="切换日期"
              value={day}
              onChange={(e) => e.target.value && setDay(e.target.value)}
            />
            <Button
              size="icon"
              variant="ghost"
              aria-label="后一天"
              onClick={() => setDay(dayOffset(day, 1))}
            >
              <ChevronRight />
            </Button>
          </div>
        </div>
        <p>
          共 {tasks.length} 项 · 预计 {tasks.reduce((n, t) => n + t.minutes, 0)} 分钟 · 实际{' '}
          {tasks.reduce((n, t) => n + t.actual, 0)} 分钟
        </p>
        <Tasks tasks={tasks} />
        <div className="row wrap">
          {day !== b.today ? (
            <Button variant="outline" onClick={() => setDay(b.today)}>
              回到今天
            </Button>
          ) : (
            <Button
              variant="ghost"
              onClick={() =>
                act(async () => openRun((await api<Run>('/goals/' + b.goal.id + '/jobs/daily', {})).id))
              }
            >
              补齐未来七天 <ArrowRight />
            </Button>
          )}
        </div>
      </section>
      <CheckinForm key={day} b={b} day={day} />
    </div>
  )
}
