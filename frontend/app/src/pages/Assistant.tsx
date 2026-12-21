import { Course } from '../components/Course'
import { TaskLesson } from '../components/TaskLesson'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, History, RefreshCw, Send, Sparkles, PlayCircle, Clock3 } from 'lucide-react'
import { newNonce, active, api, useData, useRun } from '../api'
import type { Run, Brief, Output, Period, ProgressRow } from '../types'
import { Button, time, useHub, pad, labels, Modal } from '../shared'
import { useFeed, audience } from '../components/Published'
import { useTutorial, ProgressTable, useCatalog } from '../components/Movement'

function Week({ now, prev }: { now: Period; prev: Period }) {
  return (
    <div className="fit-table">
      <table aria-label="两周对比">
        <thead>
          <tr>
            <th>时间</th>
            <th>完成</th>
            <th>用时</th>
            <th>打卡</th>
          </tr>
        </thead>
        <tbody>
          {[now, prev].map((w, i) => (
            <tr key={i}>
              <td>
                {i ? '前七天' : '最近七天'}
                <small>
                  {w.start.slice(5)} – {w.end.slice(5)}
                </small>
              </td>
              <td>{w.planned ? w.done + '/' + w.planned : '无安排'}</td>
              <td>{w.actual} 分</td>
              <td>{w.checked} 天</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
function Record({
  out,
  live,
  onGuide,
  refresh,
}: {
  out: Output
  live?: Brief
  onGuide: (id: string | ProgressRow) => void
  refresh?: () => void
}) {
  const { board, openRun, busy } = useHub()
  const old = out.brief
  const fresh = live && old?.day === live.day ? live : undefined
  const stale = !!(
    fresh &&
    old &&
    (fresh.version !== old.version ||
      fresh.checked !== old.checked ||
      JSON.stringify(fresh.rows) !== JSON.stringify(old.rows))
  )
  const b = fresh || old
  const safety = out.topic === 'safety'
  const guide = stale && out.topic !== 'tutorial' ? b?.next?.exercise_id : out.exercise_id
  const { data: catalog } = useCatalog(!!guide)
  const exercise = catalog?.find((x) => x.id === guide)
  const action =
    b && stale && !out.propose && out.topic !== 'tutorial'
      ? b.next
        ? '下一项 · ' + b.next.name + (b.next.sets ? '，第 ' + (b.next.done! + 1) + ' 组' : '')
        : b.stopped
          ? '已提前结束，实绩已保留。'
          : '没有待执行的行动。'
      : out.action
  return (
    <div className="stack coach-response">
      <div className="reply">
        {stale && b && !safety && out.topic === 'progress'
          ? b.total_sets
            ? '最新进度 · 已记录 ' +
              b.sets +
              '/' +
              b.total_sets +
              ' 组，完成 ' +
              b.done +
              '/' +
              b.rows.length +
              ' 个动作。'
            : '最新进度 · 完成 ' + b.done + '/' + b.rows.length + ' 项。'
          : out.answer}
      </div>
      {out.source && (
        <small>
          {out.source}
          {out.references?.map((v) => ' · ' + v.title + ' V' + v.revision)}
        </small>
      )}
      {refresh && !b && out.teaching_topic && (
        <Course key={out.question} topic={out.teaching_topic} thread={out.conversation_id} />
      )}
      {refresh && b && !safety && out.topic === 'tutorial' && !guide && !out.lesson && b.next && (
        <Course
          task={b.next.task_id}
          exercise={b.next.exercise_id || undefined}
          thread={out.conversation_id}
        />
      )}
      {out.topic === 'create' && (
        <Link to="/create" className="link">
          填写目标并生成计划 <ArrowRight />
        </Link>
      )}
      {out.topic === 'memory' && (
        <Link to="/settings" className="link">
          确认或管理记忆 <ArrowRight />
        </Link>
      )}
      {refresh &&
        b &&
        !safety &&
        !out.propose &&
        (out.topic === 'tutorial'
          ? b.fitness
            ? !!guide
            : !!out.lesson
          : out.topic === 'progress' || out.lesson) && (
          <TaskLesson
            key={out.question + '-' + b.day}
            brief={b}
            requested={stale && out.topic !== 'tutorial' ? undefined : out.lesson}
            exercise={guide}
            assistant
          />
        )}
      {stale && (
        <div className="row wrap">
          <small>回答后进度有变化，下表已同步最新记录。</small>
          <Button variant="outline" size="sm" onClick={refresh} disabled={busy}>
            <RefreshCw />
            重新提问
          </Button>
        </div>
      )}
      {b && !safety && (
        <div className="stack compact">
          <div className="row wrap">
            <strong>
              {b.day} · {b.fitness ? '训练' : '行动'}进度
            </strong>
            <small>
              V{b.version}
              {b.phase ? ' · 第 ' + b.index + ' 天 · ' + b.phase.title : ''} ·{' '}
              {b.checked ? '已打卡' : '未打卡'}
            </small>
          </div>
          {out.topic === 'week' && out.week && out.previous && !stale ? (
            <Week now={out.week} prev={out.previous} />
          ) : (
            <ProgressTable rows={b.rows} next={b.next} onGuide={onGuide} />
          )}
          {b.objective && out.topic === 'plan' && <small>阶段验收 · {b.phase?.criteria}</small>}
        </div>
      )}
      {action && !safety && !(out.topic === 'tutorial' && refresh && !!exercise) && (
        <div className="coach-step">
          {!!exercise?.frames.length && (
            <button onClick={() => onGuide(exercise.id)} aria-label={'打开' + exercise.name + '教程'}>
              <img src={exercise.frames.at(-1)} alt="" />
            </button>
          )}
          <div className="stack compact">
            <strong>
              {out.topic === 'tutorial'
                ? b?.fitness
                  ? '动作要点'
                  : '练习建议'
                : out.propose
                  ? '计划调整'
                  : '下一步'}
            </strong>
            <div>{action}</div>
            <div className="flex flex-wrap gap-3">
              {exercise && (
                <button className="link" onClick={() => onGuide(exercise.id)}>
                  <PlayCircle />
                  查看{exercise.name}教程
                </button>
              )}
              {refresh && b && board && board.goal.status === 'active' && !out.propose && (
                <Link className="link" to={b.fitness ? '/training' : '/actions'}>
                  {b.day !== board.today
                    ? '查看今日安排'
                    : b.next?.exercise_id
                      ? b.sets
                        ? '继续训练'
                        : '开始训练'
                      : !b.next && !b.checked
                        ? '去打卡'
                        : '查看行动'}{' '}
                  <ArrowRight />
                </Link>
              )}
            </div>
          </div>
        </div>
      )}
      {out.proposal_id && (
        <Button variant="outline" onClick={() => openRun(out.proposal_id!)}>
          查看调整方案 <ArrowRight />
        </Button>
      )}
    </div>
  )
}

export function PreparingAssistant({ planning, loading }: { planning?: Run; loading: boolean }) {
  const { board, openRun } = useHub()
  const { run, events } = useRun(planning?.id || 0)
  const current = run || planning
  const running = active(current)
  const awaiting = current?.status === 'WAITING_CONFIRMATION'
  return (
    <section className="panel stack assistant-wait">
      <span className="mark">
        <Sparkles size={22} />
      </span>
      <h1>
        {loading
          ? '正在读取目标…'
          : running
            ? '正在准备你的行动计划'
            : awaiting
              ? '计划等你确认'
              : current
                ? '继续完成规划'
                : '先告诉我你的目标'}
      </h1>
      {!loading && (
        <>
          {board && <strong>{board.goal.title}</strong>}
          <p>
            计划生效后，我会结合当天的任务和完成记录，讲解下一步怎么做。有配套视频时，可以直接在回答里播放。
          </p>
          {current ? (
            <>
              <small role="status">
                {running && events.length ? events.at(-1)?.message : labels[current.status]}
              </small>
              <Button onClick={() => openRun(current.id)}>
                {awaiting ? '查看并确认' : '查看规划进度'}
                <ArrowRight />
              </Button>
              <Link className="link" to="/plan">
                查看全部目标
              </Link>
            </>
          ) : (
            <Button asChild>
              <Link to="/create">
                新建目标
                <ArrowRight />
              </Link>
            </Button>
          )}
        </>
      )}
    </section>
  )
}

interface Thread {
  id: number
  title: string
  goal_id: number | null
}
export function Assistant({ planning, loading }: { planning?: Run; loading: boolean }) {
  const { act, gid, busy } = useHub()
  const listPath = '/conversations' + (gid ? '?gid=' + gid : '')
  const { data: threads = [], isLoading, error } = useData<Thread[]>(listPath)
  const [chosen, select] = useState<number | null>(null)
  const [manager, manage] = useState(false)
  const current = threads.find((t) => t.id === chosen) || threads[0]
  function create() {
    void act(async () => {
      const saved = await api<Thread>('/conversations', { goal_id: gid || null, title: '新对话' })
      select(saved.id)
      manage(false)
    })
  }
  if (error) return <p role="alert">{error.message}</p>
  if (isLoading || loading) return <p>正在读取会话…</p>
  return (
    <>
      <div className="thread-bar">
        <button onClick={() => manage(true)}>
          <History size={17} />
          <span>{current?.title || '对话记录'}</span>
        </button>
        <button onClick={create} disabled={busy}>
          ＋ 新对话
        </button>
      </div>
      {manager && (
        <Modal title="历史对话" close={() => manage(false)}>
          {threads.length === 0 && <p>暂无对话</p>}
          {threads.map((t) => (
            <div className="thread-item" key={t.id}>
              <button
                aria-pressed={current?.id === t.id}
                onClick={() => {
                  select(t.id)
                  manage(false)
                }}
              >
                {t.title}
              </button>
              <button
                className="link"
                onClick={() => {
                  const title = window.prompt('对话名称', t.title)?.trim()
                  if (title) void act(() => api('/conversations/' + t.id, { title }, 'PATCH'))
                }}
              >
                重命名
              </button>
              <button
                onClick={() => {
                  if (window.confirm('删除这次对话和其中的消息？已保存的长期记忆需在设置中单独删除。'))
                    void act(async () => {
                      await api('/conversations/' + t.id, undefined, 'DELETE')
                      if (t.id === current?.id) select(null)
                    })
                }}
              >
                删除
              </button>
            </div>
          ))}
          <Button onClick={create}>新建对话</Button>
        </Modal>
      )}
      <ThreadView key={current?.id || 0} thread={current} planning={planning} select={select} />
    </>
  )
}

function ThreadView({
  thread,
  planning,
  select,
}: {
  thread?: Thread
  planning?: Run
  select: (id: number) => void
}) {
  const { act, gid, board, profile, openRun, busy } = useHub()
  const [text, write] = useState(''),
    [pending, setPending] = useState(''),
    [id, setId] = useState(0)
  const [past, more] = useState<Run[]>([])
  const [last, end] = useState(false)
  const { data: runs = [], error: historyError } = useData<Run[]>(
    '/conversations/' + thread?.id + '/messages',
    !!thread,
  )
  const { data: brief, error: briefError } = useData<Brief>('/goals/' + gid + '/brief', !!board?.plan)
  const { show, dialog } = useTutorial()
  const { run, events, error, streamed } = useRun(id)
  useEffect(() => {
    if (!id) {
      const started = runs.find(active)
      if (started) setId(started.id)
    }
  }, [runs, id])
  const messages = [...runs, ...past].filter((r) => r.output.question)
  const latest = run?.output.question && run.id > (messages[0]?.id || 0) ? run : messages[0]
  const older = messages.filter((m) => m.id !== latest?.id)
  const sending = active(run) || !!(id && !run && !error)
  const fitness = !!board?.goal.training
  const { data: contents } = useFeed()
  const prompts = (contents?.prompt || []).filter((p) => audience(p.scope, fitness)).map((p) => p.title)
  function send(q: string) {
    if (!q.trim() || sending || busy) return
    void act(async () => {
      const cid =
        thread?.id ||
        (!gid ? (await api<Thread>('/conversations', { title: q.trim().slice(0, 32) })).id : undefined)
      const result = await api<Run>(
        gid ? '/goals/' + gid + '/jobs/assistant' : '/conversations/' + cid + '/messages',
        {
          message: q.trim(),
          nonce: newNonce(),
          conversation_id: gid ? cid : undefined,
        },
      )
      if (!thread && result.conversation_id) select(result.conversation_id)
      document.querySelector<HTMLInputElement>('.coach-input input:focus')?.blur()
      setId(result.id)
      setPending(q)
      write('')
      window.scrollTo(0, 0)
    })
  }
  return (
    <div className="coach-grid">
      <section className="stack panel coach-main">
        <div className="row wrap">
          <div className="flex items-center gap-3">
            <span className="mark">
              <Sparkles size={18} />
            </span>
            <div>
              <h2>Day100 成长助手</h2>
              <small>
                {profile.mode === 'mock' ? '演示模式 · 本地规则' : '可以聊知识、计划和练习'}
              </small>
            </div>
          </div>
        </div>
        <Course library thread={thread?.id} />
        {older.length > 0 && (
          <details className="coach-archive">
            <summary>
              <History size={15} /> 前 {older.length} 条对话
            </summary>
            {!last && runs.length === 30 && (
              <button
                className="link"
                onClick={() =>
                  void act(async () => {
                    const previous = await api<Run[]>(
                      '/conversations/' +
                        thread?.id +
                        '/messages?before=' +
                        (past.at(-1) || runs.at(-1))?.id,
                    )
                    more([...past, ...previous])
                    end(previous.length < 30)
                  }, false)
                }
              >
                加载更早的消息
              </button>
            )}
            {older.map((m) => (
              <details key={m.id}>
                <summary>
                  {m.output.question} <small>{time(m.created_at, profile.timezone)} · 当时记录</small>
                </summary>
                <Record out={m.output} onGuide={show} />
              </details>
            ))}
          </details>
        )}
        <div aria-live="polite" className="stack compact">
          {sending ? (
            <>
              <div className="mine">{pending || '正在查询…'}</div>
              <p role="status">{streamed || events.at(-1)?.message || '正在理解问题…'}</p>
            </>
          ) : latest ? (
            <>
              <div className="mine">{latest.output.question}</div>
              <Record
                out={latest.output}
                live={brief}
                onGuide={show}
                refresh={() => send(latest.output.question!)}
              />
            </>
          ) : (
            <div className="coach-empty">
              <h1>今天想聊点什么？</h1>
              <p>可以问知识、聊想法，也能一起拆解目标。需要查看个人进度时，我会核对你的真实记录。</p>
              {!board?.plan && <PreparingAssistant planning={planning} loading={false} />}
            </div>
          )}
          {(error || run?.error || briefError || historyError) && (
            <p className="error">
              {error?.message || run?.error || briefError?.message || historyError?.message}{' '}
              {run?.error && (
                <button className="link" onClick={() => openRun(run.id)}>
                  查看与重试
                </button>
              )}
            </p>
          )}
        </div>
        {(!board?.plan || board.goal.status === 'active') && (
          <div className="stack compact coach-input">
            <div className="flex flex-wrap gap-2">
              {prompts.map((q) => (
                <button key={q} className="chip" onClick={() => write(q)}>
                  {q}
                </button>
              ))}
            </div>
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                send(text)
              }}
            >
              <input
                aria-label="输入问题"
                autoComplete="off"
                enterKeyHint="send"
                placeholder="发消息，或询问今天的任务…"
                required
                value={text}
                maxLength={1200}
                onChange={(e) => write(e.target.value)}
              />
              <Button aria-label="发送" disabled={busy || sending || !text.trim()}>
                <Send />
              </Button>
            </form>
          </div>
        )}
        {board?.plan && board.goal.status !== 'active' && <p>目标已结束，历史对话可继续查看。</p>}
      </section>
      {board?.plan && (
        <details className="panel coach-side">
          <summary>当前目标与今日实绩</summary>
          <div className="stack compact">
            <div className="stack compact">
              <div className="fit-eyebrow">当前目标 · V{board?.plan?.number}</div>
              <h2>{board?.goal.title}</h2>
              <p>
                {brief?.phase
                  ? 'DAY ' + pad(brief.index) + ' / 100 · ' + brief.phase.title
                  : '暂无当前阶段'}
              </p>
            </div>
            {brief && (
              <div className="line stack compact">
                <div className="row">
                  <strong>今日实绩</strong>
                  <small>{brief.checked ? '已打卡' : '未打卡'}</small>
                </div>
                <div className="coach-number">
                  {brief.total_sets
                    ? brief.sets + ' / ' + brief.total_sets + ' 组'
                    : brief.done + ' / ' + brief.rows.length + ' 项'}
                </div>
                <progress
                  value={brief.total_sets ? brief.sets : brief.done}
                  max={brief.total_sets || brief.rows.length || 1}
                />
                <p>
                  <Clock3 size={14} />{' '}
                  {brief.total_sets && !brief.actual && !brief.checked
                    ? '用时待填写'
                    : '实际 ' + brief.actual + ' 分钟'}{' '}
                  · 计划 {brief.minutes} 分钟
                </p>
                <p>{brief.objective}</p>
              </div>
            )}
            <Link className="link" to={fitness ? '/training' : '/actions'}>
              {fitness ? '进入训练中心' : '打开每日行动'}
              <ArrowRight />
            </Link>
          </div>
        </details>
      )}
      {dialog}
    </div>
  )
}
