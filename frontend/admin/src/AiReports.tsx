import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AreaChart, Area, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import { ArrowLeft, ArrowUpRight, Clock3, GitBranch, Layers, TerminalSquare } from 'lucide-react'
import { useReport, stamp, states, kinds, type Paginated } from './api'
import { Loading } from './Reports'
type Metrics = { count: number; mean: number | null; p95: number | null }
type Board = Metrics & {
  success: number
  tokens: number
  cost: number
  unpriced: number
  missing: number
  errors: Record<string, number>
  series: { day: string; calls: number; tokens: number }[]
  nodes: (Metrics & { name: string })[]
}
type Log = {
  id: number
  run_id: number
  user_id: number
  workflow_id: string
  request_id: string
  created_at: string
  model: string
  node: string
  status: string
  prompt_version: number
  tools: string[]
  metrics: { provider?: string; usage?: boolean; error?: string; stage?: string; cost?: number }
  duration_ms: number
  input_tokens: number
  output_tokens: number
}
type Step = {
  id: number
  node: string
  phase: string
  at: string
  ms: number
  status: string
  origin?: string
  parent?: string
  count?: number
  model?: string
  version?: number
  route?: string
  input?: number
  output?: number
  outcome?: string
  error?: string
  stage?: string
  attempt?: number
  memory_ids?: number[]
  sources?: { id: number; kind: string; revision: number }[]
}
type Trace = {
  id: number
  mode: string
  user_id: number
  request_id: string
  workflow_id: string
  kind: string
  status: string
  created_at: string
  ended?: string
  active_ms: number
  retry_count: number
  tokens: number
  events: Step[]
  summary: Record<string, unknown>
  error: string
}
const names: Record<string, string> = {
  start: '开始',
  complete: '完成',
  model: '模型请求',
  tool: '读取工具',
  decision: '人工操作',
  finish: '本次执行结束',
  failed: '失败',
  interrupt: '等待确认',
  event: '工作流事件',
  success: '成功',
  error: '异常',
  pending: '请求中',
  transient: '暂时失败',
  accepted: '批准',
  rejected: '拒绝',
  clarify: '补充资料',
  retry: '重试',
  output: '生成',
  tools: '工具选择',
  rate_or_unavailable: '限流或服务不可用',
  timeout: '超时',
  invalid_output: '格式校验失败',
  provider_or_policy: '接口或安全限制',
}
const label = (s?: string) => (s ? names[s] || states[s] || s : '')
const time = (ms: number | null) =>
  ms == null ? '—' : ms >= 1000 ? (ms / 1000).toFixed(2) + ' s' : ms + ' ms'
