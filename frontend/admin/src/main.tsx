import { useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, NavLink, Navigate, Routes, Route, useLocation } from 'react-router-dom'
import { QueryClientProvider, useIsFetching } from '@tanstack/react-query'
import {
  Activity,
  Cpu,
  FileSliders,
  Workflow,
  ListTree,
  ArrowRight,
  Blocks,
  ChartNoAxesCombined,
  ChevronRight,
  Eye,
  EyeOff,
  GalleryVerticalEnd,
  KeyRound,
  LogOut,
  Menu,
  RefreshCw,
  ScrollText,
  ShieldCheck,
  UsersRound,
  X,
} from 'lucide-react'
import { ApiError, cache, request, roleName, useReport, type Staff } from './api'
import { Overview } from './Overview'
import { Directory, Goals, Runs, Audits } from './Reports'
import { ContentManager } from './ContentManager'
import { kinds as contentKinds } from './content'
import { Teaching } from './Teaching'
import { AiSettings } from './AiSettings'
import { Dashboard, Calls, AiTrace } from './AiReports'
import './style.css'
import './content.css'
import './ai.css'

function Brand() {
  return (
    <div className="brand">
      <svg width="36" height="36" viewBox="0 0 40 40" aria-hidden>
        <rect width="40" height="40" rx="12" fill="currentColor" />
        <path
          d="M7 28 18 10l4.5 7.5M15 28l9.5-14L33 28Z"
          stroke="white"
          strokeWidth="2.8"
          fill="none"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        <circle cx="28" cy="9" r="2.6" fill="#efce81" />
      </svg>
      Day100<span>管理端</span>
    </div>
  )
}
function Login() {
  const phoneConsole = location.port === '8103'
  const local =
    ['localhost', '127.0.0.1'].includes(location.hostname) && ['8100', '8103'].includes(location.port)
  const consoleName = phoneConsole ? '手机演示后台' : '主站管理后台'
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [show, setShow] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const fields = new FormData(e.currentTarget)
      const me = await request<Staff>('login', {
        email: String(fields.get('email')).trim(),
        password: String(fields.get('password')).replace(/[\r\n]+$/, ''),
      })
      cache.setQueryData(['me'], me)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="login">
      <section className="intro">
        <Brand />
        <div>
          <span className="overline">DAY100 &nbsp; / &nbsp; OPERATIONS</span>
          <h1>
            百日行动
            <br />
            运营管理后台
          </h1>
          <p>管理训练与教程内容，了解用户活跃度和计划进展。</p>
        </div>
        <svg
          className="contours"
          viewBox="0 0 800 500"
          preserveAspectRatio="xMidYMax slice"
          aria-hidden
        >
          <defs>
            <linearGradient id="ridge" gradientTransform="rotate(90)">
              <stop stopColor="#b3efc6" stopOpacity=".25" />
              <stop offset="1" stopColor="#5ccaac" stopOpacity="0" />
            </linearGradient>
          </defs>
          <circle cx="592" cy="146" r="55" fill="#f0d8a0" />
          <path d="M-10 270 Q130 180 302 268 T574 170 T830 126V530H-10Z" fill="url(#ridge)" />
          {Array.from({ length: 27 }, (_, i) => (
            <path
              key={i}
              d={
                'M-15 ' +
                (240 + i * 10) +
                ' Q127 ' +
                (160 + i * 20) +
                ' 309 ' +
                (263 + i * 6) +
                ' T565 ' +
                (184 + i * 11) +
                ' T840 ' +
                (120 + i * 15)
              }
              stroke="#b5f1cc"
              strokeOpacity={0.48 - i * 0.011}
              strokeWidth="1.3"
              fill="none"
            />
          ))}
          {Array.from({ length: 15 }, (_, i) => (
            <path
              key={i}
              d={
                'M-10 ' +
                (367 + i * 10) +
                ' Q210 ' +
                (230 + i * 13) +
                ' 430 ' +
                (348 + i * 9) +
                ' T840 ' +
                (253 + i * 12)
              }
              fill="none"
              stroke="#a3dcbf"
              strokeOpacity=".36"
            />
          ))}
        </svg>
        <small>Day100 &nbsp; / &nbsp; 百日行动</small>
      </section>
      <section className="signin">
        <form onSubmit={submit}>
          <Brand />
          <div className="safe">
            <ShieldCheck size={24} />
          </div>
          <h2>{local ? consoleName : '登录管理后台'}</h2>
          <p>
            {local
              ? phoneConsole
                ? '管理 8101 手机端用户和内容'
                : '管理 8102 主站用户和内容'
              : '请使用管理员或运营人员账号'}
          </p>
          <label>
            工作邮箱
            <input
              type="email"
              name="email"
              placeholder="请输入工作邮箱"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
          </label>
          <label>
            密码
            <div className="password">
              <input
                type={show ? 'text' : 'password'}
                name="password"
                placeholder="请输入密码"
                autoComplete="current-password"
                minLength={8}
                maxLength={128}
                required
              />
              <button
                type="button"
                aria-label={show ? '隐藏密码' : '显示密码'}
                onClick={() => setShow(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            {busy ? '登录中…' : '登录后台'}
            <ArrowRight size={18} />
          </button>
          <div className="hint">
            <KeyRound size={15} />
            {local
              ? '请使用本后台的员工账号。两个后台密码独立，自动填充后请核对。'
              : '后台权限由系统管理员分配'}
          </div>
        </form>
      </section>
    </main>
  )
}
const nav = [
  ['/', '数据总览', ChartNoAxesCombined],
  ['/users', '用户管理', UsersRound],
  ['/goals', '目标与计划', GalleryVerticalEnd],
  ...Object.entries(contentKinds).map(([key, k]) => ['/content/' + key, k.name, k.icon] as const),
  ['/teaching', '教学与审核', GalleryVerticalEnd],
  ['/ai/dashboard', 'AI 数据看板', Activity],
  ['/ai/models', '模型管理', Cpu],
  ['/ai/agents', 'Agent 管理', Workflow],
  ['/ai/prompts', 'Prompt 管理', FileSliders],
  ['/ai/calls', 'AI 调用记录', ListTree],
  ['/runs', 'Agent 运行', Blocks],
  ['/audit', '访问审计', ScrollText],
  ['/roles', '角色与权限', ShieldCheck],
] as const

function Roles({ staff }: { staff: Staff }) {
  const groups = [
    ['数据总览', '汇总趋势与统计指标', true],
    ['用户目录', '查看脱敏编号及使用概况', true],
    ['用户详情', '查看姓名、完整邮箱与目标名称', false],
    ['目标与计划', '查看计划状态和任务完成量', true],
    ['内容预览', '查询动作、模板、文章及历史版本', true],
    ['内容管理', '创建、修改、上下架、上传、删除与恢复', false],
    ['Agent 运行', '查看节点、调用耗时与用量', true],
    ['AI 数据看板', '查看按运行模式划分的汇总趋势', true],
    ['AI 配置及调用明细', '模型、路由、提示版本、测试和完整执行链路', false],
    ['访问审计', '查看员工访问记录', false],
  ]
  return (
    <>
      <div className="heading">
        <div>
          <h1>角色与权限</h1>
          <p>当前身份为{roleName(staff.role)}。后台区分内容发布权限与个人数据访问权限。</p>
        </div>
      </div>
      <section className="panel">
        <div className="scrolltable">
          <table>
            <thead>
              <tr>
                <th>功能</th>
                <th>可查看范围</th>
                <th>管理员</th>
                <th>只读运营</th>
              </tr>
            </thead>
            <tbody>
              {groups.map(([name, desc, visible]) => (
                <tr key={String(name)}>
                  <td>{name}</td>
                  <td>{desc}</td>
                  <td className="green">允许</td>
                  <td className={visible ? 'green' : ''}>{visible ? '允许' : '不可访问'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="footnote">
          个人操作由用户在 App
          中完成。两类后台角色均无法读取对话、长期记忆、打卡正文或代替用户确认计划。
        </p>
      </section>
    </>
  )
}
function Shell({ staff }: { staff: Staff }) {
  const [open, set] = useState(false),
    [logoutError, warn] = useState('')
  const location = useLocation()
  const loading = useIsFetching()
  const allowed = nav.filter(
    ([to]) =>
      staff.role === 'admin' || (to !== '/audit' && (!to.startsWith('/ai/') || to === '/ai/dashboard')),
  )
  const title = location.pathname.startsWith('/ai/trace/')
    ? 'Agent Trace'
    : allowed.find(([to]) => to === location.pathname)?.[1]
  useEffect(() => {
    set(false)
    window.scrollTo(0, 0)
    document.title = (title || '管理后台') + ' · Day100'
  }, [location, title])
  async function logout() {
    try {
      await request('logout', {})
      cache.clear()
      window.location.replace('/')
    } catch (err) {
      warn((err as Error).message)
    }
  }
  return (
    <div className="admin">
      {open && <button aria-label="关闭导航" className="veil" onClick={() => set(false)} />}
      <aside className={'rail ' + (open ? 'open' : '')}>
        <Brand />
        <nav>
          {allowed.map(([to, label, Icon]) => (
            <div key={to}>
              {(to === '/' ||
                to === '/content/exercise' ||
                to === '/ai/dashboard' ||
                (to === '/roles' && staff.role === 'operator') ||
                to === '/audit') && (
                <small>
                  {to === '/'
                    ? '运营中心'
                    : to === '/content/exercise'
                      ? '内容管理'
                      : to === '/ai/dashboard'
                        ? '智能服务'
                        : '系统管理'}
                </small>
              )}
              <NavLink to={to} end onClick={() => set(false)}>
                <Icon />
                {label}
              </NavLink>
            </div>
          ))}
        </nav>
        <div className="rail-bottom">
          <div className="identity">
            <span className="avatar">{staff.name.slice(0, 1)}</span>
            <div>
              <b>{staff.name}</b>
              <p>{roleName(staff.role)}</p>
            </div>
            <button aria-label="退出登录" title="退出登录" onClick={logout}>
              <LogOut />
            </button>
          </div>
          {logoutError && <p role="alert">{logoutError}</p>}
        </div>
      </aside>
      <div className="content">
        <header>
          <div className="line">
            <button aria-label="打开导航" className="hamburger" onClick={() => set(!open)}>
              {open ? <X /> : <Menu />}
            </button>
            <span>管理后台</span>
            <ChevronRight size={15} />
            <b>{title}</b>
          </div>
          <div className="line">
            <span className="env">
              {staff.mode === 'mock' ? 'Mock 模式' : staff.model_source || '模型模式'}
            </span>
            <button
              title="刷新当前数据"
              aria-label="刷新数据"
              className={loading ? 'spinning' : ''}
              onClick={() => cache.invalidateQueries()}
            >
              <RefreshCw size={17} />
            </button>
          </div>
        </header>
        <main className="workspace">
          <Routes>
            <Route path="/" element={<Overview staff={staff} />} />
            <Route path="/users" element={<Directory staff={staff} />} />
            <Route path="/goals" element={<Goals />} />
            {Object.keys(contentKinds).map((kind) => (
              <Route
                key={kind}
                path={'/content/' + kind}
                element={
                  <ContentManager key={kind} kind={kind as keyof typeof contentKinds} staff={staff} />
                }
              />
            ))}
            <Route path="/teaching" element={<Teaching admin={staff.role === 'admin'} />} />
            <Route path="/runs" element={<Runs admin={staff.role === 'admin'} />} />
            <Route path="/ai/dashboard" element={<Dashboard />} />
            {staff.role === 'admin' && (
              <>
                {(['models', 'agents', 'prompts'] as const).map((page) => (
                  <Route
                    key={page}
                    path={'/ai/' + page}
                    element={<AiSettings key={page} page={page} />}
                  />
                ))}
                <Route path="/ai/calls" element={<Calls />} />
                <Route path="/ai/trace/:rid" element={<AiTrace />} />
              </>
            )}
            {staff.role === 'admin' && <Route path="/audit" element={<Audits />} />}
            <Route path="/roles" element={<Roles staff={staff} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}
function Root() {
  const { data, error, isPending, refetch } = useReport<Staff>('me', 60000)
  if (isPending)
    return (
      <div className="splash">
        <Brand />
      </div>
    )
  if (error && (!(error instanceof ApiError) || error.status !== 401))
    return (
      <div className="splash">
        <p>{error.message}</p>
        <button onClick={() => refetch()}>重试</button>
      </div>
    )
  return data ? <Shell staff={data} /> : <Login />
}
createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={cache}>
    <BrowserRouter>
      <Root />
    </BrowserRouter>
  </QueryClientProvider>,
)
