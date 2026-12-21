import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ArrowUpRight, CalendarDays, CheckCheck, Layers3, UsersRound, Workflow } from 'lucide-react'
import { count, stamp, states, useReport, type Staff, type Summary } from './api'
import { UserTable, Loading } from './Reports'

const tones = ['#18715a', '#f2bc64', '#86abbf', '#ab96d4', '#b9c8c2']
export function Overview({ staff }: { staff: Staff }) {
  const [days, setDays] = useState(7),
    [metric, show] = useState<'members' | 'runs'>('members')
  const { data: m, error, refetch } = useReport<Summary>('overview?days=' + days, 60000)
  if (!m) return <Loading error={error} reload={refetch} />
  const split = Object.entries(m.directions).map(([name, value]) => ({ name, value }))
  const cards = [
    {
      name: '注册用户',
      value: m.members,
      unit: '人',
      desc: '近' + days + '天新增 ' + count(m.new) + ' 人',
      Icon: UsersRound,
      to: '/users',
    },
    {
      name: '进行中目标',
      value: m.goals.active || 0,
      unit: '个',
      desc: '已完成 ' + (m.goals.completed || 0) + ' 个目标',
      Icon: Layers3,
      to: '/goals?status=active',
    },
    {
      name: '周期打卡',
      value: m.checkins,
      unit: '次',
      desc: count(m.checked_users) + ' 位用户参与',
      Icon: CheckCheck,
      to: '/users',
    },
    {
      name: 'Agent 运行',
      value: m.runs,
      unit: '次',
      desc:
        '成功 ' +
        count(m.run_status.SUCCESS || 0) +
        ' 次 · 失败 ' +
        count(m.run_status.FAILED || 0) +
        ' 次',
      Icon: Workflow,
      to: '/runs',
    },
  ]
  const second = metric === 'members' ? 'checkins' : 'failed'
  const names = metric === 'members' ? ['新增用户', '打卡次数'] : ['运行次数', '失败次数']
  return (
    <>
      <div className="heading">
        <div>
          <h1>数据总览</h1>
          <p>更新于 {stamp(m.generated_at)} · 北京时间</p>
        </div>
        <div className="period">
          <CalendarDays size={16} />
          {[7, 30, 90].map((n) => (
            <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>
              近 {n} 天
            </button>
          ))}
        </div>
      </div>
      {error && <div role="alert">暂时无法更新，以下保留上次查询的结果。</div>}
      <div className="cards">
        {cards.map(({ name, value, unit, desc, Icon, to }, i) => (
          <Link key={name} to={to} className="panel kpi">
            <div className="spread">
              <span>{name}</span>
              <div className={'symbol s' + i}>
                <Icon />
              </div>
            </div>
            <strong>
              {count(value)}
              <small>{unit}</small>
            </strong>
            <div className="spread">
              <p>{desc}</p>
              <ArrowUpRight size={15} />
            </div>
          </Link>
        ))}
      </div>
      <div className="analytics">
        <section className="panel graph">
          <div className="spread">
            <h2>运营趋势</h2>
            <div className="segment">
              <button aria-pressed={metric === 'members'} onClick={() => show('members')}>
                用户活跃
              </button>
              <button aria-pressed={metric === 'runs'} onClick={() => show('runs')}>
                Agent
              </button>
            </div>
          </div>
          <div className="legend">
            <span>
              <i />
              {names[0]}
            </span>
            <span>
              <i />
              {names[1]}
            </span>
          </div>
          <div className="plot">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <AreaChart data={m.series} margin={{ left: -23, right: 12, bottom: 0, top: 10 }}>
                <defs>
                  {['#197961', '#d89636'].map((color, i) => (
                    <linearGradient key={i} id={'area' + i} x1="0" x2="0" y1="0" y2="1">
                      <stop offset="0" stopColor={color} stopOpacity=".18" />
                      <stop offset="1" stopColor={color} stopOpacity="0" />
                    </linearGradient>
                  ))}
                </defs>
                <CartesianGrid vertical={false} stroke="#e9eeec" strokeDasharray="4 4" />
                <XAxis
                  dataKey="day"
                  tickFormatter={(v) => String(v).slice(5).replace('-', '/')}
                  axisLine={false}
                  tickLine={false}
                  minTickGap={22}
                  tickMargin={10}
                  tick={{ fill: '#72847f', fontSize: 11 }}
                />
                <YAxis
                  allowDecimals={false}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fill: '#72847f', fontSize: 11 }}
                />
                <Tooltip
                  contentStyle={{ borderRadius: 10, fontSize: 12, border: '1px solid #e2e9e6' }}
                />
                {[metric, second].map((v, i) => (
                  <Area
                    key={v}
                    isAnimationActive={false}
                    type="monotone"
                    name={names[i]}
                    dataKey={v}
                    strokeWidth={2.25}
                    stroke={i ? '#d89636' : '#197961'}
                    dot={days === 7 ? { r: 3, fill: 'white', strokeWidth: 2 } : false}
                    fill={'url(#area' + i + ')'}
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="panel chart-key">
          <div className="spread">
            <h2>进行中的目标</h2>
            <Link className="text-link" to="/goals?status=active">
              查看目标 <ArrowUpRight />
            </Link>
          </div>
          <div className="ring">
            {split.length > 0 && (
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <PieChart>
                  <Pie
                    data={split}
                    dataKey="value"
                    innerRadius={57}
                    outerRadius={76}
                    startAngle={90}
                    endAngle={-270}
                    paddingAngle={split.length > 1 ? 2 : 0}
                    cornerRadius={4}
                    isAnimationActive={false}
                  >
                    {split.map((row, i) => (
                      <Cell key={row.name} fill={tones[i]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
            <div>
              <b>{count(m.goals.active || 0)}</b>
              <small>目标总数</small>
            </div>
          </div>
          <div className="breakdown">
            {split.map(({ value, name }, i) => (
              <div key={name} className="spread">
                <span>
                  <i style={{ background: tones[i] }} />
                  {name}
                </span>
                <b>
                  {value} <small>{Math.round((value * 100) / m.goals.active)}%</small>
                </b>
              </div>
            ))}
            {!split.length && <p>暂无进行中的目标</p>}
          </div>
        </section>
      </div>
      <div className="analytics">
        <section className="panel">
          <div className="section-head spread">
            <h2>最近注册用户</h2>
            <Link className="text-link" to="/users">
              全部用户 <ArrowUpRight />
            </Link>
          </div>
          <UserTable staff={staff} brief />
        </section>
        <section className="panel job-stats">
          <div className="spread">
            <h2>Agent 运行概况</h2>
            <Link className="text-link" to="/runs">
              查看运行 <ArrowUpRight />
            </Link>
          </div>
          <div className="totals">
            <div>
              <b>{count(m.calls)}</b>
              <p>模型调用</p>
            </div>
            <div>
              <b>{count(m.tokens)}</b>
              <p>Token 用量</p>
            </div>
          </div>
          {['SUCCESS', 'WAITING_CONFIRMATION', 'RUNNING', 'PENDING', 'FAILED', 'CANCELLED'].map((s) => (
            <Link key={s} to={'/runs?status=' + s} className="spread mini">
              <span className={'status ' + s}>{states[s]}</span>
              <b>{count(m.run_status[s] || 0)}</b>
            </Link>
          ))}
        </section>
      </div>
      <div className="caption">
        当前周期 {m.start} 至 {m.end}，已完成 {count(m.done)} / {count(m.planned)} 项行动，记录{' '}
        {count(m.sets)} 组训练。用户总数含 {m.demos} 个演示账号。
      </div>
    </>
  )
}
