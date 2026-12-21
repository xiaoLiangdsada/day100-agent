import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  NavLink,
  Navigate,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import {
  Bell,
  Plus,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  CalendarDays,
  Map,
  Dumbbell,
  Sparkles,
  UserRound,
  ChartNoAxesCombined,
  MessageCircle,
  Settings2,
  LogOut,
  Check,
  Repeat2,
  ListChecks,
  ArrowRight,
  Flag,
  NotebookPen,
} from 'lucide-react'
import { newNonce, api, cache, setToken, useData, refreshAll, SessionExpired } from './api'
import { registerApp, AppAccess, appEntry, reloadApp } from './pwa'
import { useAppViewport } from './viewport'
import { Auth, Settings } from './pages/Account'
import { Assistant } from './pages/Assistant'
import { Home, Review } from './pages/Dashboard'
import { Actions } from './pages/Actions'
import { Training } from './pages/Training'
import { Create, Roadmap, RunDialog, Adjustments } from './pages/Planning'
import { Context, Button, kinds, Modal, labels, useHub, dayLabel } from './shared'
import { Bulletin } from './components/Published'
import { Landscape, Mark } from './components/Scenery'
import type { Profile, Board, Goal, Run } from './types'
import './style.css'
import './training.css'
import './mobile.css'
import './create-lessons.css'

const tabs = [
  ['/', '今天', CalendarDays],
  ['/plan', '计划', Map],
  ['/assistant', 'AI 助手', Sparkles],
  ['/training', '训练', Dumbbell],
  ['/mine', '我的', UserRound],
] as const
const pages: Record<string, string> = {
  '/create': '新建目标',
  '/settings': '个人设置',
  '/roadmap': '百日路线图',
  '/review': '复盘中心',
  '/changes': '计划调整',
  '/actions': '每日行动',
}
const shortcuts = [
  ['/roadmap', '百日路线图', Map],
  ['/actions', '每日行动', ListChecks],
  ['/review', '复盘中心', ChartNoAxesCombined],
  ['/changes', '计划调整', Repeat2],
] as const

function Personal({ logout }: { logout: () => void }) {
  const { profile, goals, busy } = useHub()
  return (
    <div className="stack">
      <section className="panel">
        <div className="person-card">
          <div className="user-disc">{profile.name.slice(0, 1)}</div>
          <div>
            <h2>{profile.name}</h2>
            <p>{profile.email}</p>
          </div>
        </div>
        <div className="personal-counts">
          <div>
            <b>{goals.length}</b>
            <small>全部目标</small>
          </div>
          <div>
            <b>{goals.filter((g) => g.status === 'active').length}</b>
            <small>进行中</small>
          </div>
          <div>
            <b>{profile.minutes}</b>
            <small>工作日分钟</small>
          </div>
        </div>
      </section>
      <section className="panel mobile-list">
        <Link to="/plan">
          <Flag />
          我的目标
          <ChevronRight />
        </Link>
        <Link to="/review">
          <ChartNoAxesCombined />
          复盘中心
          <ChevronRight />
        </Link>
        <Link to="/training?tab=history">
          <Dumbbell />
          训练记录
          <ChevronRight />
        </Link>
        <Link to="/settings">
          <Settings2 />
          个人设置与记忆
          <ChevronRight />
        </Link>
      </section>
      <p className="text-center">
        {profile.demo ? '演示账号 · ' : ''}
        {profile.mode === 'mock' ? '本地规则模式' : profile.model_source || '模型模式'} ·{' '}
        {profile.timezone}
      </p>
      <AppAccess />
      <Button onClick={logout} variant="outline" disabled={busy}>
        <LogOut />
        退出登录
      </Button>
    </div>
  )
}
function Plans() {
  const { board, goals, gid, select } = useHub()
  const navigate = useNavigate()
  return (
    <div className="stack">
      <section className="panel stack">
        <div className="row">
          <h2>我的目标</h2>
          <Link className="link" to="/create">
            <Plus />
            新建目标
          </Link>
        </div>
        <div className="stack compact">
          {goals.map((g) => (
            <button
              className={'goal-choice ' + (gid === g.id ? 'chosen' : '')}
              key={g.id}
              onClick={() => {
                select(g.id)
                navigate('/')
              }}
            >
              <span className="mark">{g.training ? <Dumbbell /> : <Flag />}</span>
              <div>
                <h3>{g.title}</h3>
                <p>
                  {g.start} 开始 · {goalStatus(g.status)}
                </p>
              </div>
              {gid === g.id ? <Check /> : <ChevronRight />}
            </button>
          ))}
          {!goals.length && <p>先创建一个目标，安排接下来的 100 天。</p>}
        </div>
      </section>
      {board?.plan && (
        <section className="panel mobile-list">
          <small>当前目标 · {board.goal.title}</small>
          {shortcuts.map(([to, label, Icon]) => (
            <Link key={to} to={to}>
              <Icon />
              {label}
              <ChevronRight />
            </Link>
          ))}
        </section>
      )}
    </div>
  )
}
function goalStatus(s: string) {
  return (
    (
      {
        active: '进行中',
        completed: '已完成',
        draft: '待确认',
        rejected: '未采纳',
        archived: '已归档',
      } as Record<string, string>
    )[s] || s
  )
}

