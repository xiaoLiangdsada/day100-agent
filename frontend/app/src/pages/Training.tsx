import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ArrowRight,
  Check,
  Clock3,
  Dumbbell,
  MessageCircle,
  Pause,
  Play,
  RotateCcw,
  Undo2,
} from 'lucide-react'
import { api, cache, newNonce, useData } from '../api'
import { Button, Head, Empty, Modal, pad, useHub, taskLabels, dayLabel } from '../shared'
import type { Brief, Board, Exercise, ProgressRow, TrainingSummary } from '../types'
import { CheckinForm, Tasks } from './Actions'
import { Learning, useFeed } from '../components/Published'
import { Guidance, Library, ProgressTable, useExercise, useTutorial } from '../components/Movement'

function Countdown({ seconds, auto = false }: { seconds: number; auto?: boolean }) {
  const [left, setLeft] = useState(seconds)
  const [end, setEnd] = useState(() => (auto ? Date.now() + seconds * 1000 : 0))
  useEffect(() => {
    if (!end) return
    const update = () => {
      const value = Math.max(0, Math.ceil((end - Date.now()) / 1000))
      setLeft(value)
      if (!value) setEnd(0)
    }
    const id = window.setInterval(update, 250)
    return () => window.clearInterval(id)
  }, [end])
  return (
    <div className="fit-clock">
      <Clock3 size={17} />
      <span>{auto ? '建议休息' : '动作计时'}</span>
      <b>
        {pad(Math.floor(left / 60))}:{pad(left % 60)}
      </b>
      <Button
        size="icon"
        type="button"
        variant="ghost"
        aria-label={end ? '暂停计时' : '开始计时'}
        onClick={() => {
          if (end) setEnd(0)
          else {
            setLeft(left || seconds)
            setEnd(Date.now() + (left || seconds) * 1000)
          }
        }}
      >
        {end ? <Pause /> : <Play />}
      </Button>
      <Button
        size="icon"
        type="button"
        aria-label="重置计时"
        variant="ghost"
        onClick={() => {
          setEnd(0)
          setLeft(seconds)
        }}
      >
        <RotateCcw />
      </Button>
    </div>
  )
}

function Session({
  b,
  ex,
  row,
  save,
  rest,
  onStop,
}: {
  b: Brief
  ex: Exercise
  row: ProgressRow
  save: (v: object) => void
  rest: number
  onStop: () => void
}) {
  const { busy } = useHub()
  const final = b.sets + 1 === b.total_sets
  const [effort, rate] = useState('适中')
  const [nonce] = useState(newNonce)
  return (
    <section className="panel fit-player">
      <div className="stack compact">
        <div className="row">
          <h2>{ex.name}</h2>
          <span className="pill">
            {ex.group} · 第 {row.done! + 1} / {row.sets} 组
          </span>
        </div>
        <Guidance ex={ex} />
      </div>
      <form
        className="stack fit-form"
        onSubmit={(e) => {
          e.preventDefault()
          const data = new FormData(e.currentTarget)
          save({
            nonce,
            revision: row.revision,
            exercise_id: ex.id,
            number: row.done! + 1,
            value: Number(data.get('value')),
            kg: Number(data.get('kg')) || null,
            effort,
            actual: Number(data.get('actual')) || null,
          })
        }}
      >
        <div>
          <small>本组目标</small>
          <h1>
            {row.target} {ex.unit}
          </h1>
          <p>交替动作按两侧合计。以实际完成量为准。</p>
        </div>
        {rest > 0 && <Countdown seconds={rest} auto />}
        {ex.unit === '秒' && <Countdown seconds={row.target!} />}
        <div className="flex gap-3">
          <label className="flex-1">
            实际{ex.unit === '秒' ? '秒数' : '次数'}
            <input
              name="value"
              key={row.revision}
              type="number"
              inputMode="numeric"
              min="1"
              max={ex.unit === '秒' ? 3600 : 500}
              required
              placeholder={'填写' + ex.unit + '数'}
            />
          </label>
          {ex.gear.includes('哑铃') && (
            <label className="flex-1">
              单只重量（kg）
              <input
                name="kg"
                type="number"
                inputMode="decimal"
                step="0.1"
                min="0.1"
                max="500"
                placeholder="可选"
              />
            </label>
          )}
        </div>
        <fieldset>
          <legend>这组感觉如何？</legend>
          <div className="fit-rate">
            {['轻松', '适中', '吃力'].map((e) => (
              <button key={e} type="button" aria-pressed={e === effort} onClick={() => rate(e)}>
                {e}
              </button>
            ))}
          </div>
        </fieldset>
        {effort === '吃力' && <p>先休息，动作变形或不适就结束训练，无需补量。</p>}
        {final && (
          <label>
            本次训练总时长（分钟）
            <input
              name="actual"
              type="number"
              inputMode="numeric"
              min="1"
              max="1440"
              required
              placeholder="包含热身和休息"
            />
          </label>
        )}
        <div className="stack compact">
          <Button disabled={busy}>
            <Check />
            {final ? '完成训练' : '记录这一组'}
          </Button>
          <Button type="button" variant="ghost" onClick={onStop} disabled={busy}>
            提前结束
          </Button>
        </div>
      </form>
    </section>
  )
}