const fmt = (x: number) => x.toLocaleString('zh-CN')
function Mode({ value, set }: { value: string; set: (v: string) => void }) {
  return (
    <div className="ai-modes">
      {['openai', 'mock'].map((k) => (
        <button aria-pressed={k === value} key={k} onClick={() => set(k)}>
          {k === 'mock' ? 'Mock' : '真实模型'}
        </button>
      ))}
    </div>
  )
}
export function Dashboard() {
  const [mode, set] = useState('openai'),
    [days, range] = useState(7)
  const q = useReport<Board>('ai/dashboard?mode=' + mode + '&days=' + days, 30000)
  const b = q.data
  return (
    <>
      <div className="heading">
        <div>
          <h1>AI 数据看板</h1>
          <p>工作流推理请求按北京时间汇总。独立能力探测和提示词测试见配置历史。</p>
        </div>
        <div className="line">
          <Mode value={mode} set={set} />
          <select aria-label="统计周期" value={days} onChange={(e) => range(+e.target.value)}>
            {[7, 30, 90].map((n) => (
              <option key={n} value={n}>
                近 {n} 天
              </option>
            ))}
          </select>
        </div>
      </div>
      {!b ? (
        <Loading error={q.error} reload={q.refetch} />
      ) : (
        <>
          <section className="ai-stats">
            {[
              ['模型调用', fmt(b.count)],
              ['成功率', b.count ? ((100 * b.success) / b.count).toFixed(1) + '%' : '—'],
              ['Token 总量', fmt(b.tokens)],
              ['平均耗时', time(b.mean)],
              ['P95 耗时', time(b.p95)],
              [
                '估算费用',
                mode === 'mock' || !b.count || b.unpriced === b.count ? '—' : '¥' + b.cost.toFixed(4),
              ],
            ].map(([k, v]) => (
              <div className="panel" key={k}>
                <p>{k}</p>
                <b>{v}</b>
              </div>
            ))}
          </section>
          {mode !== 'mock' && !!(b.missing || b.unpriced) && (
            <div className="cms-alert">
              有 {b.missing} 条记录缺少用量，{b.unpriced} 条无法估价。数字只包含已知部分。
            </div>
          )}
          {!b.count && (
            <div className="ai-note">
              所选周期暂无{mode === 'mock' ? ' Mock ' : '真实模型'}工作流请求。
            </div>
          )}
          <div className="ai-grid">
            {(['calls', 'tokens'] as const).map((k, i) => (
              <section className="panel ai-box" key={k}>
                <h2>{i ? 'Token 消耗' : '每日调用'}</h2>
                <ResponsiveContainer width="100%" height={212}>
                  <AreaChart data={b.series} margin={{ left: -14, right: 14, top: 14, bottom: 0 }}>
                    <CartesianGrid stroke="#edf1ef" vertical={false} />
                    <XAxis
                      dataKey="day"
                      tickFormatter={(d) => d.slice(5)}
                      fontSize={11}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      width={65}
                      tickFormatter={(t) => (t >= 1000 ? (t / 1000).toFixed(1) + 'k' : t)}
                      allowDecimals={false}
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                    />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey={k}
                      name={i ? 'Token' : '调用次数'}
                      isAnimationActive={false}
                      strokeWidth={2}
                      stroke={i ? '#5379cb' : '#178467'}
                      fill={i ? '#eff3ff' : '#e2f4ed'}
                      dot={{ r: 3 }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </section>
            ))}
          </div>
          <div className="ai-grid">
            <section className="panel ai-box">
              <h2>节点耗时</h2>
              {b.nodes.map((n) => (
                <div className="ai-meter" key={n.name}>
                  <span>{n.name}</span>
                  <meter min={0} max={b.nodes[0].mean || 1} value={n.mean || 0} />
                  <small title={'P95 ' + time(n.p95)}>{time(n.mean)}</small>
                </div>
              ))}
              {!b.nodes.length && <p>暂无已完成节点</p>}
            </section>
            <section className="panel ai-box">
              <h2>模型异常分布</h2>
              {Object.entries(b.errors).map(([k, n]) => (
                <div key={k} className="spread">
                  {label(k)}
                  <b>{n} 次</b>
                </div>
              ))}
              {!Object.keys(b.errors).length && <p>所选周期没有记录到异常</p>}
            </section>
          </div>
        </>
      )}
    </>
  )
}
export function Calls() {
  const [mode, set] = useState('openai'),
    [page, turn] = useState(1),
    [filters, search] = useState('')
  const q = useReport<Paginated<Log>>('ai/calls?mode=' + mode + '&page=' + page + filters, 30000)
  const data = q.data
  return (
    <>
      <div className="heading">
        <div>
          <h1>AI 调用记录</h1>
          <p>查看每次模型请求、重试与用量。点击流程编号查看完整时间线。</p>
        </div>
        <Mode
          value={mode}
          set={(v) => {
            set(v)
            turn(1)
          }}
        />
      </div>
      <section className="panel">
        <form
          className="filters"
          onSubmit={(e) => {
            e.preventDefault()
            const params = new URLSearchParams()
            new FormData(e.currentTarget).forEach((v, k) => {
              if (v) params.set(k, String(v))
            })
            search('&' + params)
            turn(1)
          }}
        >
          <input name="rid" type="number" min="1" placeholder="流程编号" />
          <input name="uid" type="number" min="1" placeholder="用户编号" />
          <input name="node" placeholder="节点，如 Analysis" />
          <button className="cms-primary">查询</button>
          <button
            type="reset"
            onClick={() => {
              turn(1)
              search('')
            }}
          >
            重置
          </button>
        </form>
        {!data ? (
          <Loading error={q.error} reload={q.refetch} />
        ) : (
          <>
            <div className="scrolltable">
              <table className="ai-table">
                <thead>
                  <tr>
                    {[
                      '流程 / 用户',
                      '模型 / 节点',
                      '工具调用',
                      '输入 / 输出',
                      '耗时',
                      '状态',
                      '调用时间',
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((i) => (
                    <tr key={i.id}>
                      <td>
                        <Link className="text-link" to={'/ai/trace/' + i.run_id}>
                          #{i.run_id} <ArrowUpRight size={13} />
                        </Link>
                        <small>用户 #{i.user_id}</small>
                        <details>
                          <summary>请求标识</summary>
                          <small>{i.request_id}</small>
                          <small>{i.workflow_id}</small>
                        </details>
                      </td>
                      <td>
                        {i.model}
                        <small>
                          {i.node} · V{i.prompt_version} {label(i.metrics.stage)}
                        </small>
                      </td>
                      <td>
                        {i.tools.map((k) => (
                          <small key={k}>{k}</small>
                        ))}
                        {!i.tools.length && '—'}
                      </td>
                      <td>
                        {i.metrics.usage === false && mode !== 'mock'
                          ? '未上报'
                          : fmt(i.input_tokens) + ' / ' + fmt(i.output_tokens)}
                        {i.metrics.cost != null && <small>¥{i.metrics.cost.toFixed(5)}</small>}
                      </td>
                      <td>{time(i.duration_ms)}</td>
                      <td className={i.status === 'success' ? 'green' : 'danger'}>
                        {label(i.status)}
                        <small>{label(i.metrics.error)}</small>
                      </td>
                      <td>{stamp(i.created_at).slice(5)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!data.items.length && <div className="empty">暂无匹配的调用</div>}
            <div className="pager spread">
              <p>共 {data.total} 次</p>
              <div className="line">
                <button disabled={page === 1} onClick={() => turn(page - 1)}>
                  上一页
                </button>
                {page}
                <button disabled={page * data.size >= data.total} onClick={() => turn(page + 1)}>
                  下一页
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </>
  )
}
export function AiTrace() {
  const { rid } = useParams()
  const q = useReport<Trace>('ai/trace/' + rid)
  const [type, pick] = useState('')
  const data = q.data
  if (!data) return <Loading error={q.error} reload={q.refetch} />
  const visible = data.events.filter(
    (e) => !type || e.phase === type || (type === 'decision' && e.phase === 'interrupt'),
  )
  const rows = data.events.filter((e) => e.phase === 'model')
  const brief: Record<string, string> = {
    version: '计划版本',
    generated: '生成任务数',
    tasks: '候选任务数',
    rejected: '用户拒绝',
    saved: '写入记忆数',
    type: '审批类型',
    proposal_id: '提案流程',
    answered: '已回答',
    has_report: '已生成报告',
    failed_at: '失败节点',
  }
  return (
    <>
      <div className="heading">
        <div>
          <Link className="text-link" to="/runs">
            <ArrowLeft size={13} /> 返回 Agent 运行
          </Link>
          <h1>
            {kinds[data.kind]} · #{data.id}
          </h1>
          <p>
            {data.mode === 'mock' ? 'Mock' : '真实模型'} · 用户 #{data.user_id} · {label(data.status)} ·{' '}
            {stamp(data.created_at)} 至 {stamp(data.ended)}
          </p>
        </div>
        <button className="text-link" onClick={() => void q.refetch()}>
          刷新时间线
        </button>
      </div>
      <div className="panel ai-box">
        <div className="ai-grid">
          <p>工作流 ID {data.workflow_id}</p>
          <p>请求 ID {data.request_id}</p>
        </div>
        <div className="ai-totals">
          <b>
            <Clock3 />
            {time(data.active_ms)} 执行
          </b>
          <b>
            <Layers />
            {rows.length} 次推理
          </b>
          <b>
            <TerminalSquare />
            {data.events.filter((e) => e.origin === 'model').length} 次模型选工具
          </b>
          <b>
            <GitBranch />
            {data.retry_count} 次重试
          </b>
          <b>{fmt(data.tokens)} Token</b>
        </div>
        <div className="ai-note">
          {Object.entries(data.summary).map(([k, v]) => (
            <span className="ai-summary-item" key={k}>
              {brief[k] || k} {v === true ? '是' : label(String(v))}
            </span>
          ))}
          {!Object.keys(data.summary).length && '暂无输出摘要'}
          {data.error && <p role="alert">{data.error}</p>}
        </div>
      </div>
      <section className="panel ai-box">
        <div className="spread">
          <h2>执行时间线 · {visible.length}</h2>
          <div className="ai-modes">
            {[
              ['', '全部'],
              ['model', '模型'],
              ['tool', '工具'],
              ['decision', '人工确认'],
            ].map(([k, v]) => (
              <button key={k} aria-pressed={type === k} onClick={() => pick(k)}>
                {v}
              </button>
            ))}
          </div>
        </div>
        <div className="ai-trace">
          {visible.map((t) => (
            <div
              className={'ai-event ' + t.phase + (t.origin === 'model' ? ' native' : '')}
              key={t.phase + '-' + t.id}
            >
              <time>{new Date(t.at).toLocaleTimeString('zh-CN', { hour12: false })}</time>
              <i />
              <div>
                <b>{t.node}</b> · {label(t.phase)}{' '}
                {t.origin === 'model' ? ' · 模型选择' : t.origin === 'graph' ? ' · 流程读取' : ''}
                {t.route && <span> → {t.route}</span>} {t.outcome && label(t.outcome)}
                {t.phase === 'tool' && (
                  <p>
                    {t.parent && t.parent + ' · '}命中 {t.count ?? 0} 条{t.sources?.length ? ' · ' : ''}
                    {t.sources?.map((s) => s.kind + ' #' + s.id + ' V' + s.revision).join(' / ')}
                    {t.memory_ids?.length ? ' · 记忆 #' + t.memory_ids.join(' / #') : ''}
                  </p>
                )}
                {t.model && (
                  <p>
                    {t.model} · 提示 V{t.version} · {label(t.stage)} · {t.input} 输入 / {t.output} 输出
                    · {label(t.status)} {label(t.error)} {t.attempt ? '重试 ' + t.attempt : ''}
                  </p>
                )}
              </div>
              <small>{t.ms > 0 ? time(t.ms) : '—'}</small>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}
