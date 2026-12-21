import { useFeed, type Direction } from '../components/Published'
import { useState } from 'react'
import { MinutesField } from '../components/MinutesField'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Check,
  Clock3,
  Code2,
  Dumbbell,
  BookOpen,
  Feather,
  Compass,
  ArrowRight,
  ArrowLeft,
  Route,
  LoaderCircle,
} from 'lucide-react'
import { newNonce, api, active, useData, useRun } from '../api'
import { useHub, Button, Modal, kinds, labels, pad, Head, minutes } from '../shared'
import type { Analysis, Plan, Proposal, Road, Run, Diff, Item, TrainingPreferences } from '../types'

export function Create() {
  const { data, error } = useFeed()
  if (!data) return <p>{error?.message || '正在加载目标方向…'}</p>
  return <Wizard directions={data.direction} />
}
function Wizard({ directions }: { directions: Direction[] }) {
  const { act, busy, profile, select, openRun } = useHub()
  const navigate = useNavigate()
  const [query] = useSearchParams()
  const fit = query.has('fitness') && directions.some((o) => o.icon === 'fitness')
  const [step, setStep] = useState(fit ? 1 : 0)
  const icons = { code: Code2, write: Feather, book: BookOpen, fitness: Dumbbell, flag: Compass }
  const options = [
    ...directions.map((d) => ({
      ...d,
      name: d.title,
      icon: icons[d.icon],
      isFitness: d.icon === 'fitness',
      desc: d.summary,
    })),
    {
      id: 0,
      name: '自定义',
      icon: Compass,
      isFitness: false,
      desc: '为自己的目标设定方向',
      example: '',
      outcome: '',
      minutes: null,
    },
  ]
  const initial = fit ? options.find((o) => o.isFitness)! : options[options.length - 1]
  const [choice, setChoice] = useState(fit ? initial.id : -1)
  const selected = choice === -1 ? initial : options.find((o) => o.id === choice)
  const [level, setLevel] = useState('')
  function changeStep(nextStep: number) {
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
    setStep(nextStep)
    window.scrollTo({ top: 0, behavior: 'instant' })
  }
  const direction = selected?.name || ''
  const fitness = !!selected?.isFitness
  const [pref, setPref] = useState<TrainingPreferences>({
    focus: '全身均衡',
    gear: '徒手',
    frequency: 3,
    standing_only: false,
  })
  const training = useData<
    (Omit<TrainingPreferences, 'frequency'> & { title: string; variant: 'A' | 'B' })[]
  >('/content/training', fitness)
  const matching = training.data?.filter(
    (t) => t.gear === pref.gear && t.focus === pref.focus && t.standing_only === pref.standing_only,
  )
  const unavailable = fitness && step > 0 && !matching?.length
  const [custom, setCustom] = useState('')
  const [title, setTitle] = useState(initial.example)
  const next = async (form: FormData) => {
    const data = Object.fromEntries(form)
    const run = await api<Run>('/goals', {
      ...data,
      direction: direction === '自定义' ? custom : direction,
      minutes: Number(data.minutes),
      training: fitness ? pref : undefined,
    })
    select(run.goal_id)
    navigate('/')
    openRun(run.id)
  }
  if (!selected)
    return (
      <section className="panel stack">
        <p>该方向已下架，请重新选择。</p>
        <Button
          onClick={() => {
            setChoice(options[0].id)
            setTitle(options[0].example)
            setStep(0)
          }}
        >
          返回选择方向
        </Button>
      </section>
    )
  return (
    <section className="panel wizard">
      <div className="steps">
        {['选择方向', '填写目标', '能力与时间'].map((v, i) => (
          <span className={i <= step ? 'on' : ''} key={v}>
            {i + 1} {v}
          </span>
        ))}
      </div>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault()
          if (unavailable || choice === -1 || busy) return
          if (step < 2) {
            changeStep(step + 1)
            return
          }
          const data = new FormData(e.currentTarget)
          void act(() => next(data))
        }}
      >
        <section hidden={step !== 0}>
          <h1>这 100 天，你想专注在哪里？</h1>
          <div className="directions">
            {options.map((o) => (
              <button
                type="button"
                key={o.name}
                aria-pressed={o.id === choice}
                className={o.id === choice ? 'chosen' : ''}
                onClick={() => {
                  if (o.id !== choice) {
                    setLevel('')
                    setChoice(o.id)
                    if (!title || title === selected.example) setTitle(o.example)
                  }
                }}
              >
                <o.icon size={23} />
                <h3>{o.name}</h3>
                <p>{o.desc}</p>
              </button>
            ))}
          </div>
          {choice === 0 && (
            <label>
              目标方向
              <input
                required={step === 0}
                pattern=".*\S.*"
                placeholder="例如，学习摄影"
                value={custom}
                maxLength={80}
                onChange={(e) => setCustom(e.target.value)}
              />
            </label>
          )}
        </section>
        <section hidden={step !== 1}>
          <div className="stack">
            <h1>{fitness ? '安排适合你的训练' : '100 天后，你想做到什么？'}</h1>
            {fitness && (
              <div className="fit-setup stack compact">
                <div className="two">
                  <label>
                    训练侧重
                    <select
                      value={pref.focus}
                      onChange={(e) => setPref({ ...pref, focus: e.target.value })}
                    >
                      {['全身均衡', '上肢', '下肢', '核心'].map((t) => (
                        <option key={t}>{t}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    可用器械
                    <select
                      value={pref.gear}
                      onChange={(e) => setPref({ ...pref, gear: e.target.value })}
                    >
                      {['徒手', '哑铃', '长弹力带'].map((t) => (
                        <option key={t}>{t}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="two">
                  <label>
                    训练频次
                    <select
                      value={pref.frequency}
                      onChange={(e) => setPref({ ...pref, frequency: +e.target.value })}
                    >
                      <option value={2}>每周 2 次</option>
                      <option value={3}>每周 3 次</option>
                    </select>
                  </label>
                  <label>
                    训练姿势
                    <select
                      value={Number(pref.standing_only)}
                      onChange={(e) => setPref({ ...pref, standing_only: !!+e.target.value })}
                    >
                      <option value={0}>站姿和地面动作</option>
                      <option value={1}>只做站姿动作</option>
                    </select>
                  </label>
                </div>
                <div className="fit-matching" aria-live="polite">
                  {matching?.length ? (
                    <>
                      <details>
                        <summary>已匹配训练模板 · 查看安排</summary>
                        {matching.map((t) => (
                          <p key={t.variant}>{t.title}</p>
                        ))}
                        {matching.length === 1 && <p>轮换到缺少模板的训练日时，将安排恢复记录。</p>}
                      </details>
                    </>
                  ) : (
                    <p>
                      {training.error?.message ||
                        (!matching
                          ? '正在匹配训练模板…'
                          : '暂无匹配的训练模板，请调整训练侧重、器械或姿势。')}
                    </p>
                  )}
                </div>
                <p>
                  需要一面稳固的墙。每次预留 10–24
                  分钟，其余日安排恢复记录。如有伤病或健康顾虑，请先咨询专业人士。
                </p>
              </div>
            )}
            <label>
              目标标题
              <input
                name="title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required={step === 1}
                minLength={2}
                maxLength={150}
                pattern=".*\S.*"
                placeholder={
                  fitness
                    ? '例如，每周规律运动'
                    : selected.icon === BookOpen
                      ? '例如，3 个月学习英语'
                      : '给你的目标起个名字'
                }
              />
            </label>
            <label>
              预期成果
              <input
                name="outcome"
                key={direction}
                defaultValue={selected.outcome}
                required={step === 1}
                pattern=".*\S.*"
                placeholder={
                  selected.icon === BookOpen
                    ? '例如，能独立用英语进行 3 分钟对话'
                    : '用一个具体结果描述怎样算完成'
                }
                maxLength={500}
              />
            </label>
            <label>
              开始日期
              <input name="start" type="date" defaultValue={profile.today} required={step === 1} />
            </label>
            <details className="goal-more">
              <summary>目标描述（选填）</summary>
              <textarea
                aria-label="目标描述"
                name="description"
                placeholder="为什么想做这件事？"
                maxLength={1500}
              />
            </details>
          </div>
        </section>
        <section hidden={step !== 2}>
          <div className="stack">
            <h1>从真实的起点出发</h1>
            <div className="level-field">
              <label>
                当前能力
                <input
                  name="level"
                  value={level}
                  onChange={(e) => setLevel(e.target.value)}
                  required={step === 2}
                  maxLength={300}
                  pattern=".*\S.*"
                  placeholder={
                    fitness ? '例如，能连续步行 20 分钟' : '选一个起点，或填写你现在能做到的事'
                  }
                />
              </label>
              <div className="flex flex-wrap gap-2">
                {['零基础', '学过一点', '能独立练习', '已有实践经验'].map((v) => (
                  <button
                    type="button"
                    key={v}
                    aria-pressed={level === v}
                    className={'chip ' + (level === v ? 'chosen' : '')}
                    onClick={() => setLevel(v)}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>
            <MinutesField
              key={direction}
              value={selected.minutes ?? (fitness ? Math.min(profile.minutes, 25) : profile.minutes)}
            />
            <p className="time-note">
              每天最多安排所选时长，工作日上限 {profile.minutes} 分钟，休息日
              {profile.weekend ? '上限 ' + profile.weekend + ' 分钟' : '不安排任务'}
              。可在个人设置中修改。
            </p>
            <details className="goal-more">
              <summary>现有资源和困难（选填）</summary>
              <label>
                现有资源
                <input
                  name="resources"
                  placeholder={fitness ? '例如，瑜伽垫、哑铃' : '例如，课程、书籍、练习环境'}
                  maxLength={500}
                />
              </label>
              <label>
                已知困难
                <textarea name="difficulties" placeholder="有哪些因素可能中断行动？" maxLength={500} />
              </label>
            </details>
          </div>
        </section>
        <div className="row wizard-footer">
          <Button
            type="button"
            variant="ghost"
            onClick={() => (step ? changeStep(step - 1) : navigate('/'))}
          >
            <ArrowLeft />
            {step ? '上一步' : '取消'}
          </Button>
          {unavailable && step === 2 && (
            <small role="alert">模板暂不可用，请返回上一步重新选择。</small>
          )}
          <Button disabled={busy || unavailable || choice === -1} type="submit">
            {step === 2 ? '开始分析' : '下一步'}
            <ArrowRight />
          </Button>
        </div>
      </form>
    </section>
  )
}

export function Timeline({
  road,
  day = 0,
  mark,
}: {
  road: Road
  day?: number
  mark?: (id: number) => void
}) {
  return (
    <div className="timeline">
      {road.phases.map((p, i) => {
        const current = day >= p.first && day <= p.last
        return (
          <section className={current ? 'current' : ''} key={i}>
            <div className="step-no">{p.reached ? <Check /> : pad(i + 1)}</div>
            <div className="row">
              <span className="sub">
                第 {p.first} – {p.last} 天
              </span>
              {current && <span className="pill">当前阶段</span>}
            </div>
            <h3>{p.title}</h3>
            <p>里程碑 · {p.milestone}</p>
            <p>验收 · {p.criteria}</p>
            <details>
              <summary>查看每周目标</summary>
              {road.weeks.map(
                (w, j) =>
                  j * 7 + 1 <= p.last &&
                  j * 7 + 7 >= p.first && (
                    <p key={j}>
                      第 {j + 1} 周 · {w}
                    </p>
                  ),
              )}
            </details>
            {mark && !p.reached && (
              <Button size="sm" variant="outline" onClick={() => mark(p.id)}>
                标记里程碑达成
              </Button>
            )}
            {p.reached && (
              <span className="pill">
                <Check /> 已达成
              </span>
            )}
          </section>
        )
      })}
    </div>
  )
}
export function Roadmap() {
  const { board: b, gid, act, notify, openRun } = useHub()
  const [v, setV] = useState(0)
  const { data: history } = useData<Plan>('/goals/' + gid + '/versions/' + v, !!v)
  if (!b?.plan) return null
  const plan = v ? history : b.plan
  return (
    <div className="grid-main">
      <section className="panel stack">
        <Head title="阶段与里程碑">
          <span className="pill">V{plan?.number}</span>
        </Head>
        {plan && (
          <>
            <Timeline
              road={plan}
              day={b.stats.day}
              mark={
                plan.number === b.plan.number
                  ? (id) =>
                      act(async () => {
                        await api('/goals/' + gid + '/milestones/' + id, {})
                        notify('里程碑已达成')
                      })
                  : undefined
              }
            />
            <details>
              <summary>该版本确认时的行动快照</summary>
              <Preview tasks={plan.document.tasks} />
            </details>
          </>
        )}
      </section>
      <aside className="stack">
        <section className="panel stack">
          <h2>版本历史</h2>
          {b.versions.map((x) => (
            <button
              key={x.number}
              className={'version ' + (plan?.number === x.number ? 'chosen' : '')}
              onClick={() => setV(x.number === b.plan!.number ? 0 : x.number)}
            >
              <strong>
                V{x.number} {x.number === b.plan!.number ? ' · 当前' : ''}
              </strong>
              <p>{x.reason}</p>
            </button>
          ))}
        </section>
        <section className="panel stack">
          <h2>目标总结</h2>
          {Object.values(b.goal.summary).map((v, i) => (
            <p key={i}>{v}</p>
          ))}
          <Button
            variant="outline"
            onClick={() =>
              act(async () => {
                const r = await api<Run>('/goals/' + gid + '/jobs/summary', {})
                openRun(r.id)
              })
            }
          >
            生成阶段总结
          </Button>
        </section>
      </aside>
    </div>
  )
}
function Preview({ tasks }: { tasks: Item[] }) {
  return (
    <div>
      {tasks.map((t, i) => (
        <details className="line" key={i}>
          <summary>
            {t.day.slice(5)} · {t.title} · {t.minutes} 分钟
          </summary>
          <p>{t.description}</p>
          {t.steps.map((v, j) => (
            <p key={j}>
              {j + 1}. {v}
            </p>
          ))}
          <p>验收 · {t.criteria}</p>
          {t.sources?.map((r) => (
            <small key={r.id}>
              参考 · {r.title} V{r.revision}
            </small>
          ))}
        </details>
      ))}
    </div>
  )
}
function AnalysisView({ data: a }: { data: Analysis }) {
  return (
    <div className="records">
      {[
        ['目标', a.summary],
        ['能力', a.ability],
        ['差距', a.gap],
        ['难度', a.difficulty],
        ['风险', a.risks],
        ['验收', a.success],
        ['成果', a.outcome],
      ].map(([k, v]) => (
        <div key={k}>
          <strong>{k}</strong>
          {v}
        </div>
      ))}
    </div>
  )
}
function Changes({ diff: d }: { diff: Diff }) {
  return (
    <div className="stack">
      <strong className="pill">
        <Clock3 />
        {minutes(d.old_minutes)} → {minutes(d.new_minutes)}
      </strong>
      <h3>变更 {d.changed.length} 项</h3>
      {d.changed.map(({ before, after }, i) => (
        <div className="compare" key={i}>
          <div>
            <small>原计划 · {before.day}</small>
            {before.title}
            <p>{before.minutes} 分钟</p>
          </div>
          <div>
            <small>调整后 · {after.day}</small>
            {after.title}
            <p>{after.minutes} 分钟</p>
          </div>
        </div>
      ))}
      <details open={!!d.added.length}>
        <summary>新增 {d.added.length} 项</summary>
        <Preview tasks={d.added} />
      </details>
      <details open={!!d.removed.length}>
        <summary>移除 {d.removed.length} 项</summary>
        <Preview tasks={d.removed} />
      </details>
    </div>
  )
}
export function RunDialog({ id, close }: { id: number; close: () => void }) {
  const { run: r, events, error } = useRun(id)
  const { act, busy, select, openRun } = useHub()
  const [answer, setAnswer] = useState('')
  const navigate = useNavigate()
  const out = r?.output || {}
  const action = (name: string, accept = true) =>
    act(async () => {
      const updated = await api<Run>('/runs/' + id + '/' + name, {
        answer,
        gate: out.gate,
        accept,
        version: out.base || 0,
      })
      setAnswer('')
      select(updated.goal_id)
    })
  const waiting = r?.status === 'WAITING_CONFIRMATION'
  const done = r?.status === 'SUCCESS'
  return (
    <Modal title={r ? kinds[r.kind] + ' · ' + labels[r.status] : '处理结果'} close={close}>
      {error && <p>{error.message}</p>}
      {r && (
        <>
          {r.mode === 'mock' && <p>当前使用本地规则模式</p>}
          {active(r) && (
            <div className="callout">
              <LoaderCircle className="animate-spin" />
              {events.at(-1)?.message || '正在处理'}
            </div>
          )}
          {r.kind === 'plan' && (
            <div className="progress-list">
              {[
                ['Planning', '生成规划'],
                ['TaskGeneration', '匹配与校验'],
                ['HumanApproval', '确认计划'],
              ].map(([n, v]) => (
                <span key={n} className={events.some((e) => e.node === n) ? 'on' : ''}>
                  {v}
                </span>
              ))}
            </div>
          )}
          {out.analysis && <AnalysisView data={out.analysis} />}
          {out.report && (
            <div className="stack compact">
              <h3>本周成果</h3>
              <p>{out.report.achievements}</p>
              <h3>下周建议</h3>
              <p>{out.report.suggestion}</p>
            </div>
          )}
          {out.achievements && <p>{out.achievements}</p>}
          {waiting && out.type === 'clarify' && (
            <>
              <h3>请补充目标信息</h3>
              {out.questions?.map((q) => (
                <p key={q}>{q}</p>
              ))}
              <textarea
                aria-label="补充信息"
                placeholder="在这里补充你的情况…"
                value={answer}
                maxLength={1500}
                onChange={(e) => setAnswer(e.target.value)}
              />
              <Button disabled={busy || !answer.trim()} onClick={() => action('resume')}>
                提交补充信息
              </Button>
            </>
          )}
          {out.verdict && (
            <div className="callout">
              <Route />
              {out.verdict.passed ? '评估通过' : '请人工复核'} · {out.verdict.reason}
            </div>
          )}
          {out.road?.phases && !out.diff && (
            <>
              <h2>百日路线图</h2>
              <Timeline road={out.road} />
            </>
          )}
          {out.revision && (
            <>
              <h3>
                调整依据 · V{out.base} → V{(out.base || 0) + 1}
              </h3>
              <p>{out.revision.reason}</p>
              <p>{out.revision.strategy}</p>
            </>
          )}
          {out.diff && <Changes diff={out.diff} />}
          {out.tasks && (
            <>
              <h3>
                {out.diff ? '调整后行动' : '首周行动'} · {out.tasks.length} 项
              </h3>
              <Preview tasks={out.tasks} />
            </>
          )}
          {waiting && out.type === 'approve' && (
            <div className="row approve">
              <Button variant="outline" disabled={busy} onClick={() => action('resume', false)}>
                {out.diff ? '拒绝调整' : '放弃计划'}
              </Button>
              <Button disabled={busy || out.verdict?.blocked} onClick={() => action('resume')}>
                {out.diff ? '确认调整' : '确认计划'}
              </Button>
            </div>
          )}
          {done && (
            <>
              <div className="callout">
                <Check />
                {out.rejected
                  ? '已拒绝，未应用变更'
                  : out.version
                    ? '计划 V' + out.version + ' 已生效'
                    : out.answer || out.suggestion || out.result || out.report?.focus || '执行已完成'}
              </div>
              {out.action && <p>{out.action}</p>}
              {out.proposal_id && (
                <Button onClick={() => openRun(out.proposal_id!)}>查看调整方案</Button>
              )}
              <Button
                disabled={busy}
                onClick={() => {
                  close()
                  navigate(r.kind === 'review' ? '/changes' : r.kind === 'checkin' ? '/review' : '/')
                }}
              >
                {r.kind === 'review' ? '查看调整历史' : r.kind === 'checkin' ? '查看复盘' : '回到今天'}
              </Button>
            </>
          )}
          {r.error && <p className="error">{r.error}</p>}
          {r.status === 'FAILED' && (
            <Button disabled={busy} onClick={() => action('retry')}>
              重新尝试
            </Button>
          )}
          {(active(r) || out.type === 'clarify') && (
            <Button variant="ghost" onClick={() => action('cancel')}>
              取消处理
            </Button>
          )}
        </>
      )}
    </Modal>
  )
}
export function Adjustments() {
  const { gid, openRun, act, busy, board } = useHub()
  const { data: list } = useData<Proposal[]>('/goals/' + gid + '/adjustments')
  return (
    <div className="stack">
      <section className="panel stack">
        <Head title="重新安排未来一周">
          <span className="pill">当前 V{board?.plan?.number}</span>
        </Head>
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault()
            const data = new FormData(e.currentTarget)
            void act(async () => {
              const r = await api<Run>('/goals/' + gid + '/jobs/review', {
                message: data.get('message'),
                minutes: Number(data.get('minutes')),
                nonce: newNonce(),
              })
              openRun(r.id)
            })
          }}
        >
          <label>
            调整原因
            <textarea
              name="message"
              required
              maxLength={1200}
              placeholder="例如，本周加班，希望保留实践，减少阅读时间"
            />
          </label>
          <label>
            每日上限（分钟）
            <input
              type="number"
              name="minutes"
              min="1"
              max="720"
              required
              defaultValue={board?.goal.minutes}
            />
          </label>
          <Button className="self-start" disabled={busy}>
            生成调整方案
          </Button>
        </form>
      </section>
      {list?.map((p) => (
        <section className="panel stack" key={p.id}>
          <Head title={'基于 V' + p.base + ' 的调整'}>
            <span className="pill">
              {
                (
                  {
                    pending: '待确认',
                    accepted: '已接受',
                    rejected: '已拒绝',
                    superseded: '基准版本已更新',
                    cancelled: '已取消',
                  } as Record<string, string>
                )[p.status]
              }
            </span>
          </Head>
          <details>
            <summary>查看调整前后差异</summary>
            <p>{p.diff.reason}</p>
            <p>{p.diff.strategy}</p>
            <Changes diff={p.diff} />
          </details>
          <Button variant="outline" onClick={() => openRun(p.run_id)}>
            {p.status === 'pending' ? '审核方案' : '处理结果'}
          </Button>
        </section>
      ))}
    </div>
  )
}