function Today({ board }: { board: Board }) {
  const { gid, act, busy, notify } = useHub()
  const path = '/goals/' + gid + '/brief'
  const { data: b, error } = useData<Brief>(path)
  const { data: ex, error: catalogError } = useExercise(b?.next)
  const { show, dialog } = useTutorial()
  const [stopping, stop] = useState(false),
    [rest, setRest] = useState(0)
  if (error || catalogError || !b)
    return <Empty>{error?.message || catalogError?.message || '正在核对训练计划…'}</Empty>
  const row = b.next
  const task = board.tasks.find((t) => t.workout?.length)
  const enabled = board.goal.status === 'active'
  const active = enabled && task && row?.exercise_id
  const undo = enabled && task && b.last_set && !b.stopped && !b.checked
  function submit(url: string, data: object | undefined, method: string) {
    void act(async () => {
      await cache.cancelQueries({ queryKey: [path] })
      const updated = await api<Brief>(url, data, method).catch(async (err: Error) => {
        await cache.invalidateQueries({ queryKey: [path] })
        throw err
      })
      cache.setQueryData([path], updated)
      const root = '/goals/' + gid
      // Intermediate sets already return a complete snapshot. Only settlement changes the totals.
      cache.setQueryData<Board>(
        [root],
        (old) =>
          old && {
            ...old,
            tasks: old.tasks.map((t) =>
              t.id === updated.rows[0]?.task_id
                ? {
                    ...t,
                    revision: updated.rows[0].revision,
                    status: !updated.next ? 'COMPLETED' : updated.sets ? 'IN_PROGRESS' : 'PENDING',
                    actual: updated.actual,
                  }
                : t,
            ),
          },
      )
      await cache.invalidateQueries({
        predicate: (q) => {
          const k = String(q.queryKey[0])
          return (
            k.startsWith(root + '/training?') ||
            k.startsWith(root + '/tasks?') ||
            (k === root && (!updated.next || method === 'DELETE'))
          )
        },
      })
      setRest(method === 'POST' ? row?.rest || 0 : 0)
      notify(
        method === 'DELETE'
          ? '最近一组已撤销'
          : updated.next
            ? '本组已保存'
            : '训练已完成，可记录今日感受',
      )
      document.querySelector('.fit-player')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, false)
  }
  return (
    <div className="stack">
      <div className="fit-intro">
        <div>
          <span className="fit-eyebrow">
            DAY {pad(b.index)} / 100 · {b.phase?.title || '日程'}
          </span>
          <h1>{task?.title || (b.recovery ? '恢复与体感记录' : board.goal.title)}</h1>
          <p>
            {dayLabel(b.day)} · {board.goal.training?.gear} · 每周 {board.goal.training?.frequency} 次{' '}
            {b.minutes > 0 && ' · 预计 ' + b.minutes + ' 分钟'}
          </p>
        </div>
        {b.total_sets > 0 && (
          <div className="fit-total">
            <span>
              已记录 <b>{b.sets}</b> / {b.total_sets} 组
            </span>
            <progress value={b.sets} max={b.total_sets} />
          </div>
        )}
      </div>
      {active && ex && (
        <Session
          key={row.revision}
          b={b}
          row={row}
          ex={ex}
          rest={rest}
          onStop={() => stop(true)}
          save={(v) => submit('/tasks/' + row.task_id + '/sets', v, 'POST')}
        />
      )}
      {!active && (
        <section className="panel stack">
          <Head
            title={
              b.recovery
                ? '今天不安排力量训练'
                : b.stopped
                  ? '训练已提前结束'
                  : b.total_sets && b.total_sets === b.sets
                    ? '今日训练已完成'
                    : '今天没有训练安排'
            }
          />
          {b.recovery && (
            <>
              <p>可以回顾上次的体感和困难，给身体留出恢复时间。</p>
              <Tasks tasks={board.tasks} />
            </>
          )}
          {b.stopped && <p>已保留 {b.sets} 组实绩。可以在打卡时补充提前结束的原因。</p>}
          {b.upcoming && (
            <p>
              下次训练 · {b.upcoming.day} · {b.upcoming.title}
            </p>
          )}
          {!b.rows.length && (
            <Link to="/actions" className="link">
              查看日历或补齐未来七天 <ArrowRight />
            </Link>
          )}
          {b.rows.length > 0 && (
            <div className="row wrap">
              <CheckinForm b={board} day={board.today} />
              <Button asChild variant="outline">
                <Link to="/review">查看复盘</Link>
              </Button>
            </div>
          )}
        </section>
      )}
      {b.total_sets > 0 && (
        <section className="panel stack">
          <Head title="今日训练进度">
            {undo ? (
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() =>
                  submit(
                    '/tasks/' + task.id + '/sets/' + b.last_set + '?revision=' + task.revision,
                    undefined,
                    'DELETE',
                  )
                }
              >
                <Undo2 />
                撤销上一组
              </Button>
            ) : null}
          </Head>
          <ProgressTable rows={b.rows} next={b.next} onGuide={show} />
          <div className="row wrap">
            <small>点击动作名称查看分解图和教程</small>
            <Link to="/assistant" className="link">
              <MessageCircle />
              问问助手
            </Link>
          </div>
        </section>
      )}
      {stopping && task && (
        <Modal title="提前结束今天的训练？" close={() => stop(false)}>
          <p>保留已记录的 {b.sets} 组，其余动作标为跳过。确认后今天不能再补录。</p>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              const f = new FormData(e.currentTarget)
              void act(async () => {
                await api(
                  '/tasks/' + task.id,
                  {
                    status: 'SKIPPED',
                    actual: Number(f.get('minutes')),
                    note: f.get('note'),
                    revision: task.revision,
                  },
                  'PATCH',
                )
                stop(false)
                notify('已保留训练记录')
              })
            }}
          >
            <label>
              实际时长（分钟）
              <input type="number" name="minutes" min="0" max="1440" required />
            </label>
            <label>
              原因（可选）
              <input name="note" maxLength={1200} />
            </label>
            <Button disabled={busy}>确认提前结束</Button>
          </form>
        </Modal>
      )}
      {dialog}
    </div>
  )
}

