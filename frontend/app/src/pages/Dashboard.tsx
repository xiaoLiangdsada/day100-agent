import { Link } from 'react-router-dom'
import {
  Area,
  AreaChart,
  BarChart,
  Bar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts'
import { ArrowUpRight, Check, Sparkles, ChevronRight, ArrowRight, Clock3 } from 'lucide-react'
import { Landscape } from '../components/Scenery'
import { Tasks, CheckinForm } from './Actions'
import { Button, Head, dayOffset, useHub, Empty, Records, minutes, pad } from '../shared'
import type { Board, Run, Brief, TrainingSummary } from '../types'
import { TaskLesson } from '../components/TaskLesson'
import { newNonce, api, useData } from '../api'
function Heatmap({ b }: { b: Board }) {
  return (
    <section className="panel stack">
      <Head title="百日打卡">
        <span className="sub">已打卡 {b.stats.checked} 天</span>
      </Head>
      <div className="heat">
        {Array.from({ length: 100 }, (_, i) => {
          const d = dayOffset(b.goal.start, i),
            s = b.stats.series[d]
          return (
            <span
              key={d}
              title={d + ' · ' + (s?.checked ? minutes(s.actual) : '未打卡')}
              className={
                (s?.checked
                  ? s.actual >= b.goal.minutes * 0.8
                    ? 'full'
                    : s.actual >= b.goal.minutes * 0.4
                      ? 'part'
                      : 'low'
                  : '') + (d === b.today ? ' now' : '')
              }
            />
          )
        })}
      </div>
      <div className="row">
        <small>{b.goal.start} 起</small>
        <div className="scale">
          少 <i />
          <i />
          <i />
          <i /> 多
        </div>
      </div>
    </section>
  )
}
function Trend({ b, rate = false }: { b: Board; rate?: boolean }) {
  const data = Array.from({ length: 7 }, (_, i) => {
    const date = dayOffset(b.today, i - 6)
    return { name: date.slice(5).replace('-', '/'), value: b.stats.series[date]?.actual || 0 }
  })
  const color = 'var(--accent)'
  return (
    <section className="panel stack">
      <Head title={rate ? '每周完成率' : '投入时间趋势'}>
        <span className="sub">{rate ? '按计划周 · %' : '最近 7 天 · 分钟'}</span>
      </Head>
      <div className="chart">
        <ResponsiveContainer width="100%" height="100%">
          {rate ? (
            <BarChart data={b.stats.weeks}>
              <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4" />
              <XAxis dataKey="week" axisLine={false} tickLine={false} tickFormatter={(v) => 'W' + v} />
              <YAxis domain={[0, 100]} width={28} axisLine={false} tickLine={false} />
              <Tooltip />
              <Bar name="完成率" dataKey="rate" fill={color} radius={[5, 5, 0, 0]} maxBarSize={45} />
            </BarChart>
          ) : (
            <AreaChart data={data} margin={{ left: -18, right: 15, top: 8, bottom: 0 }}>
              <defs>
                <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
                  <stop stopColor={color} stopOpacity=".19" />
                  <stop offset="1" stopColor={color} stopOpacity=".01" />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="3 4" />
              <XAxis dataKey="name" tickMargin={10} tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} width={48} />
              <Tooltip
                contentStyle={{
                  background: 'var(--paper)',
                  border: '1px solid var(--line)',
                  borderRadius: 10,
                }}
              />
              <Area
                isAnimationActive={false}
                type="monotone"
                dataKey="value"
                name="投入分钟"
                stroke={color}
                strokeWidth={2.4}
                fill="url(#fill)"
                dot={{ r: 3, strokeWidth: 2, fill: 'var(--paper)' }}
              />
            </AreaChart>
          )}
        </ResponsiveContainer>
      </div>
    </section>
  )
}
export function Home({ b }: { b: Board }) {
  const { stats: s, plan, tasks } = b
  const phase = plan?.phases.find((p) => p.first <= s.day && p.last >= s.day)
  const { data: brief } = useData<Brief>('/goals/' + b.goal.id + '/brief')
  const done = tasks.filter((t) => t.status === 'COMPLETED').length
  const Monday = dayOffset(b.today, -((new Date(b.today + 'T12:00:00').getDay() + 6) % 7))
  const planned = tasks.reduce((n, t) => n + t.minutes, 0)
  const focus = brief?.next
  return (
    <div className="stack home">
      <section className="daily-cover">
        <Landscape />
        <div className="cover-top">
          <div className="tag">
            DAY {pad(s.day)} <span>/ 100</span>
          </div>
          <Link to="/roadmap">
            路线图 <ArrowUpRight size={15} />
          </Link>
        </div>
        <h1>{phase?.title || (b.goal.start > b.today ? '计划即将开始' : '回顾百日成长')}</h1>
        <div className="cover-progress">
          <span>已打卡 {s.checked} 天</span>
          <span>剩余 {s.remaining} 天</span>
        </div>
        <progress value={s.day} max="100" />
      </section>
      <div className="day-strip">
        {['一', '二', '三', '四', '五', '六', '日'].map((name, i) => {
          const d = dayOffset(Monday, i)
          const checked = s.series[d]?.checked
          return (
            <Link
              to={'/actions?day=' + d}
              key={d}
              aria-label={'查看 ' + d + ' 行动'}
              aria-current={d === b.today ? 'date' : undefined}
            >
              <small>{name}</small>
              <b>{Number(d.slice(-2))}</b>
              {checked ? <Check size={12} /> : <i />}
            </Link>
          )
        })}
      </div>
      <section className="panel daily-card">
        <div className="row">
          <h2>今日行动</h2>
          <Link className="link" to="/actions">
            日历 <ChevronRight />
          </Link>
        </div>
        <div className="daily-meta">
          <span>
            {done} / {tasks.length} 项完成
          </span>
          <span>
            <Clock3 size={13} />
            {planned} 分钟
          </span>
        </div>
        {brief && brief.total_sets > 0 && (
          <Link className="fit-now" to="/training">
            <div>
              <strong>
                {focus ? '下一组 · ' + focus.name : brief.stopped ? '已提前结束' : '今日训练已完成'}
              </strong>
              <p>
                已记录 {brief.sets}/{brief.total_sets} 组 ·{' '}
                {focus?.sets
                  ? '第 ' + (focus.done! + 1) + ' 组，目标 ' + focus.target + focus.unit
                  : '查看实绩'}
              </p>
            </div>
            <ArrowRight size={18} />
          </Link>
        )}
        <Tasks tasks={tasks} />
        {brief && <TaskLesson key={brief.day + '-' + brief.version} brief={brief} />}
        <div className="checkin-bar">
          <CheckinForm b={b} day={b.today} />
        </div>
      </section>
      <Link to="/assistant" className="coach-link">
        <span>
          <Sparkles />
        </span>
        <div>
          <h3>{focus ? '下一步建议' : '和助手聊聊'}</h3>
          <p>
            {focus?.first || b.checkins[0]?.feedback.suggestion || '看看这一周的进展，准备下一次行动。'}
          </p>
        </div>
        <ChevronRight />
      </Link>
      <section className="panel stack compact">
        <Head title="本周进展" to="/review" />
        <div className="personal-counts">
          <div>
            <b>{b.week.checked}</b>
            <small>打卡天数</small>
          </div>
          <div>
            <b>{b.week.rate}%</b>
            <small>行动完成率</small>
          </div>
          <div>
            <b>{b.week.actual}</b>
            <small>投入分钟</small>
          </div>
        </div>
      </section>
    </div>
  )
}
export function Review({ b }: { b: Board }) {
  const { act, busy, openRun, gid } = useHub()
  const { data: training } = useData<TrainingSummary>(
    '/goals/' + gid + '/training?days=7',
    !!b.goal.training,
  )
  return (
    <div className="stack">
      <div className="row wrap">
        <h2>执行与复盘</h2>
        <Button
          disabled={busy}
          onClick={() =>
            act(async () => {
              const r = await api<Run>('/goals/' + gid + '/jobs/review', { nonce: newNonce() })
              openRun(r.id)
            })
          }
        >
          生成每周复盘
        </Button>
      </div>
      {training && (
        <section className="panel stack compact">
          <Head title="近七天训练" to="/training?tab=history" />
          <div className="fit-stats">
            <div>
              <b>
                {training.sessions} / {training.planned}
              </b>
              <small>完成训练（次）</small>
            </div>
            <div>
              <b>
                {training.sets} / {training.target}
              </b>
              <small>实记组数</small>
            </div>
            <div>
              <b>{training.hard}</b>
              <small>感觉吃力的组</small>
            </div>
          </div>
          {training.hard >= 2 && <p>已有多组感觉吃力，生成复盘时会提出减量方案，经确认后生效。</p>}
        </section>
      )}
      <div className="grid-main">
        <Trend b={b} rate />
        <Trend b={b} />
        <Heatmap b={b} />
        <section className="panel stack">
          <Head title="阶段完成度">
            <span className="pill">调整 {b.adjustments} 次</span>
          </Head>
          {b.stats.stages.map((s, i) => (
            <div key={i} className="row">
              <span>{s.title}</span>
              <small>{s.reached ? '里程碑达成' : s.done + ' / ' + s.planned + ' 项'}</small>
            </div>
          ))}
        </section>
      </div>
      <section className="panel stack">
        <h2>周复盘报告</h2>
        {!b.reviews.length && <Empty>尚未生成报告</Empty>}
        {b.reviews.map(({ id, end, report: r, stats: s, run_id }, i) => (
          <details className="line" open={!i} key={id}>
            <summary>
              {s.start} — {end} · 完成率 {s.rate}%
            </summary>
            <p>
              完成 {s.done} / {s.planned} · 延期 {s.deferred} · 实际 {s.actual} 分钟 · 偏差 {s.delta}{' '}
              分钟
            </p>
            <div className="records">
              {[
                ['本周成果', r.achievements],
                ['遇到的问题', r.problems],
                ['偏差原因', r.causes],
                ['能力变化', r.growth],
                ['下周重点', r.focus],
                ['调整建议', r.suggestion],
              ].map(([k, v]) => (
                <div key={k}>
                  <strong>{k}</strong>
                  {v}
                </div>
              ))}
            </div>
            <Button variant="outline" size="sm" onClick={() => openRun(run_id)}>
              {r.adjust ? '查看调整建议' : '查看执行详情'}
            </Button>
          </details>
        ))}
      </section>
      <section className="panel stack">
        <h2>每日打卡</h2>
        {!b.checkins.length && <Empty>还没有打卡记录</Empty>}
        {b.checkins.map((c) => (
          <details className="line" key={c.id}>
            <summary>
              {c.day} · {c.actual} 分钟 · 自评 {c.score} 分
            </summary>
            <p>{c.completed}</p>
            <p>{c.achievement}</p>
            <p>{c.difficulty}</p>
            <Records data={c.feedback} />
          </details>
        ))}
      </section>
    </div>
  )
}
