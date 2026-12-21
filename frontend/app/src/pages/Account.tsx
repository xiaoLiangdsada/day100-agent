import { useState, type FormEvent } from 'react'
import { ArrowRight, Eye, EyeOff, Trash2, Pencil } from 'lucide-react'
import { api, refreshAll, setToken, useData } from '../api'
import { Button, useHub, time } from '../shared'
import type { Memory } from '../types'
import { MinutesField } from '../components/MinutesField'
import { AppAccess } from '../pwa'
import { Landscape, Mark } from '../components/Scenery'

export function Auth() {
  const [signup, set] = useState(false),
    [show, setShow] = useState(false),
    [error, setError] = useState(''),
    [busy, working] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (busy) return
    setError('')
    working(true)
    try {
      const args = Object.fromEntries(new FormData(e.currentTarget))
      const r = await api<{ token: string }>('/auth/' + (signup ? 'register' : 'login'), args)
      setToken(r.token)
      await refreshAll()
    } catch (err) {
      setError(err instanceof TypeError ? '无法连接服务，请检查网络后重试。' : (err as Error).message)
    } finally {
      working(false)
    }
  }
  return (
    <main className="auth">
      <div className="poster">
        <Landscape tall />
        <div className="poster-text">
          <h1>
            用 100 天，
            <br />
            走近一个目标。
          </h1>
          <p>规划路线，专注今天，记录每一步。</p>
        </div>
      </div>
      <div className="login">
        <div className="stack">
          <div className="brand">
            <Mark />
            Day100<span>百日行动</span>
          </div>
          <div>
            <div className="auth-heading">
              <h1>{signup ? '创建你的账号' : '欢迎回来'}</h1>
              <button
                className="auth-switch"
                type="button"
                disabled={busy}
                onClick={() => {
                  set(!signup)
                  setShow(false)
                  setError('')
                }}
              >
                {signup ? '返回登录' : '立即注册'}
              </button>
            </div>
            <p>
              {signup
                ? window.isSecureContext
                  ? '注册后就能创建你的第一个百日目标。'
                  : '当前连接未加密，请使用测试邮箱和单独的密码。'
                : '登录后继续今天的行动。'}
            </p>
          </div>
          <form key={signup ? 'signup' : 'login'} className="stack" onSubmit={submit}>
            {signup && (
              <label>
                怎么称呼你
                <input
                  name="name"
                  required
                  pattern=".*\S.*"
                  title="请输入昵称"
                  maxLength={40}
                  placeholder="昵称"
                  autoComplete="nickname"
                  enterKeyHint="next"
                />
              </label>
            )}
            <label>
              邮箱
              <input
                type="email"
                autoComplete={signup ? 'email' : 'username'}
                autoCapitalize="none"
                spellCheck={false}
                inputMode="email"
                enterKeyHint="next"
                placeholder="name@example.com"
                name="email"
                required
              />
            </label>
            <label>
              密码
              <div className="password">
                <input
                  type={show ? 'text' : 'password'}
                  name="password"
                  enterKeyHint="done"
                  placeholder="至少 8 位字符"
                  autoComplete={signup ? 'new-password' : 'current-password'}
                  minLength={8}
                  maxLength={128}
                  required
                />
                <button
                  aria-label={show ? '隐藏密码' : '显示密码'}
                  type="button"
                  onClick={() => setShow(!show)}
                >
                  {show ? <EyeOff /> : <Eye />}
                </button>
              </div>
            </label>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <Button disabled={busy}>
              {busy ? '请稍候' : signup ? '注册并登录' : '登录'}
              <ArrowRight />
            </Button>
          </form>
          <AppAccess />
        </div>
      </div>
    </main>
  )
}

function Note({ entry }: { entry: Memory }) {
  const { act, profile } = useHub()
  const [editing, set] = useState(false)
  return (
    <div className="line">
      {editing ? (
        <form
          className="stack compact"
          onSubmit={(e) => {
            e.preventDefault()
            const content = new FormData(e.currentTarget).get('content')
            void act(async () => {
              await api('/memories/' + entry.id, { content }, 'PUT')
              set(false)
            })
          }}
        >
          <textarea name="content" required defaultValue={entry.content} />
          <div className="row">
            <Button type="button" size="sm" variant="ghost" onClick={() => set(false)}>
              取消
            </Button>
            <Button size="sm">确认保存</Button>
          </div>
        </form>
      ) : (
        <div className="row">
          <div>
            {entry.content}
            <p>
              {entry.confirmed ? '已确认' : '模型推断 · 待确认'} · {entry.source} ·{' '}
              {time(entry.updated_at, profile.timezone)}
            </p>
          </div>
          <div className="flex">
            <Button variant="ghost" size="icon" aria-label="编辑记忆" onClick={() => set(true)}>
              <Pencil />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="删除记忆"
              onClick={() => {
                if (window.confirm('删除这条记忆？'))
                  void act(() => api('/memories/' + entry.id, undefined, 'DELETE'))
              }}
            >
              <Trash2 />
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
export function Settings() {
  const { profile: p, busy, act, notify } = useHub()
  const { data: list } = useData<Memory[]>('/memories')
  return (
    <div className="grid-main">
      <section className="panel stack">
        <h2>个人偏好</h2>
        <p>{p.email}</p>
        <form
          className="stack"
          key={p.theme}
          onSubmit={(e) => {
            e.preventDefault()
            const data = Object.fromEntries(new FormData(e.currentTarget))
            void act(async () => {
              await api('/me', { ...data, minutes: +data.minutes, weekend: +data.weekend }, 'PUT')
              notify('设置已更新')
            })
          }}
        >
          <label>
            昵称
            <input name="name" defaultValue={p.name} required />
          </label>
          <div className="two">
            <label>
              职业方向
              <input name="direction" defaultValue={p.direction} />
            </label>
            <label>
              能力水平
              <input name="level" defaultValue={p.level} />
            </label>
          </div>
          <div className="two">
            <MinutesField value={p.minutes} label="工作日（分钟）" />
            <MinutesField name="weekend" value={p.weekend} label="休息日（分钟）" allowZero />
          </div>
          <p>已排定的行动需通过计划调整更新。周六和周日按休息日计算。</p>
          <div className="two">
            <label>
              提醒时间
              <input required name="reminder" type="time" defaultValue={p.reminder} />
            </label>
            <label>
              主题
              <select name="theme" defaultValue={p.theme}>
                <option value="light">浅色</option>
                <option value="dark">深色</option>
              </select>
            </label>
          </div>
          <label>
            时区
            <input name="timezone" list="zones" defaultValue={p.timezone} required />
            <datalist id="zones">
              {Intl.supportedValuesOf('timeZone').map((z) => (
                <option key={z}>{z}</option>
              ))}
            </datalist>
          </label>
          <label>
            目标偏好
            <textarea name="preference" defaultValue={p.preference} maxLength={500} />
          </label>
          <Button disabled={busy}>保存设置</Button>
        </form>
      </section>
      <section className="panel stack">
        <h2>长期记忆</h2>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            const f = e.currentTarget
            void act(async () => {
              await api('/memories', { content: new FormData(f).get('content') })
              f.reset()
            })
          }}
        >
          <input
            name="content"
            aria-label="添加记忆"
            placeholder="记录偏好或经验"
            required
            maxLength={1000}
          />
          <Button size="sm">添加</Button>
        </form>
        {list?.map((m) => (
          <Note key={m.id} entry={m} />
        ))}
      </section>
    </div>
  )
}
