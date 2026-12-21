import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  ChevronRight,
  ChevronLeft,
  Copy,
  History,
  ImageOff,
  Plus,
  Search,
  Trash2,
  AlertTriangle,
  Undo2,
  PlayCircle,
  Layers3,
  ArrowUpRight,
} from 'lucide-react'
import { cache, request, stamp, useReport, type Staff, type Paginated } from './api'
import { Drawer, Loading } from './Reports'
import { References } from './References'
import { Editor, Preview } from './ContentEditor'
import {
  actions,
  historyLabels,
  kinds,
  label,
  list,
  media,
  states,
  summary,
  text,
  transitions,
  type Action,
  type Kind,
  type Options,
  type Revision,
  type Row,
  type State,
} from './content'

type Listing = Paginated<Row> & { counts: Partial<Record<State, number>>; groups: string[] }
type Overlay =
  | { type: 'edit' | 'copy' | 'new'; source?: Row }
  | { type: 'history' | 'preview' | 'references'; source: Row }
  | { type: 'confirm'; records: Row[]; action: Action }
const tabs = ['', 'published', 'draft', 'offline', 'deleted'] as const

function Pages({
  page,
  size,
  total,
  change,
}: {
  page: number
  size: number
  total: number
  change: (value: number) => void
}) {
  const last = Math.max(1, Math.ceil(total / size))
  return (
    <div className="spread pager">
      <p>共 {total} 条记录</p>
      <div className="line">
        <button aria-label="上一页" disabled={page <= 1} onClick={() => change(page - 1)}>
          <ChevronLeft />
        </button>
        <span>
          {page} / {last}
        </span>
        <button aria-label="下一页" disabled={page >= last} onClick={() => change(page + 1)}>
          <ChevronRight />
        </button>
      </div>
    </div>
  )
}