function History() {
  const { gid } = useHub()
  const [days, set] = useState(7)
  const { data, error } = useData<TrainingSummary>('/goals/' + gid + '/training?days=' + days)
  const { show, dialog } = useTutorial()
  if (!data) return <Empty>{error?.message || '正在读取记录…'}</Empty>
  return (
    <div className="stack">
      <section className="panel stack">
        <Head title="训练记录">
          <div className="fit-filter">
            {[7, 30, 100].map((i) => (
              <button className="chip" key={i} aria-pressed={i === days} onClick={() => set(i)}>
                {i} 天
              </button>
            ))}
          </div>
        </Head>
        <div className="fit-stats">
          <div>
            <b>
              {data.sessions} / {data.planned}
            </b>
            <small>完成训练（次）</small>
          </div>
          <div>
            <b>
              {data.sets} / {data.target}
            </b>
            <small>实记组数</small>
          </div>
          <div>
            <b>{data.hard}</b>
            <small>感觉吃力的组</small>
          </div>
        </div>
      </section>
      {!data.history.length && <Empty>这段时间尚无训练安排。</Empty>}
      {data.history.map((session, i) => (
        <details className="panel" key={session.day} open={i === 0}>
          <summary>
            {session.day} · {session.title} ·{' '}
            {session.status === 'SKIPPED' ? '提前结束' : taskLabels[session.status]} ·{' '}
            {session.actual ? session.actual + ' 分钟' : '时长未填'}
          </summary>
          <div className="mt-4">
            <ProgressTable rows={session.rows} onGuide={show} />
            {session.note && <p>{session.note}</p>}
          </div>
        </details>
      ))}
      {dialog}
    </div>
  )
}

export function Training() {
  const { board, goals, select } = useHub()
  const [query, setQuery] = useSearchParams()
  const tab = query.get('tab') || 'today'
  const { data: feed } = useFeed()
  const fitnessDirection = feed?.direction.find((d) => d.icon === 'fitness')
  const fitness = goals.filter((g) => g.training && g.status === 'active')
  const isFit = !!board?.goal.training && !!board.plan
  return (
    <div className="stack fitness">
      <div className="row wrap">
        <div className="fit-tabs">
          {[
            ['today', '今日训练'],
            ['library', '动作库'],
            ['history', '训练记录'],
            ['learn', '教程'],
          ].map(([key, name]) => (
            <button key={key} aria-pressed={tab === key} onClick={() => setQuery({ tab: key })}>
              {name}
            </button>
          ))}
        </div>
        {isFit && (
          <Link className="link" to="/assistant">
            向助手提问 <ArrowRight />
          </Link>
        )}
      </div>
      {tab === 'learn' ? (
        <Learning />
      ) : tab === 'library' ? (
        <Library />
      ) : isFit ? (
        tab === 'history' ? (
          <History />
        ) : (
          <Today board={board} />
        )
      ) : (
        <>
          <div className="fit-intro fit-start">
            <div className="stack compact">
              <div className="fit-eyebrow">DAY 01 / 100</div>
              <h1>从第一组开始</h1>
              <p>按时间和器械安排练习，逐组记录，按体感复盘。</p>
              <div className="flex flex-wrap gap-2 mt-2">
                {fitness.map((g) => (
                  <Button key={g.id} onClick={() => select(g.id)}>
                    <Dumbbell />
                    切换到 {g.title}
                  </Button>
                ))}
                {fitnessDirection && (
                  <Button asChild variant={fitness.length ? 'outline' : 'default'}>
                    <Link to="/create?fitness=1">
                      创建健身目标 <ArrowRight />
                    </Link>
                  </Button>
                )}
              </div>
            </div>
            <img alt="徒手深蹲示意图" src="/movements/bodyweight-squat/end.webp" />
          </div>
          <Library />
        </>
      )}
    </div>
  )
}
