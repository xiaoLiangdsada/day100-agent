import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight, ChevronLeft, ChevronRight, Search, ShieldCheck, X } from 'lucide-react'
import {
  type Staff,
  type Paginated,
  type Detail,
  type Audit,
  type UserRow,
  type Member,
  type Run,
  type PlanRow,
  roleName,
  states,
  kinds,
  useReport,
  stamp,
  count,
} from './api'

export function Loading({ error, reload }: { error: Error | null; reload: () => void }) {
  return (
    <div className="empty">
      {error ? (
        <>
          <span>{error.message}</span>
          <button className="text-link" onClick={reload}>
            重试
          </button>
        </>
      ) : (
        '正在读取数据…'
      )}
    </div>
  )
}
function useList<T>(path: string, brief = false, interval = 0) {
  const [params, setParams] = useSearchParams()
  // Keep staff searches for a name or email out of the browser's navigation history.
  const [search, setSearch] = useState('')
  const args = new URLSearchParams(brief ? '' : params)
  args.delete('q')
  if (search) args.set('q', search)
  args.set('size', brief ? '5' : '12')
  const { data, error, refetch } = useReport<Paginated<T>>(path + '?' + args.toString(), interval)
  function change(key: string, value: string) {
    const target = new URLSearchParams(params)
    if (key !== 'page') target.delete('page')
    target.delete('q')
    if (key === 'q') setSearch(value)
    else if (value) target.set(key, value)
    else target.delete(key)
    setParams(target)
  }
  return {
    data,
    error,
    refetch,
    params,
    search,
    change,
    clear: () => {
      setSearch('')
      setParams({})
    },
  }
}
function Listing<T>({
  list,
  brief = false,
  children,
}: {
  list: ReturnType<typeof useList<T>>
  brief?: boolean
  children: ReactNode
}) {
  const { data, error, refetch, change } = list
  if (!data) return <Loading error={error} reload={refetch} />
  const pages = Math.max(1, Math.ceil(data.total / data.size))
  return (
    <>
      {error && <p role="alert">本次刷新失败，以下保留上次结果。</p>}
      {data.items.length ? (
        <div className="scrolltable">{children}</div>
      ) : (
        <div className="empty">没有符合条件的记录</div>
      )}
      {!brief && (
        <div className="spread pager">
          <p>共 {count(data.total)} 条记录</p>
          <div className="line">
            <button
              aria-label="上一页"
              disabled={data.page <= 1}
              onClick={() => change('page', String(data.page - 1))}
            >
              <ChevronLeft />
            </button>
            <span>
              {data.page} / {pages}
            </span>
            <button
              aria-label="下一页"
              disabled={data.page >= pages}
              onClick={() => change('page', String(data.page + 1))}
            >
              <ChevronRight />
            </button>
          </div>
        </div>
      )}
    </>
  )
}
function SearchBox({
  label,
  value,
  run,
  numeric = false,
}: {
  label: string
  value: string
  run: (q: string) => void
  numeric?: boolean
}) {
  const [text, set] = useState(value)
  useEffect(() => {
    set(value)
  }, [value])
  return (
    <form
      className="search"
      onSubmit={(e) => {
        e.preventDefault()
        run(text.trim())
      }}
    >
      <Search size={17} />
      <input
        value={text}
        maxLength={numeric ? 9 : 100}
        pattern={numeric ? '[1-9][0-9]*' : undefined}
        inputMode={numeric ? 'numeric' : 'text'}
        onChange={(e) => set(e.target.value)}
        placeholder={label}
        aria-label={label}
      />
      <button>查询</button>
    </form>
  )
}
function Filter({
  label,
  value,
  run,
  options,
}: {
  label: string
  value: string
  run: (q: string) => void
  options: Record<string, string>
}) {
  return (
    <select aria-label={label} value={value} onChange={(e) => run(e.target.value)}>
      <option value="">{label}</option>
      {Object.entries(options).map(([key, name]) => (
        <option key={key} value={key}>
          {name}
        </option>
      ))}
    </select>
  )
}
export function Drawer({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = dialog.current
    el?.showModal()
    return () => el?.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <div className="drawer">
        <div className="spread drawer-title">
          <h2>{title}</h2>
          <button onClick={close} aria-label="关闭详情">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
function Status({ value }: { value: string }) {
  return <span className={'status ' + value}>{states[value] || value}</span>
}
function UserDetail({ id }: { id: number }) {
  const { data: m, error, refetch } = useReport<Member>('users/' + id)
  if (!m) return <Loading error={error} reload={refetch} />
  return (
    <div className="details">
      <div className="line">
        <span className="avatar">{m.name[0]}</span>
        <div>
          <h2>{m.name}</h2>
          <p>{m.email}</p>
        </div>
      </div>
      <dl>
        <dt>用户编号</dt>
        <dd>#{m.id}</dd>
        <dt>账号类型</dt>
        <dd>{m.demo ? '演示用户' : '普通用户'}</dd>
        <dt>注册时间</dt>
        <dd>{stamp(m.created_at)}</dd>
        <dt>最近登录</dt>
        <dd>{stamp(m.last_login)}</dd>
        <dt>所在时区</dt>
        <dd>{m.timezone}</dd>
      </dl>
      <div className="totals">
        {[
          ['完成行动', m.completed],
          ['累计打卡', m.checkins],
          ['训练组数', m.sets],
          ['Agent 运行', m.runs],
        ].map(([k, n]) => (
          <div key={k}>
            <b>{n}</b>
            <p>{k}</p>
          </div>
        ))}
      </div>
      <div className="spread">
        <h2>目标记录 · {m.goal_count}</h2>
        <Link to={'/goals?uid=' + id} className="text-link">
          全部计划 <ArrowRight />
        </Link>
      </div>
      {!m.goals.length && <p>该用户尚未创建目标。</p>}
      {m.goals.map((g) => (
        <div key={g.id} className="goal">
          <div className="spread">
            <b>{g.title}</b>
            <Status value={g.status} />
          </div>
          <p>
            {g.start} 开始 · 每日 {g.minutes} 分钟 · {g.version ? 'V' + g.version : '待生效'}
          </p>
        </div>
      ))}
      <Link className="text-link" to={'/runs?uid=' + m.id}>
        查看该用户的运行概况 <ArrowRight />
      </Link>
      <p className="security-note">
        <ShieldCheck />
        本次访问已记录。对话、打卡正文和记忆仅用户本人可见。
      </p>
    </div>
  )
}
export function UserTable({ staff, brief = false }: { staff: Staff; brief?: boolean }) {
  const list = useList<UserRow>('users', brief)
  const { params, change, data } = list
  const [user, open] = useState(0)
  const full = staff.role === 'admin'
  return (
    <>
      {!brief && (
        <div className="filters">
          <SearchBox
            label={full ? '搜索昵称、邮箱或用户编号' : '输入用户编号'}
            value={list.search}
            numeric={!full}
            run={(v) => change('q', v)}
          />
          <Filter
            label="全部用户"
            options={{
              active: '有进行中目标',
              recent: '近 7 天打卡',
              none: '未创建目标',
              demo: '演示用户',
            }}
            value={params.get('group') || ''}
            run={(v) => change('group', v)}
          />
          <button onClick={list.clear}>重置</button>
        </div>
      )}
      <Listing list={list} brief={brief}>
        <table>
          <thead>
            <tr>
              <th>用户</th>
              {!brief && <th>用户编号</th>}
              <th>进行中目标</th>
              <th>打卡次数</th>
              {!brief && (
                <>
                  <th>最近打卡</th>
                  <th>最近登录</th>
                </>
              )}
              <th>注册时间</th>
              {full && <th>操作</th>}
            </tr>
          </thead>
          <tbody>
            {data?.items.map((u) => (
              <tr key={u.id}>
                <td>
                  <div className="person">
                    <span className={'avatar a' + (u.id % 4)}>{full ? u.name[0] : '#'}</span>
                    <div>
                      <b>{u.name}</b>
                      {u.demo && <em>演示</em>}
                      {!brief && u.email && <p>{u.email}</p>}
                    </div>
                  </div>
                </td>
                {!brief && <td>#{u.id}</td>}
                <td>
                  {u.active} / {u.goals}
                </td>
                <td>{u.checkins}</td>
                {!brief && (
                  <>
                    <td>{u.last_checkin || '—'}</td>
                    <td>{stamp(u.last_login)}</td>
                  </>
                )}
                <td>{stamp(u.created_at).slice(brief ? 5 : 0)}</td>
                {full && (
                  <td>
                    <button className="text-link" onClick={() => open(u.id)}>
                      查看详情
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </Listing>
      {!!user && (
        <Drawer title="用户详情" close={() => open(0)}>
          <UserDetail id={user} />
        </Drawer>
      )}
    </>
  )
}
function Heading({ name, desc }: { name: string; desc: string }) {
  return (
    <div className="heading">
      <div>
        <h1>{name}</h1>
        <p>{desc}</p>
      </div>
    </div>
  )
}
export function Directory({ staff }: { staff: Staff }) {
  return (
    <>
      <Heading
        name="用户管理"
        desc={
          staff.role === 'admin'
            ? '查询 App 用户与目标概况，查看详情将记录访问。'
            : '只读运营仅可按用户编号查询匿名使用概况。'
        }
      />
      <section className="panel">
        <UserTable staff={staff} />
      </section>
    </>
  )
}
function Controls({
  list,
  run = false,
}: {
  list: ReturnType<typeof useList<Run>> | ReturnType<typeof useList<PlanRow>>
  run?: boolean
}) {
  const { params, change } = list
  return (
    <div className="filters">
      <SearchBox
        label="输入用户编号"
        numeric
        value={params.get('uid') || ''}
        run={(v) => change('uid', v)}
      />
      {run && (
        <Filter
          label="全部类型"
          value={params.get('kind') || ''}
          run={(v) => change('kind', v)}
          options={kinds}
        />
      )}
      <Filter
        label="全部状态"
        value={params.get('status') || ''}
        run={(v) => change('status', v)}
        options={Object.fromEntries(
          Object.entries(states).filter(([key]) => (key === key.toUpperCase()) === run),
        )}
      />
      <button onClick={list.clear}>重置</button>
    </div>
  )
}
export function Goals() {
  const list = useList<PlanRow>('goals')
  return (
    <>
      <Heading name="目标与计划" desc="按用户和目标状态查询，进度以截至今天的有效任务计算。" />
      <section className="panel">
        <Controls list={list} />
        <Listing list={list}>
          <table>
            <thead>
              <tr>
                {[
                  '目标编号',
                  '用户编号',
                  '计划类型',
                  '当前版本',
                  '执行进度',
                  '每日预算',
                  '开始日期',
                  '状态',
                ].map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.data?.items.map((g) => (
                <tr key={g.id}>
                  <td>#{g.id}</td>
                  <td>#{g.user_id}</td>
                  <td>{g.fitness ? '健身训练' : '通用行动'}</td>
                  <td>{g.version ? 'V' + g.version : '—'}</td>
                  <td>
                    <div className="progress">
                      <progress value={g.done} max={g.planned || 1} />
                      {g.done}/{g.planned}
                    </div>
                  </td>
                  <td>{g.minutes} 分钟</td>
                  <td>{g.start}</td>
                  <td>
                    <Status value={g.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Listing>
      </section>
    </>
  )
}
function Diagnostic({ id }: { id: number }) {
  const { data: m, error, refetch } = useReport<Detail>('runs/' + id)
  if (!m) return <Loading error={error} reload={refetch} />
  return (
    <div className="details">
      <div className="spread">
        <h2>
          {kinds[m.kind]} · #{id}
        </h2>
        <Status value={m.status} />
      </div>
      <dl>
        <dt>运行模式</dt>
        <dd>{m.mode}</dd>
        <dt>发起时间</dt>
        <dd>{stamp(m.created_at)}</dd>
        <dt>结束时间</dt>
        <dd>{stamp(m.ended)}</dd>
        <dt>执行尝试</dt>
        <dd>{m.attempts} 次</dd>
      </dl>
      <h2>模型调用 · {m.calls.length}</h2>
      {m.calls.map((c, i) => (
        <div className="goal" key={i}>
          <div className="spread">
            <b>{c.node}</b>
            <span>{c.duration_ms} ms</span>
          </div>
          <p>
            {c.model} · {c.status} · {c.input_tokens} 输入 / {c.output_tokens} 输出
          </p>
        </div>
      ))}
      <h2>执行轨迹</h2>
      <div>
        {m.nodes.map((n, i) => (
          <div key={i} className="node">
            <i />
            {n.node}
            <small>
              {states[n.status] || n.status} · {n.duration_ms} ms
            </small>
          </div>
        ))}
      </div>
    </div>
  )
}
export function Runs({ admin }: { admin: boolean }) {
  const list = useList<Run>('runs', false, 30000)
  const [id, open] = useState(0)
  return (
    <>
      <Heading name="Agent 运行" desc="监控任务状态、模型用量与执行耗时。每 30 秒更新。" />
      <section className="panel">
        <Controls list={list} run />
        <Listing list={list}>
          <table>
            <thead>
              <tr>
                {[
                  '运行编号',
                  '任务类型',
                  '用户编号',
                  '目标编号',
                  '运行状态',
                  '模式',
                  '调用 / Token',
                  '发起时间',
                  '操作',
                ].map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.data?.items.map((r) => (
                <tr key={r.id}>
                  <td>#{r.id}</td>
                  <td>{kinds[r.kind] || r.kind}</td>
                  <td>#{r.user_id}</td>
                  <td>#{r.goal_id}</td>
                  <td>
                    <Status value={r.status} />
                  </td>
                  <td>{r.mode}</td>
                  <td>
                    {r.calls} / {count(r.tokens)}
                  </td>
                  <td>{stamp(r.created_at)}</td>
                  <td>
                    <button className="text-link" onClick={() => open(r.id)}>
                      运行详情
                    </button>
                    {admin && (
                      <Link className="text-link" to={'/ai/trace/' + r.id}>
                        Trace
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Listing>
        {!!id && (
          <Drawer title="运行详情" close={() => open(0)}>
            <Diagnostic id={id} />
          </Drawer>
        )}
      </section>
    </>
  )
}
export function Audits() {
  const list = useList<Audit>('audit')
  const action: Record<string, string> = {
    login: '登录后台',
    logout: '退出后台',
    member: '查看用户详情',
    diagnostic: '查看运行详情',
    ai_model: '保存模型',
    ai_probe: '测试模型',
    ai_route: '更新路由',
    ai_draft: '提示词草稿',
    ai_trial: '测试提示词',
    ai_publish: '发布提示词',
    ai_trace: '查看运行链路',
    content_create: '创建草稿',
    content_edit: '编辑内容',
    content_replace: '替换模板动作',
    content_publish: '发布上架',
    content_offline: '下架内容',
    content_delete: '移至回收站',
    content_restore: '还原内容',
    content_revert: '恢复历史版本',
    content_upload: '上传图片',
  }
  return (
    <>
      <Heading name="访问审计" desc="记录员工登录、详情访问、内容修改与发布操作。" />
      <section className="panel">
        <Listing list={list}>
          <table>
            <thead>
              <tr>
                <th>编号</th>
                <th>员工</th>
                <th>角色</th>
                <th>操作</th>
                <th>访问对象</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              {list.data?.items.map((a) => (
                <tr key={a.id}>
                  <td>#{a.id}</td>
                  <td>{a.name}</td>
                  <td>{roleName(a.role)}</td>
                  <td>{action[a.action] || a.action}</td>
                  <td>
                    {a.target_id
                      ? (a.action === 'member'
                          ? '用户'
                          : a.action.startsWith('ai_') && a.action !== 'ai_trace'
                            ? '配置'
                            : a.action === 'content_upload'
                              ? '图片'
                              : a.action.startsWith('content_')
                                ? '内容'
                                : '运行') +
                        ' #' +
                        a.target_id
                      : '—'}
                  </td>
                  <td>{stamp(a.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Listing>
      </section>
    </>
  )
}