function Shell({ profile }: { profile: Profile }) {
  const [choice, select] = useState(0)
  const [dialog, openRun] = useState(0),
    [menu, setMenu] = useState<'goals' | 'notices' | ''>(''),
    [busy, setBusy] = useState(false),
    [toast, notify] = useState('')
  const { pathname } = useLocation(),
    navigate = useNavigate()
  const { data: goals = [], isLoading, error: goalError } = useData<Goal[]>('/goals?size=100')
  const gid =
    goals.find((g) => g.id === choice)?.id ||
    goals.find((g) => g.status === 'active')?.id ||
    goals[0]?.id ||
    0
  const { data: board, error } = useData<Board>('/goals/' + gid, !!gid)
  const { data: runs } = useData<Run[]>('/runs?gid=' + gid, !!gid)
  const waiting =
    runs?.filter(
      (r) =>
        r.status === 'WAITING_CONFIRMATION' &&
        (r.kind !== 'review' || r.output.base === board?.plan?.number),
    ) || []
  const planning = runs?.find((r) => r.kind === 'plan')
  const appliedPlan = planning?.status === 'SUCCESS' && !!planning.output.version
  // The user can dismiss a running dialog, leaving only the background run list.
  useEffect(() => {
    if (!gid || !appliedPlan || board?.plan || !board?.goal.id) return
    void cache.invalidateQueries({ queryKey: ['/goals/' + gid] })
    void cache.invalidateQueries({ queryKey: ['/goals?size=100'] })
  }, [gid, appliedPlan, board?.plan, board?.goal.id])
  const { data: notes } = useData<Board['notices']>('/notifications', !board)
  const notices = board?.notices || notes || []
  useEffect(() => {
    // Migrate this account away from the previous email-keyed preference.
    try {
      localStorage.removeItem('goal.' + profile.email)
    } catch {
      // Safari can disable site storage independently of in-memory UI state.
    }
  }, [profile.email])
  useEffect(() => {
    setMenu('')
    window.scrollTo(0, 0)
  }, [pathname, gid])
  useEffect(() => {
    if (toast) {
      const id = setTimeout(() => notify(''), 2800)
      return () => clearTimeout(id)
    }
  }, [toast])
  async function act(fn: () => Promise<unknown>, refresh = true) {
    if (busy) return
    setBusy(true)
    try {
      await fn()
      if (refresh) await refreshAll()
    } catch (err) {
      notify((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  async function logout() {
    await api('/auth/logout', {})
    setToken('')
    cache.clear()
    window.location.replace(appEntry)
  }
  const valid = board?.plan
  const start =
    isLoading || (!board && gid) || goalError ? (
      <div className="empty">{error?.message || goalError?.message || '正在加载目标…'}</div>
    ) : (
      <section className="hero intro app-first">
        <Landscape />
        <div className="hero-content">
          <span className="tag">DAY 01 / 100</span>
          <h1>{board?.goal.title || '接下来 100 天，想做成什么？'}</h1>
          {planning ? (
            <>
              <p>目标规划 · {labels[planning.status]}</p>
              <div className="flex flex-wrap gap-2">
                <Button onClick={() => openRun(planning.id)}>
                  查看规划进度
                  <ArrowRight />
                </Button>
                {!appliedPlan &&
                  ['CANCELLED', 'FAILED', 'SUCCESS'].includes(planning.status) &&
                  board?.goal.status === 'draft' && (
                    <Button
                      variant="outline"
                      onClick={() =>
                        act(async () =>
                          openRun(
                            (await api<Run>('/goals/' + gid + '/jobs/plan', { nonce: newNonce() })).id,
                          ),
                        )
                      }
                    >
                      重新生成
                    </Button>
                  )}
              </div>
            </>
          ) : (
            <>
              <p>创建目标，确认计划，从今天的第一步开始。</p>
              <Button asChild>
                <Link to="/create">
                  <Plus />
                  创建第一个目标
                </Link>
              </Button>
            </>
          )}
        </div>
      </section>
    )
  const title = pages[pathname] || tabs.find(([p]) => p === pathname)?.[1] || '今天'
  return (
    <Context.Provider value={{ profile, gid, goals, board, select, openRun, notify, act, busy }}>
      <div className={'shell pocket ' + (profile.theme === 'dark' ? 'dark' : '')}>
        <main className="workspace">
          <div className="app-heading">
            <div className="app-heading-left">
              {pages[pathname] && (
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="返回"
                  onClick={() =>
                    navigate(
                      pathname === '/settings' ? '/mine' : pathname === '/create' ? '/' : '/plan',
                    )
                  }
                >
                  <ChevronLeft />
                </Button>
              )}
              {pathname === '/' ? (
                <div>
                  <small>{dayLabel(board?.today || profile.today)}</small>
                  <h1>你好，{profile.name}</h1>
                </div>
              ) : (
                <h1>{title}</h1>
              )}
            </div>
            <div className="app-heading-right">
              {profile.mode === 'mock' && <span className="app-mode">演示 · Mock</span>}
              <Button
                size="icon"
                aria-label="通知"
                className="bell"
                variant="ghost"
                onClick={() => setMenu('notices')}
              >
                <Bell />
                {notices.some((n) => !n.seen) && <i />}
              </Button>
            </div>
          </div>
          {goals.length > 0 && ['/', '/assistant', '/training'].includes(pathname) && (
            <button className="goal-switcher" aria-label="选择目标" onClick={() => setMenu('goals')}>
              <Flag size={15} />
              <span>{board?.goal.title || '选择目标'}</span>
              <ChevronDown size={14} />
            </button>
          )}
          {pathname === '/' && <Bulletin fitness={!!board?.goal.training} />}
          {waiting.length > 0 && valid && (
            <button className="callout mb-4 w-full" onClick={() => openRun(waiting[0].id)}>
              {kinds[waiting[0].kind]}等待你的确认
              <ArrowRight />
            </button>
          )}
          <Routes key={gid}>
            <Route path="/" element={valid ? <Home b={board!} /> : start} />
            <Route path="/create" element={<Create />} />
            <Route path="/plan" element={<Plans />} />
            <Route path="/mine" element={<Personal logout={() => act(logout, false)} />} />
            <Route path="/training" element={<Training />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/roadmap" element={valid ? <Roadmap /> : start} />
            <Route path="/changes" element={valid ? <Adjustments /> : start} />
            <Route path="/actions" element={valid ? <Actions b={board!} /> : start} />
            <Route path="/review" element={valid ? <Review b={board!} /> : start} />
            <Route
              path="/assistant"
              element={
                <Assistant planning={planning} loading={isLoading || (!!gid && !board && !error)} />
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
        <nav className="dock" aria-label="主要功能">
          {tabs.map(([path, name, Icon]) => (
            <NavLink
              end
              key={path}
              to={path}
              className={({ isActive }) =>
                (isActive ||
                (path === '/plan' &&
                  ['/roadmap', '/actions', '/changes', '/review'].includes(pathname)) ||
                (path === '/mine' && pathname === '/settings')
                  ? 'selected '
                  : '') + (path === '/assistant' ? 'assistant-tab' : '')
              }
            >
              <span>
                <Icon />
              </span>
              {name}
            </NavLink>
          ))}
        </nav>
        {!!dialog && <RunDialog key={dialog} id={dialog} close={() => openRun(0)} />}
        {menu === 'goals' && (
          <Modal title="切换目标" close={() => setMenu('')}>
            {goals.map((g) => (
              <button
                key={g.id}
                className={'goal-choice ' + (g.id === gid ? 'chosen' : '')}
                onClick={() => {
                  select(g.id)
                  setMenu('')
                }}
              >
                <span className="mark">{g.training ? <Dumbbell /> : <NotebookPen />}</span>
                <div>
                  <h3>{g.title}</h3>
                  <p>
                    {goalStatus(g.status)} · 每日 {g.minutes} 分钟
                  </p>
                </div>
                {g.id === gid && <Check />}
              </button>
            ))}
            <Button asChild>
              <Link to="/create">
                <Plus />
                新建目标
              </Link>
            </Button>
          </Modal>
        )}
        {menu === 'notices' && (
          <Modal title="消息与待办" close={() => setMenu('')}>
            {waiting.map((r) => (
              <Button
                key={r.id}
                onClick={() => {
                  setMenu('')
                  openRun(r.id)
                }}
              >
                <MessageCircle />
                {kinds[r.kind]} · 待你确认
              </Button>
            ))}
            {notices.map((n) => (
              <div className="row" key={n.id}>
                <p>{n.message}</p>
                {!n.seen && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => act(() => api('/notifications/' + n.id + '/seen', {}))}
                  >
                    标为已读
                  </Button>
                )}
              </div>
            ))}
            {!waiting.length && !notices.length && <p>暂无新消息</p>}
          </Modal>
        )}
        {toast && (
          <div role="alert" className="toast">
            {toast}
          </div>
        )}
      </div>
    </Context.Provider>
  )
}
function App() {
  useAppViewport()
  const { data, isLoading, error, refetch } = useData<Profile>('/me')
  useEffect(() => {
    function end() {
      if (cache.getQueryData(['/me'])) {
        cache.clear()
        reloadApp()
      }
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) reloadApp()
    }
    window.addEventListener('pageshow', restore)
    window.addEventListener('signedout', end)
    return () => {
      window.removeEventListener('pageshow', restore)
      window.removeEventListener('signedout', end)
    }
  }, [])
  if (isLoading)
    return (
      <div className="splash">
        <Mark />
      </div>
    )
  if (!data && error && !(error instanceof SessionExpired))
    return (
      <main className="splash">
        <section className="panel stack" role="alert">
          <h2>暂时无法连接 Day100</h2>
          <p>请检查网络连接和服务状态，然后重试。</p>
          <Button onClick={() => void refetch()}>重新连接</Button>
        </section>
      </main>
    )
  return data ? <Shell profile={data} /> : <Auth />
}
registerApp()
createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={cache}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
)
