import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowUpRight,
  Check,
  Cpu,
  FlaskConical,
  Plus,
  Save,
  Server,
  Settings2,
  ShieldCheck,
} from 'lucide-react'
import { cache, request, stamp, useReport } from './api'
import { Drawer, Loading } from './Reports'

type Result = {
  ok: boolean
  error: string
  ms: number
  input_tokens: number | null
  output_tokens: number | null
  time: string
  fields?: string[]
}
type Test = 'connection' | 'structured' | 'tools' | 'embedding'
const tests: Record<Test, string> = {
  connection: '连接',
  structured: '结构化输出',
  tools: '工具调用',
  embedding: '向量检索',
}
type Spec = {
  id?: number
  label: string
  provider: string
  model: string
  use: string
  format: string
  max_tokens: number
  context_window: number
  retries: number
  temperature: number
  timeout: number
  concurrency: number
  input_price: number | null
  output_price: number | null
  revision: number
  enabled: boolean
}
type Model = Spec & {
  id: number
  calls: number
  tokens: number
  capabilities: Partial<Record<Test, boolean> & Record<string, Result>>
}
type Policy = {
  mode: string
  default: number | null
  embedding: number | null
  routes: Record<string, number>
  revision: number
  max_calls: number
  max_tools: number
  max_steps: number
  context_chars: number
  context_budgets?: Record<string, number>
  daily_tokens: number
  token_budget: number
  timeout: number
}
interface Config {
  models: Model[]
  agents: { key: string; label: string; node: string; version: number; tools: string[] }[]
  graph: { name: string; description: string }[]
  tools: Record<string, string>
  policy: Policy
  indexed: number
  history: {
    action: string
    target: string
    revision: number
    staff_id: number
    created_at: string
    details: Record<string, unknown>
  }[]
  endpoints: { name: string; url: string; local: boolean; configured: boolean }[]
}
const initial: Spec = {
  label: '',
  model: '',
  provider: 'local-qwen',
  use: 'chat',
  format: 'json_schema',
  temperature: 0.1,
  timeout: 150,
  retries: 1,
  max_tokens: 2500,
  context_window: 12288,
  concurrency: 1,
  input_price: 0,
  output_price: 0,
  revision: 0,
  enabled: true,
}
const tips = {
  models: ['模型管理', '注册本地或远程模型，验证接口能力后分配给节点。'],
  agents: ['Agent 管理', '为新工作流选择模型，已在运行和等待审批的流程沿用原配置。'],
  prompts: ['Prompt 管理', '版本以节点为单位。先在固定样例上测试，再发布到新工作流。'],
}
const auditNames: Record<string, string> = {
  probe: '能力测试',
  route: '路由变更',
  model: '保存模型',
  draft: '提示词草稿',
  trial: '提示词测试',
  publish: '发布提示词',
}
const okChat = (m: Model) =>
  m.enabled && m.use === 'chat' && m.capabilities.connection && m.capabilities.structured
const confirmed = (data: Config, name: string) =>
  data.endpoints.find((e) => e.name === name)?.local ||
  window.confirm('此操作会向外部模型发送一条测试请求，可能产生费用。确认已获授权并继续？')
const fresh = () =>
  cache.invalidateQueries({
    predicate: ({ queryKey: [key] }) =>
      key === 'me' || String(key).startsWith('ai/') || String(key).startsWith('audit'),
  })