function VersionList({
  source,
  admin,
  options,
  done,
  close,
}: {
  source: Row
  admin: boolean
  options: Options
  done: (message: string) => void
  close: () => void
}) {
  const [page, setPage] = useState(1)
  const [target, setTarget] = useState<number>()
  const [error, warn] = useState(''),
    [busy, setBusy] = useState(false)
  const path = 'content/' + source.kind + '/' + source.id
  const q = useReport<Paginated<Revision>>(path + '/history?page=' + page)
  async function revert() {
    if (!target || busy) return
    setBusy(true)
    warn('')
    try {
      await request(path + '/revert', { source: target, revision: source.revision })
      done('已将 V' + target + ' 恢复为新草稿，请核对后上架')
    } catch (err) {
      warn((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const mayRestore = admin && ['draft', 'offline'].includes(source.state)
  return (
    <Drawer title="版本记录" close={close}>
      <div className="cms-history">
        <h2>{source.title}</h2>
        <p>
          保留每次保存和状态变更。{admin ? '请在草稿或已下架状态恢复，恢复操作会新增一个版本。' : ''}
        </p>
        {!q.data ? (
          <Loading error={q.error} reload={q.refetch} />
        ) : (
          <>
            {q.data.items.map((v) => (
              <details key={v.revision}>
                <summary>
                  <strong>
                    V{v.revision} · {historyLabels[v.action]}
                  </strong>
                  <small>
                    {v.editor || '系统'} · {stamp(v.updated_at)}
                  </small>
                </summary>
                <Preview kind={source.kind} draft={v} options={options} />
                {mayRestore && v.revision < source.revision && (
                  <button className="text-link" onClick={() => setTarget(v.revision)}>
                    <Undo2 />
                    恢复此版本
                  </button>
                )}
              </details>
            ))}
            <Pages {...q.data} change={setPage} />
          </>
        )}
        {target && (
          <div className="cms-bar">
            <p>将 V{target} 的内容和排序恢复为草稿，原版本继续保留。</p>
            {error && <p role="alert">{error}</p>}
            <div className="spread">
              <button onClick={() => setTarget(undefined)}>取消</button>
              <button disabled={busy} className="cms-primary" onClick={revert}>
                确认恢复
              </button>
            </div>
          </div>
        )}
      </div>
    </Drawer>
  )
}

function Properties({ item, inspect }: { item: Row; inspect: () => void }) {
  const p = item.payload
  if (item.kind === 'exercise')
    return (
      <div className="cms-meta">
        <span>{list(p, 'frames').length} 张图解</span>
        <span>
          {p.clip && p.clip !== 'none' ? (
            <>
              <PlayCircle /> 有视频
            </>
          ) : p.clip === 'none' ? (
            '仅图文'
          ) : (
            '自动匹配'
          )}
        </span>
        {item.references ? (
          <button className="cms-references" onClick={inspect}>
            {item.references} 套在架模板引用 <ArrowUpRight />
          </button>
        ) : (
          <small>未被在架模板引用</small>
        )}
      </div>
    )
  if (item.kind === 'routine')
    return (
      <div className="cms-meta">
        <span>
          <Layers3 />
          {list(p, 'moves').length} 项主训练
        </span>
        {item.warnings?.length ? (
          <small className="cms-warn" title={item.warnings.join(' · ')}>
            <AlertTriangle /> {item.warnings.length} 个动作需处理
          </small>
        ) : (
          <small>2 项热身 · 1 项放松</small>
        )}
      </div>
    )
  if (item.kind === 'banner')
    return (
      <div className="cms-meta">
        {text(p, 'start') || '即日起'} 至 {text(p, 'end') || '长期有效'}
      </div>
    )
  if (item.kind === 'article')
    return (
      <div className="cms-meta">
        {text(p, 'body').length} 字{text(p, 'link') ? ' · 含外链' : ''}
      </div>
    )
  if (item.kind === 'direction')
    return <span>{p.minutes ? text(p, 'minutes') + ' 分钟 / 天' : '使用个人时间'}</span>
  return <span>助手输入框上方</span>
}

export function ContentManager({ kind, staff }: { kind: Kind; staff: Staff }) {
  const admin = staff.role === 'admin'
  const meta = kinds[kind]
  const [tab, choose] = useState<State | ''>('')
  const [input, write] = useState(''),
    [q, find] = useState(''),
    [group, filter] = useState('')
  const [page, pageTo] = useState(1)
  const [selection, select] = useState<Row[]>([])
  const [layer, open] = useState<Overlay | null>(null)
  const [busy, setBusy] = useState(false),
    [error, warn] = useState(''),
    [notice, tell] = useState('')
  const root = 'content/' + kind
  const args = new URLSearchParams({ q, page: String(page), size: '10', group })
  if (tab) args.set('state', tab)
  const report = useReport<Listing>(root + '?' + args.toString())
  const choices = useReport<Options>('content-options')
  const data = report.data
  const options = choices.data || { hosts: [], exercises: [] }
  const rows = data?.items || []
  const all = rows.length > 0 && rows.every((r) => selection.some((x) => x.id === r.id))
  const available = (Object.keys(actions) as Action[]).filter((a) =>
    selection.every((item) => transitions[item.state].includes(a)),
  )
  function resetPage(n = 1) {
    pageTo(n)
    select([])
  }
  function switchTab(value: State | '') {
    choose(value)
    resetPage()
  }
  function clear() {
    find('')
    write('')
    filter('')
    resetPage()
  }
  function close() {
    if (!busy) {
      open(null)
      warn('')
    }
  }
  function done(message: string) {
    const created = layer?.type === 'new' || layer?.type === 'copy'
    if (created) {
      clear()
      switchTab('draft')
    } else if (layer?.type === 'confirm' && layer.records.length === rows.length && page > 1)
      resetPage(page - 1)
    open(null)
    warn('')
    select([])
    tell(message)
    void cache.invalidateQueries({
      predicate: ({ queryKey }) =>
        String(queryKey[0]).startsWith('content') || String(queryKey[0]).startsWith('audit'),
    })
  }
  useEffect(() => {
    if (notice) {
      const timer = setTimeout(() => tell(''), 4500)
      return () => clearTimeout(timer)
    }
  }, [notice])
  async function apply() {
    if (layer?.type !== 'confirm' || busy) return
    const { records, action } = layer
    warn('')
    setBusy(true)
    try {
      if (action === 'delete' && records.length === 1)
        await request(
          root + '/' + records[0].id + '?revision=' + records[0].revision,
          undefined,
          undefined,
          'DELETE',
        )
      else
        await request(root + '/batch', {
          action,
          items: records.map(({ id, revision }) => ({ id, revision })),
        })
      done(
        action === 'delete'
          ? '已移入回收站，可随时还原'
          : action === 'restore'
            ? '已还原为草稿'
            : '已' + actions[action] + ' ' + records.length + ' 条内容',
      )
    } catch (err) {
      warn((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function confirm(records: Row[], action: Action) {
    warn('')
    if (action === 'offline' && records.length === 1 && records[0].references)
      open({ type: 'references', source: records[0] })
    else open({ type: 'confirm', records, action })
  }
  const count = (s: State | '') =>
    s
      ? data?.counts[s] || 0
      : ['published', 'offline', 'draft'].reduce((n, key) => n + (data?.counts[key as State] || 0), 0)
  const groupLabel = {
    exercise: '全部分类',
    routine: '全部侧重',
    direction: '全部类型',
    banner: '展示范围',
    article: '全部分类',
    prompt: '展示范围',
  }[kind]
  const Icon = meta.icon
  return (
    <>
      <div className="heading">
        <div>
          <h1>{meta.name}</h1>
          <p>{meta.hint}</p>
        </div>
        {admin ? (
          <button className="cms-primary" onClick={() => open({ type: 'new' })}>
            <Plus />
            新增{meta.noun}
          </button>
        ) : (
          <span className="env">只读运营</span>
        )}
      </div>
      <section className="panel cms-panel">
        <div className="cms-tabs">
          {tabs.map((key) => (
            <button key={key} aria-pressed={key === tab} onClick={() => switchTab(key)}>
              {key === 'deleted' && <Trash2 />}
              {key ? states[key] : '全部'}
              <span>{data ? count(key) : '…'}</span>
            </button>
          ))}
        </div>
        <div className="filters">
          <form
            className="search"
            onSubmit={(e) => {
              e.preventDefault()
              find(input.trim())
              resetPage()
            }}
          >
            <Search />
            <input
              aria-label="搜索内容"
              value={input}
              onChange={(e) => write(e.target.value)}
              maxLength={100}
              placeholder={kind === 'exercise' ? '搜索动作、肌群或器械' : '搜索' + meta.noun + '名称'}
            />
            <button>查询</button>
          </form>
          <select
            aria-label={groupLabel}
            value={group}
            onChange={(e) => {
              filter(e.target.value)
              resetPage()
            }}
          >
            <option value="">{groupLabel}</option>
            {(data?.groups || []).map((g) => (
              <option key={g} value={g}>
                {label(g)}
              </option>
            ))}
          </select>
          <button onClick={clear}>重置</button>
          <small className="cms-sort-note">按排序值从小到大</small>
        </div>
        {!!selection.length && (
          <div className="bulk">
            已选 {selection.length} 条
            {available.length ? (
              available.map((a) => (
                <button key={a} onClick={() => confirm(selection, a)}>
                  批量{actions[a]}
                </button>
              ))
            ) : (
              <small>请选择状态一致的内容</small>
            )}
            <button onClick={() => select([])}>清空选择</button>
          </div>
        )}
        {!data ? (
          <Loading error={report.error} reload={report.refetch} />
        ) : (
          <>
            {report.error && <p className="cms-alert">未能获取最新数据，请刷新后重试。</p>}
            {rows.length ? (
              <div className="scrolltable">
                <table className="cms-table">
                  <thead>
                    <tr>
                      {admin && (
                        <th>
                          <input
                            type="checkbox"
                            aria-label="全选本页"
                            checked={all}
                            onChange={() => select(all ? [] : rows)}
                          />
                        </th>
                      )}
                      <th>{meta.noun}信息</th>
                      <th>{kind === 'exercise' ? '素材与引用' : '内容概况'}</th>
                      <th>排序</th>
                      <th>状态</th>
                      <th>最后更新</th>
                      <th>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => {
                      const active = selection.some((v) => v.id === r.id)
                      const cover =
                        kind === 'exercise'
                          ? list(r.payload, 'frames').at(-1)
                          : text(r.payload, 'cover')
                      return (
                        <tr key={r.id} className={active ? 'picked' : ''}>
                          {admin && (
                            <td>
                              <input
                                type="checkbox"
                                aria-label={'选择' + r.title}
                                checked={active}
                                onChange={() =>
                                  select(
                                    active ? selection.filter((x) => x.id !== r.id) : [...selection, r],
                                  )
                                }
                              />
                            </td>
                          )}
                          <td>
                            <button
                              className="cms-info"
                              onClick={() => open({ type: 'preview', source: r })}
                            >
                              {cover ? (
                                <img src={media(cover)} alt="" />
                              ) : (
                                <span className="cms-thumb">
                                  {kind === 'exercise' ? <ImageOff /> : <Icon />}
                                </span>
                              )}
                              <span>
                                <b>{r.title}</b>
                                <small>{summary(kind, r.payload)}</small>
                              </span>
                            </button>
                          </td>
                          <td>
                            <Properties
                              item={r}
                              inspect={() => open({ type: 'references', source: r })}
                            />
                          </td>
                          <td>{r.rank}</td>
                          <td>
                            <span className={'pill-state ' + r.state}>{states[r.state]}</span>
                          </td>
                          <td>
                            <div className="cms-updated">
                              <span>{stamp(r.updated_at).slice(5)}</span>
                              <small>
                                {r.editor || '系统'} · V{r.revision}
                              </small>
                            </div>
                          </td>
                          <td>
                            <div className="cms-actions">
                              {admin && r.state !== 'deleted' && (
                                <button onClick={() => open({ type: 'edit', source: r })}>编辑</button>
                              )}
                              {admin &&
                                transitions[r.state].map((a) => (
                                  <button
                                    key={a}
                                    className={a === 'delete' ? 'danger' : ''}
                                    onClick={() => confirm([r], a)}
                                  >
                                    {actions[a]}
                                  </button>
                                ))}
                              <button onClick={() => open({ type: 'preview', source: r })}>预览</button>
                              <button
                                title="版本记录"
                                aria-label={'版本记录 ' + r.title}
                                onClick={() => open({ type: 'history', source: r })}
                              >
                                <History />
                              </button>
                              {admin && r.state !== 'deleted' && (
                                <button
                                  title="复制为草稿"
                                  aria-label={'复制 ' + r.title}
                                  onClick={() => open({ type: 'copy', source: r })}
                                >
                                  <Copy />
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="cms-empty">
                <Icon />
                <b>
                  {q || group
                    ? '没有匹配的内容'
                    : tab === 'deleted'
                      ? '回收站为空'
                      : '此状态下暂无内容'}
                </b>
                {(q || group) && (
                  <button className="text-link" onClick={clear}>
                    清除筛选
                  </button>
                )}
              </div>
            )}
            <Pages {...data} change={resetPage} />
          </>
        )}
      </section>
      {kind === 'exercise' && (
        <div className="cms-foot">
          上架动作可被动作库、助手和新计划使用。新增动作需编入已上架模板后才会进入训练计划。
          <a href="/content/routine">
            管理模板 <ArrowUpRight size={14} />
          </a>
        </div>
      )}
      {notice && (
        <div className="cms-toast" role="status">
          <CheckCircle2 size={17} />
          {notice}
        </div>
      )}
      {layer && (layer.type === 'edit' || layer.type === 'copy' || layer.type === 'new') && (
        <Editor
          kind={kind}
          options={options}
          source={layer.source}
          copy={layer.type === 'copy'}
          close={close}
          complete={done}
        />
      )}
      {layer?.type === 'preview' && (
        <Drawer title={meta.noun + '预览'} close={close}>
          <div className="cms-history">
            <div className="spread">
              <span>
                内容 #{layer.source.id} · V{layer.source.revision}
              </span>
              <span className={'pill-state ' + layer.source.state}>{states[layer.source.state]}</span>
            </div>
            <Preview kind={kind} draft={layer.source} options={options} />
            {layer.source.warnings?.map((w) => (
              <p key={w} className="cms-alert">
                {w}
              </p>
            ))}
            {admin && layer.source.state !== 'deleted' && (
              <button
                className="cms-primary"
                onClick={() => open({ type: 'edit', source: layer.source })}
              >
                编辑{meta.noun}
              </button>
            )}
          </div>
        </Drawer>
      )}
      {layer?.type === 'references' && (
        <References
          row={layer.source}
          admin={admin}
          close={close}
          done={done}
          withdraw={() => open({ type: 'confirm', action: 'offline', records: [layer.source] })}
        />
      )}
      {layer?.type === 'history' && (
        <VersionList source={layer.source} close={close} admin={admin} options={options} done={done} />
      )}
      {layer?.type === 'confirm' && (
        <Drawer title={'确认' + actions[layer.action]} close={close}>
          <div className="cms-confirm">
            <div className={'confirm-icon ' + layer.action}>
              {layer.action === 'delete' ? <Trash2 /> : <Icon />}
            </div>
            <h2>
              将{actions[layer.action]} {layer.records.length} 条{meta.noun}
            </h2>
            <p>
              {
                {
                  publish: '上架后，符合条件的用户将看到新内容。',
                  offline: '下架后停止对外展示，已确认的计划和历史版本保留。',
                  delete: '移入回收站后可还原为草稿，历史记录不会丢失。',
                  restore: '还原到草稿后需要重新上架才会展示。',
                }[layer.action]
              }
            </p>
            <div className="confirm-list">
              {layer.records.map((r) => (
                <div key={r.id}>
                  <strong>{r.title}</strong>
                  <small>
                    #{r.id} · V{r.revision}
                  </small>
                  {layer.action === 'offline' && !!r.references && (
                    <p className="cms-warn">
                      影响 {r.references} 套在架模板。新计划会跳过该动作，必要环节缺失时改排恢复记录。
                    </p>
                  )}
                </div>
              ))}
            </div>
            {error && (
              <div role="alert" className="cms-alert">
                {error}
              </div>
            )}
            <div className="spread">
              <button onClick={close} disabled={busy}>
                取消
              </button>
              <button disabled={busy} className={'cms-primary ' + layer.action} onClick={apply}>
                {busy ? '提交中…' : '确认' + actions[layer.action]}
              </button>
            </div>
          </div>
        </Drawer>
      )}
    </>
  )
}