function useAction() {
  const [busy, set] = useState(false),
    [notice, say] = useState(''),
    [error, warn] = useState('')
  async function run(fn: () => Promise<string>) {
    if (busy) return
    set(true)
    warn('')
    say('')
    try {
      const message = await fn()
      await fresh()
      say(message)
    } catch (e) {
      warn((e as Error).message)
    } finally {
      set(false)
    }
  }
  return {
    busy,
    run,
    info: busy ? (
      <p className="ai-note">请求处理中…</p>
    ) : error ? (
      <p role="alert" className="cms-alert">
        {error}
      </p>
    ) : notice ? (
      <p className="ai-note" role="status">
        {notice}
      </p>
    ) : null,
  }
}
function History({ data }: { data: Config }) {
  return (
    <details className="panel ai-box">
      <summary>配置与测试历史 · 最近 {data.history.length} 项</summary>
      {data.history.map((h, i) => (
        <details key={i} className="ai-history">
          <summary>
            {stamp(h.created_at)} {auditNames[h.action]} {h.target} · V{h.revision} 员工 #{h.staff_id}
          </summary>
          <pre>{JSON.stringify(h.details, null, 2)}</pre>
        </details>
      ))}
    </details>
  )
}
function Edit({ data, model, close }: { data: Config; model: Spec; close: () => void }) {
  const [form, write] = useState<Spec>(model)
  const action = useAction()
  const set = (patch: Partial<Spec>) => write((prev) => ({ ...prev, ...patch }))
  const provider = data.endpoints.find((x) => x.name === form.provider)
  const numeric = (key: keyof Spec, label: string, min: number, max: number, step = 1) => (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        required={!key.includes('price')}
        value={String(form[key] ?? '')}
        onChange={(e) => set({ [key]: e.target.value === '' ? null : Number(e.target.value) })}
      />
    </label>
  )
  return (
    <Drawer
      title={form.id ? '编辑模型' : '新增模型'}
      close={() => {
        if (!action.busy) close()
      }}
    >
      <form
        className="ai-form"
        onSubmit={(e) => {
          e.preventDefault()
          void action.run(async () => {
            const payload = Object.fromEntries(
              Object.keys(initial).map((k) => [k, form[k as keyof Spec]]),
            )
            await request(
              'ai/models' + (form.id ? '/' + form.id : ''),
              payload,
              undefined,
              form.id ? 'PUT' : 'POST',
            )
            close()
            return '模型已保存'
          })
        }}
      >
        <label>
          展示名称
          <input
            required
            maxLength={50}
            value={form.label}
            onChange={(e) => set({ label: e.target.value })}
            placeholder="例如，千问本地推理"
          />
        </label>
        <label>
          模型供应商
          <select
            value={form.provider}
            onChange={(e) => {
              const k = e.target.value
              const preset: Record<string, string> = {
                'local-qwen': 'qwen3-4b-instruct',
                'local-deepseek': 'deepseek-r1-1.5b',
                'local-embedding': 'qwen3-embedding',
              }
              set({
                provider: k,
                model: preset[k] || '',
                use: k === 'local-embedding' ? 'embedding' : 'chat',
                format: preset[k] ? 'json_schema' : 'json_object',
                input_price: preset[k] ? 0 : null,
                output_price: preset[k] ? 0 : null,
              })
            }}
          >
            {data.endpoints.map((e) => (
              <option key={e.name}>{e.name}</option>
            ))}
          </select>
        </label>
        <div className="ai-note">
          {provider?.url}
          <br />
          {provider?.local
            ? '本机服务 · 不需要密钥'
            : provider?.configured
              ? '服务端密钥 · ••••••••'
              : '请在服务器配置此供应商的密钥'}
          <br />
          自定义 Base URL 和密钥分别使用服务端 AI_ENDPOINTS、AI_CREDENTIALS。
        </div>
        <label>
          模型名称
          <input
            required
            value={form.model}
            maxLength={100}
            placeholder="供应商的模型标识"
            onChange={(e) => set({ model: e.target.value })}
          />
        </label>
        <div className="ai-grid">
          <label>
            用途
            <select value={form.use} onChange={(e) => set({ use: e.target.value })}>
              <option value="chat">对话生成</option>
              <option value="embedding">向量模型</option>
            </select>
          </label>
          <label>
            响应格式
            <select value={form.format} onChange={(e) => set({ format: e.target.value })}>
              <option value="json_schema">JSON Schema</option>
              <option value="json_object">JSON Object</option>
              <option value="text">文本内 JSON</option>
            </select>
          </label>
          {numeric('timeout', '超时秒数', 2, 180)}
          {numeric('retries', '最大重试', 0, 4)}
          {numeric('max_tokens', '输出 Token 上限', 128, 16384)}
          {numeric('context_window', '上下文窗口 Token', 2048, 131072)}
          {numeric('temperature', 'Temperature', 0, 2, 0.01)}
          {numeric('concurrency', '并发上限', 1, 16)}
          <label>
            服务状态
            <select
              value={String(form.enabled)}
              onChange={(e) => set({ enabled: e.target.value === 'true' })}
            >
              <option value="true">启用</option>
              <option value="false">停用</option>
            </select>
          </label>
          {numeric('input_price', '每百万输入 Token / 元', 0, 100000, 0.0001)}
          {numeric('output_price', '每百万输出 Token / 元', 0, 100000, 0.0001)}
        </div>
        <small>单价留空表示未定价。正在使用的模型需要先从路由中移除才能停用。</small>
        {action.info}
        <button className="cms-primary" disabled={action.busy}>
          <Save />
          保存模型
        </button>
      </form>
    </Drawer>
  )
}
function Models({ data }: { data: Config }) {
  const [edit, open] = useState<Spec>()
  const action = useAction()
  return (
    <>
      <div className="spread">
        <p>
          配置 {data.models.length} 个模型 · 已索引 {data.indexed} 条运营内容
        </p>
        <button className="cms-primary" onClick={() => open(initial)}>
          <Plus />
          新增模型
        </button>
      </div>
      {action.info}
      <div className="ai-models">
        {data.models.map((m) => (
          <div className="panel ai-box" key={m.id}>
            <div className="spread">
              <div className="line">
                <span className="ai-icon">{m.use === 'chat' ? <Cpu /> : <Server />}</span>
                <div>
                  <h2>{m.label}</h2>
                  <p>
                    {m.provider} · V{m.revision}
                  </p>
                </div>
              </div>
              <button className="text-link" onClick={() => open(m)}>
                <Settings2 size={15} /> 编辑
              </button>
            </div>
            <div>
              <b>{m.model}</b>
              {' · '}
              <span className={m.enabled ? 'green' : ''}>{m.enabled ? '启用' : '已停用'}</span>{' '}
              {m.id === data.policy.default ? ' · 默认模型' : ''}
            </div>
            <p>
              {m.timeout} 秒超时 {m.retries} 次重试 {m.concurrency} 并发
            </p>
            <div className="ai-probes">
              {(m.use === 'chat'
                ? (['connection', 'structured', 'tools'] as const)
                : (['embedding'] as const)
              ).map((k) => {
                const r = m.capabilities[k + '_result']
                return (
                  <div className="spread" key={k}>
                    <div>
                      {tests[k]}{' '}
                      <small className={r?.ok ? 'green' : r ? 'danger' : ''}>
                        {r
                          ? r.ok
                            ? '已通过 · ' + r.ms + ' ms'
                            : r.error === '能力未通过'
                              ? '未通过'
                              : '未通过 · ' + r.error
                          : '未测试'}
                      </small>
                    </div>
                    <button
                      className="text-link"
                      disabled={action.busy || !m.enabled}
                      onClick={() => {
                        if (confirmed(data, m.provider))
                          void action.run(async () => {
                            const result = await request<Result>('ai/models/' + m.id + '/test', {
                              revision: m.revision,
                              test: k,
                              confirm: true,
                            })
                            return (
                              m.label +
                              ' · ' +
                              tests[k] +
                              (result.ok ? ' 通过' : ' 未通过') +
                              ' · ' +
                              result.ms +
                              ' ms' +
                              (result.input_tokens != null
                                ? ' · ' +
                                  result.input_tokens +
                                  ' 输入 / ' +
                                  result.output_tokens +
                                  ' 输出'
                                : '')
                            )
                          })
                      }}
                    >
                      测试{tests[k]}
                    </button>
                  </div>
                )
              })}
            </div>
            {m.use === 'chat' && (
              <div className="spread">
                <small>
                  工作流调用 {m.calls} 次 · {m.tokens.toLocaleString()} Token
                </small>
                <Link className="text-link" to="/ai/calls">
                  调用记录 <ArrowUpRight size={13} />
                </Link>
              </div>
            )}
          </div>
        ))}
      </div>
      {!data.models.length && (
        <div className="panel ai-box">
          <h2>先添加模型，再验证能力</h2>
          <p>可使用本机模型或后端配置的兼容服务。添加模型不会自动切换当前运行模式。</p>
        </div>
      )}
      {edit && <Edit data={data} model={edit} close={() => open(undefined)} />}
    </>
  )
}
function Agents({ data }: { data: Config }) {
  const [p, set] = useState(data.policy),
    action = useAction()
  const models = data.models.filter(okChat)
  const choose = (key: string) => (
    <select
      aria-label={key + ' 对应模型'}
      value={p.routes[key] || 0}
      onChange={(e) => {
        const routes = { ...p.routes }
        if (+e.target.value) routes[key] = +e.target.value
        else delete routes[key]
        set({ ...p, routes })
      }}
    >
      <option value="0">跟随默认</option>
      {models.map((m) => (
        <option key={m.id} value={m.id}>
          {m.label}
        </option>
      ))}
    </select>
  )
  const nums = (key: keyof Policy, label: string, lo: number, hi: number) => (
    <label>
      {label}
      <input
        required
        type="number"
        min={lo}
        max={hi}
        value={Number(p[key])}
        onChange={(e) => set({ ...p, [key]: +e.target.value })}
      />
    </label>
  )
  return (
    <form
      className="ai-form ai-route"
      onSubmit={(e) => {
        e.preventDefault()
        const ids = [p.default, p.embedding, ...Object.values(p.routes)]
        if (
          p.mode === 'openai' &&
          data.models.some((m) => ids.includes(m.id) && !m.provider.startsWith('local-')) &&
          !window.confirm(
            '将把新工作流所需的业务摘要发送至外部模型，可能产生费用。请确认数据范围和费用已获授权。',
          )
        )
          return
        void action.run(async () => {
          set(await request<Policy>('ai/routing', p, undefined, 'PUT'))
          return '策略已生效，新请求使用最新配置。'
        })
      }}
    >
      <section className="panel ai-box">
        <h2>
          <Activity size={17} /> 工作流策略 · V{p.revision}
        </h2>
        <div className="ai-grid three">
          <label>
            运行模式
            <select value={p.mode} onChange={(e) => set({ ...p, mode: e.target.value })}>
              <option value="mock">Mock · 本地规则</option>
              <option value="openai">真实模型 · 兼容接口</option>
            </select>
          </label>
          <label>
            默认对话模型
            <select
              value={p.default || 0}
              onChange={(e) => set({ ...p, default: +e.target.value || null })}
            >
              <option value="0">未选择</option>
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            向量检索
            <select
              value={p.embedding || 0}
              onChange={(e) => set({ ...p, embedding: +e.target.value || null })}
            >
              <option value="0">关键词检索</option>
              {data.models
                .filter((m) => m.enabled && m.capabilities.embedding)
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
            </select>
          </label>
        </div>
        <p>仅列出通过对应测试的模型。演示账号始终使用 Mock。未通过工具测试的模型只使用程序查询结果。</p>
      </section>
      <section className="panel ai-box">
        <h2>节点、工具与版本</h2>
        <div className="scrolltable">
          <table>
            <thead>
              <tr>
                <th>Agent 节点</th>
                <th>模型路由</th>
                <th>可发起的工具调用</th>
                <th>提示版本</th>
              </tr>
            </thead>
            <tbody>
              {data.agents.map((a) => (
                <tr key={a.key}>
                  <td>
                    <b>{a.node}</b>
                    <p>{a.label}</p>
                  </td>
                  <td>{choose(a.key)}</td>
                  <td>
                    <div className="ai-toolset">
                      {a.tools.map((n) => (
                        <code title={data.tools[n]} key={n}>
                          {n}
                        </code>
                      ))}
                      {!a.tools.length && '使用上游状态'}
                    </div>
                  </td>
                  <td>
                    <Link to={'/ai/prompts?node=' + a.key}>V{a.version} ↗</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details>
          <summary>
            全部 {data.graph.length} 个图节点及 {Object.keys(data.tools).length} 个只读工具
          </summary>
          <div className="ai-grid">
            {data.graph.map((n) => (
              <p key={n.name}>
                {n.name} · {n.description}
              </p>
            ))}
            {Object.entries(data.tools).map(([k, v]) => (
              <p key={k}>
                {k} · {v}
              </p>
            ))}
          </div>
        </details>
      </section>
      <section className="panel ai-box">
        <h2>
          <ShieldCheck size={17} /> 执行限制
        </h2>
        <div className="ai-grid three">
          {nums('max_steps', '最大步数', 5, 100)}
          {nums('max_calls', '模型调用次数', 1, 100)}
          {nums('max_tools', '工具调用次数', 2, 100)}
          {nums('context_chars', '单次请求字符数', 1500, 60000)}
          {nums('token_budget', '工作流 Token 上限', 1000, 500000)}
          {nums('daily_tokens', '每用户每日 Token', 1000, 5000000)}
          {nums('timeout', '有效执行秒数', 10, 820)}
          {Object.entries({
            history: ['近期对话', 2400],
            summary: ['滚动摘要', 1150],
            memory: ['确认记忆', 720],
            tools: ['业务数据', 3100],
            knowledge: ['站内资料', 1000],
          }).map(([k, [label, amount]]) => (
            <label key={k}>
              {label}预算（Token 估算）
              <input
                type="number"
                required
                min={128}
                max={12000}
                value={p.context_budgets?.[k] ?? amount}
                onChange={(e) =>
                  set({ ...p, context_budgets: { ...p.context_budgets, [k]: Number(e.target.value) } })
                }
              />
            </label>
          ))}
        </div>
      </section>
      <div className="ai-save spread">
        {action.info || <p>保存后只影响新工作流，旧版本在配置历史中保留。</p>}
        <button className="cms-primary" disabled={action.busy}>
          <Check />
          应用策略
        </button>
      </div>
    </form>
  )
}
type Version = { version: number; state: string; body: string; tested: Result & { model_id?: number } }
function PromptPanel({ node, data }: { node: string; data: Config }) {
  const path = 'ai/prompts/' + node
  const versions = useReport<Version[]>(path)
  const [selection, pick] = useState(0),
    [text, set] = useState<string>(),
    [model, choose] = useState(data.policy.routes[node] || data.policy.default || 0)
  const action = useAction()
  if (!versions.data) return <Loading error={versions.error} reload={versions.refetch} />
  const latest = versions.data[0],
    current = versions.data.find((v) => v.version === selection) || latest
  const draft = text ?? current.body
  const dirty = draft !== current.body
  const valid =
    ['{{schema}}', '{{context}}'].every((k) => draft.split(k).length === 2) &&
    !draft.replaceAll(/{{(schema|context|node)}}/g, '').match(/{{|}}/)
  const candidate = data.models.find((m) => m.id === model)
  return (
    <div className="panel ai-box">
      <div className="spread">
        <h2>
          {node} · V{current.version}
        </h2>
        <select
          aria-label="版本"
          value={current.version}
          onChange={(e) => {
            pick(+e.target.value)
            set(undefined)
          }}
        >
          {versions.data.map((v) => (
            <option value={v.version} key={v.version}>
              V{v.version} ·{' '}
              {v.state === 'published' ? '已发布' : v.state === 'draft' ? '草稿' : '历史'}
            </option>
          ))}
        </select>
      </div>
      <textarea
        aria-label="提示词正文"
        value={draft}
        rows={10}
        maxLength={5500}
        onChange={(e) => set(e.target.value)}
      />
      <small className={valid ? '' : 'danger'}>
        变量 {'{{schema}}'} 和 {'{{context}}'} 必须各出现一次。上下文固定通过用户消息传入。可使用{' '}
        {'{{node}}'}。禁止填写密钥或个人资料。
      </small>
      <div className="spread">
        <p>{dirty ? '有未保存修改' : '保存会创建一个新草稿'}</p>
        <button
          disabled={!valid || action.busy}
          className="cms-primary"
          onClick={() =>
            action.run(async () => {
              const v = await request<{ version: number }>(path, { body: draft, base: latest.version })
              pick(v.version)
              set(undefined)
              return '已创建草稿 V' + v.version
            })
          }
        >
          <Save />
          {!dirty && current.version !== latest.version ? '恢复为新草稿' : '保存为新草稿'}
        </button>
      </div>
      {current.state === 'draft' && (
        <>
          <div className="ai-note">
            使用固定的 Python 学习案例进行一次真实模型调用，校验 {node} 的输出结构。测试结果不包含原文。
          </div>
          <div className="line">
            <select aria-label="测试模型" value={model} onChange={(e) => choose(+e.target.value)}>
              <option value={0}>选择模型</option>
              {data.models.filter(okChat).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
            <button
              className="text-link"
              disabled={action.busy || !candidate || dirty}
              onClick={() => {
                if (candidate && confirmed(data, candidate.provider))
                  void action.run(async () => {
                    const r = await request<Result>(path + '/' + current.version + '/test', {
                      model_id: model,
                      confirm: true,
                    })
                    return r.ok ? '结构校验通过' : '测试失败 · ' + r.error
                  })
              }}
            >
              <FlaskConical size={15} />
              测试运行
            </button>
            <button
              className="cms-primary"
              disabled={!current.tested.ok || dirty || action.busy}
              onClick={() =>
                action.run(async () => {
                  await request(path + '/' + current.version + '/publish', {})
                  return '已发布 V' + current.version
                })
              }
            >
              发布版本
            </button>
          </div>
          {current.tested.time && (
            <p>
              最近测试 · 模型 #{current.tested.model_id} · {stamp(current.tested.time)} ·{' '}
              {current.tested.ok ? '已通过' : '未通过'} · {current.tested.ms} ms ·{' '}
              {current.tested.fields?.join(' / ')}
            </p>
          )}
        </>
      )}
      {action.info}
    </div>
  )
}
export function AiSettings({ page }: { page: keyof typeof tips }) {
  const report = useReport<Config>('ai/config')
  const [node, select] = useState(new URLSearchParams(location.search).get('node') || 'Analysis')
  const data = report.data
  if (!data) return <Loading error={report.error} reload={report.refetch} />
  let content: ReactNode
  if (page === 'models') content = <Models data={data} />
  else if (page === 'agents') content = <Agents data={data} />
  else
    content = (
      <div className="ai-form">
        <label>
          节点
          <select value={node} onChange={(e) => select(e.target.value)}>
            {data.agents.map((a) => (
              <option key={a.key} value={a.key}>
                {a.key} · {a.label}
              </option>
            ))}
          </select>
        </label>
        <PromptPanel key={node} data={data} node={node} />
      </div>
    )
  return (
    <>
      <div className="heading">
        <div>
          <h1>{tips[page][0]}</h1>
          <p>{tips[page][1]}</p>
        </div>
      </div>
      {content}
      <History data={data} />
    </>
  )
}
