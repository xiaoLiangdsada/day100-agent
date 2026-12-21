import { useState, type FormEvent } from 'react'
import {
  ArrowDown,
  ArrowUp,
  CirclePlus,
  Eye,
  ImagePlus,
  PencilLine,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { request } from './api'
import { Drawer } from './Reports'
import {
  audiences,
  destinations,
  empty,
  icons,
  kinds,
  list,
  media,
  summary,
  text,
  titleLabel,
  type Draft,
  type Kind,
  type Options,
  type Row,
  type Value,
} from './content'

export function Preview({ kind, draft, options }: { kind: Kind; draft: Draft; options: Options }) {
  const p = draft.payload
  const images = kind === 'exercise' ? list(p, 'frames') : [text(p, 'cover')].filter(Boolean)
  const ids = [...list(p, 'warmups'), ...list(p, 'moves'), text(p, 'cooldown')]
  return (
    <div className="cms-preview">
      <div className="cms-kicker">APP 预览</div>
      <h2>{draft.title || '未命名' + kinds[kind].noun}</h2>
      <p>{summary(kind, p)}</p>
      {!!images.length && (
        <div className="preview-images">
          {images.map((src) => (
            <img key={src} src={media(src)} alt={draft.title} />
          ))}
        </div>
      )}
      {kind === 'exercise' && (
        <>
          <p>
            {text(p, 'english')} · 按{text(p, 'unit')}记录 ·{' '}
            {p.standing ? '站姿可用' : '不限姿势时可用'}
          </p>
          {list(p, 'steps').map((step, i) => (
            <div key={i} className="preview-step">
              <b>{i + 1}</b>
              <span>{step}</span>
            </div>
          ))}
          <div className="cms-tip">{text(p, 'caution')}</div>
        </>
      )}
      {kind === 'routine' &&
        ids.map((key, i) => {
          const found = options.exercises.find((v) => v.key === key)
          return (
            <div key={i} className="preview-step">
              <b>{i + 1}</b>
              <span>
                {i < 2 ? '热身' : i === ids.length - 1 ? '放松' : '主训练'} ·{' '}
                {found?.title || '未选择或已删除'}
              </span>
              {found?.state !== 'published' && <em>不可用</em>}
            </div>
          )
        })}
      {kind === 'direction' && (
        <>
          <strong>{text(p, 'example') || '由用户填写标题'}</strong>
          <p>{text(p, 'outcome')}</p>
          <p>{p.minutes ? text(p, 'minutes') + ' 分钟 / 天' : '使用个人时间设置'}</p>
        </>
      )}
      {(kind === 'article' || kind === 'banner') && (
        <div className="article-body">{text(p, 'body')}</div>
      )}
      {kind === 'banner' && (
        <small>
          {p.start || '即日起'} 至 {p.end || '长期有效'}
        </small>
      )}
      {['video', 'demo', 'url', 'link'].map((k, i) => {
        const address = text(p, k)
        if (!address) return null
        const safe = options.hosts.some((host) => address.startsWith('https://' + host + '/'))
        return safe ? (
          <a className="text-link" key={k} href={address} rel="noopener noreferrer" target="_blank">
            {[text(p, 'video_title') || '视频教程', '单项示范', '图文参考', '相关教程'][i]} ↗
          </a>
        ) : (
          <small key={k}>{address}</small>
        )
      })}
    </div>
  )
}

type EditorProps = {
  kind: Kind
  options: Options
  source?: Row
  copy?: boolean
  close: () => void
  complete: (message: string) => void
}

export function Editor({ kind, options, source, copy, close, complete }: EditorProps) {
  const edit = !!source && !copy
  const live = edit && source.state === 'published'
  const [title, setTitle] = useState(source ? source.title + (copy ? ' 副本' : '') : '')
  const [rank, setRank] = useState(String(source?.rank ?? 100))
  const [p, update] = useState(source?.payload || empty[kind])
  const [busy, work] = useState(false)
  const [error, warn] = useState('')
  const [preview, toggle] = useState(false)
  const [sending, uploading] = useState(false)
  const revision = edit ? source.revision : 0
  const draft = { title, rank: Number(rank), revision, payload: p }
  const set = (key: string, value: Value) => update((prev) => ({ ...prev, [key]: value }))
  const input = (
    k: string,
    label: string,
    required = false,
    placeholder = '',
    max = 80,
    choices?: string[],
  ) => (
    <label>
      {label}
      <input
        type="text"
        list={choices ? 'values-' + k : undefined}
        value={text(p, k)}
        required={required}
        maxLength={max}
        placeholder={placeholder}
        onChange={(e) => set(k, e.target.value)}
      />
      {choices && (
        <datalist id={'values-' + k}>
          {[...new Set(choices)].map((v) => (
            <option key={v} value={v} />
          ))}
        </datalist>
      )}
    </label>
  )
  const select = (k: string, label: string, choices: string[] | Record<string, string>) => (
    <label>
      {label}
      <select value={text(p, k)} onChange={(e) => set(k, e.target.value)}>
        {Object.entries(
          Array.isArray(choices) ? Object.fromEntries(choices.map((c) => [c, c])) : choices,
        ).map(([value, name]) => (
          <option key={value} value={value}>
            {name}
          </option>
        ))}
      </select>
    </label>
  )
  const area = (k: string, label: string, rows: number, max: number) => (
    <label>
      {label}
      <textarea
        value={text(p, k)}
        rows={rows}
        required
        maxLength={max}
        onChange={(e) => set(k, e.target.value)}
      />
    </label>
  )
  const flag = (k: string, label: string) => (
    <label className="cms-check">
      <input type="checkbox" checked={!!p[k]} onChange={(e) => set(k, e.target.checked)} />
      {label}
    </label>
  )
  const part = (k: string, values: string[], i: number, value: string) =>
    set(
      k,
      values.map((v, index) => (i === index ? value : v)),
    )
  function move(k: string, i: number, to: number) {
    const values = [...list(p, k)]
    const [item] = values.splice(i, 1)
    if (to >= 0) values.splice(to, 0, item)
    set(k, values)
  }
  function controls(k: string, i: number, remove = true) {
    const size = list(p, k).length
    return (
      <>
        <button
          type="button"
          aria-label={'上移第' + (i + 1) + '项'}
          disabled={i === 0}
          onClick={() => move(k, i, i - 1)}
        >
          <ArrowUp />
        </button>
        <button
          type="button"
          aria-label={'下移第' + (i + 1) + '项'}
          disabled={i === size - 1}
          onClick={() => move(k, i, i + 1)}
        >
          <ArrowDown />
        </button>
        {remove && (
          <button
            type="button"
            className="danger"
            aria-label={'移除第' + (i + 1) + '项'}
            onClick={() => move(k, i, -1)}
          >
            <Trash2 />
          </button>
        )}
      </>
    )
  }
  const frames = kind === 'exercise' ? list(p, 'frames') : [text(p, 'cover')].filter(Boolean)
  async function upload(file: File) {
    if (file.size > 2097152) {
      warn('单张图片不能超过 2 MB')
      return
    }
    uploading(true)
    warn('')
    try {
      const result = await request<{ path: string }>('media', file)
      if (kind === 'exercise') set('frames', [...frames, result.path])
      else set('cover', result.path)
    } catch (err) {
      warn((err as Error).message)
    } finally {
      uploading(false)
    }
  }
  function pictures() {
    return (
      <fieldset className="media-picker">
        <legend>{kind === 'exercise' ? '动作分解图' : '封面图'}</legend>
        <p>支持 JPG、PNG、WebP，每张不超过 2 MB。请使用有权发布的素材。</p>
        {frames.map((path, i) => (
          <div key={path} className="input-row">
            <img src={media(path)} alt={'预览图' + (i + 1)} />
            <span>
              {i + 1} / {frames.length}
            </span>
            {kind === 'exercise' ? (
              controls('frames', i)
            ) : (
              <button type="button" onClick={() => set('cover', '')}>
                移除
              </button>
            )}
          </div>
        ))}
        <div className="input-row">
          {frames.length < (kind === 'exercise' ? 5 : 1) && (
            <label className="cms-upload">
              <ImagePlus />
              {sending ? '上传中…' : '上传图片'}
              <input
                type="file"
                aria-label="上传图片"
                disabled={sending}
                accept="image/png,image/webp,image/jpeg"
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ''
                  if (file) void upload(file)
                }}
              />
            </label>
          )}
          {kind === 'exercise' && (
            <select
              aria-label="复用已有图解"
              value=""
              onChange={(e) => {
                const item = options.exercises.find((x) => x.key === e.target.value)
                if (item) set('frames', item.frames)
              }}
            >
              <option value="">复用已有整组图解</option>
              {options.exercises
                .filter((x) => x.frames.length)
                .map((x) => (
                  <option key={x.key} value={x.key}>
                    {x.title}
                  </option>
                ))}
            </select>
          )}
        </div>
      </fieldset>
    )
  }
  function routineSelect(pos: 'warmups' | 'moves' | 'cooldown', i: number) {
    const values = list(p, pos)
    const current = pos === 'cooldown' ? text(p, pos) : values[i]
    const optionsForSlot = options.exercises.filter(
      (x) =>
        x.key === current ||
        (x.state === 'published' &&
          [p.gear, '墙面', '徒手'].includes(x.gear) &&
          (!p.standing_only || x.standing) &&
          (pos === 'moves'
            ? !['热身', '拉伸'].includes(x.group)
            : x.unit === '秒' && x.group === (pos === 'warmups' ? '热身' : '拉伸'))),
    )
    return (
      <div key={i} className="input-row">
        <select
          required
          aria-label={{ warmups: '热身', moves: '主训练', cooldown: '放松' }[pos] + (i + 1)}
          value={current}
          onChange={(e) =>
            pos === 'cooldown' ? set(pos, e.target.value) : part(pos, values, i, e.target.value)
          }
        >
          <option value="">请选择动作</option>
          {current && !optionsForSlot.some((x) => x.key === current) && (
            <option value={current}>原动作已删除，请重新选取</option>
          )}
          {optionsForSlot.map((x) => (
            <option key={x.key} value={x.key}>
              {x.title} · {x.gear}
              {x.state !== 'published' ? '（未上架）' : ''}
            </option>
          ))}
        </select>
        {pos !== 'cooldown' && controls(pos, i, pos === 'moves' && values.length > 1)}
      </div>
    )
  }
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy || sending) return
    work(true)
    warn('')
    try {
      await request(
        'content/' + kind + (edit ? '/' + source.id : ''),
        draft,
        undefined,
        edit ? 'PUT' : 'POST',
      )
      complete(
        live ? '内容已更新，App 将同步新版本' : edit ? '修改已保存' : '已保存为草稿，可在草稿中上架',
      )
    } catch (err) {
      warn((err as Error).message)
    } finally {
      work(false)
    }
  }
  const links = <p className="cms-note">仅支持 HTTPS 链接，站点包括 {options.hosts.join('、')}。</p>
  return (
    <Drawer
      title={(edit ? '编辑' : copy ? '复制' : '新增') + kinds[kind].noun}
      close={() => {
        if (!busy && !sending) close()
      }}
    >
      <form className="cms-form" onSubmit={submit}>
        <div hidden={preview}>
          <fieldset disabled={busy || sending}>
            <div className="cms-formrow title-rank">
              <label>
                {titleLabel[kind]}
                <input
                  autoFocus
                  required
                  maxLength={80}
                  value={title}
                  placeholder={'请输入' + titleLabel[kind]}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <label>
                排序值
                <input
                  type="number"
                  required
                  min={0}
                  max={9999}
                  value={rank}
                  onChange={(e) => setRank(e.target.value)}
                />
              </label>
            </div>
            <small>
              排序值越小越靠前。
              {live ? '当前已上架，保存后 App 会同步更新。' : '新建及复制的内容先存为草稿。'}
            </small>
            {kind === 'exercise' && (
              <>
                {input('english', '英文名', false, '可选', 100)}
                <div className="cms-formrow">
                  {input(
                    'group',
                    '动作分类',
                    true,
                    '可选择或新建',
                    80,
                    options.exercises.map((v) => v.group),
                  )}
                  {input('muscle', '目标肌群', true)}
                </div>
                <div className="cms-formrow">
                  {input(
                    'gear',
                    '器械',
                    true,
                    '可选择或新建',
                    80,
                    options.exercises.map((v) => v.gear),
                  )}
                  {select('unit', '计量单位', ['次', '秒'])}
                </div>
                {flag('standing', '适用于只做站姿动作的用户')}
                <fieldset>
                  <legend>动作步骤</legend>
                  {list(p, 'steps').map((v, i) => (
                    <div className="input-row" key={i}>
                      <input
                        required
                        maxLength={240}
                        aria-label={'步骤' + (i + 1)}
                        placeholder={'步骤 ' + (i + 1)}
                        value={v}
                        onChange={(e) => part('steps', list(p, 'steps'), i, e.target.value)}
                      />
                      {controls('steps', i, list(p, 'steps').length > 1)}
                    </div>
                  ))}
                  {list(p, 'steps').length < 8 && (
                    <button
                      type="button"
                      className="text-link"
                      onClick={() => set('steps', [...list(p, 'steps'), ''])}
                    >
                      <CirclePlus />
                      添加步骤
                    </button>
                  )}
                </fieldset>
                {area('caution', '注意事项', 2, 240)}
                {pictures()}
                <fieldset>
                  <legend>应用内视频与资料</legend>
                  {select('clip', '应用内视频', {
                    '': '自动匹配原动作',
                    none: '仅展示图文',
                    ...options.clips,
                  })}
                  <p className="cms-note">
                    自动匹配仅适用于动作、器械和要点一致的内置内容。以下外部链接只供后台参考。
                  </p>
                  {input('video', '视频地址', false, 'https://', 600)}
                  {input('video_title', '视频标题')}
                  {input('demo', '单项示范地址', false, '可选', 600)}
                  {input('url', '图文参考地址', false, '可选', 600)}
                  {links}
                </fieldset>
              </>
            )}
            {kind === 'routine' && (
              <>
                <div className="cms-formrow">
                  {select('focus', '训练侧重', ['全身均衡', '上肢', '下肢', '核心'])}
                  {select('gear', '可用器械', ['徒手', '长弹力带', '哑铃'])}
                </div>
                {select('variant', '轮换顺序', { A: 'A · 首次训练', B: 'B · 交替训练' })}
                {flag('standing_only', '只安排站姿动作')}
                <p>模板依次安排热身、主训练、放松。系统根据可用时间和近期体感确定练习量。</p>
                <fieldset>
                  <legend>热身 · 按秒记录</legend>
                  {routineSelect('warmups', 0)}
                  {routineSelect('warmups', 1)}
                </fieldset>
                <fieldset>
                  <legend>主训练 · 最多四项</legend>
                  {list(p, 'moves').map((_, i) => routineSelect('moves', i))}
                  {list(p, 'moves').length < 4 && (
                    <button
                      type="button"
                      className="text-link"
                      onClick={() => set('moves', [...list(p, 'moves'), ''])}
                    >
                      <CirclePlus />
                      添加动作
                    </button>
                  )}
                </fieldset>
                <fieldset>
                  <legend>放松 · 按秒记录</legend>
                  {routineSelect('cooldown', 0)}
                </fieldset>
              </>
            )}
            {kind === 'direction' && (
              <>
                {select('icon', '方向类型', icons)}
                <p>健身训练类型会继续收集器械、频次、姿势等偏好。</p>
                {area('summary', '选项说明', 2, 240)}
                {input('example', '默认目标标题', false, '留空由用户填写', 150)}
                {input('outcome', '默认预期成果', false, '可选', 500)}
                <label>
                  每日分钟数
                  <input
                    type="number"
                    min={5}
                    max={720}
                    placeholder="默认采用个人设置"
                    value={text(p, 'minutes')}
                    onChange={(e) => set('minutes', e.target.value ? Number(e.target.value) : null)}
                  />
                </label>
              </>
            )}
            {(kind === 'prompt' || kind === 'banner') && select('scope', '展示范围', audiences)}
            {kind === 'article' && (
              <>
                {input('category', '文章分类', true)}
                {select('lesson', '任务配套微课', { '': '无视频', ...options.lessons })}
                {area('body', '教程正文', 10, 6000)}
                {pictures()}
                {input('link', '相关教程链接', false, '可选', 600)}
                {links}
              </>
            )}
            {kind === 'banner' && (
              <>
                {area('body', '公告正文', 3, 240)}
                {select('target', '点击跳转', destinations)}
                <div className="cms-formrow">
                  {['start', 'end'].map((k) => (
                    <label key={k}>
                      {k === 'start' ? '开始日期' : '结束日期'}
                      <input
                        type="date"
                        value={text(p, k)}
                        onChange={(e) => set(k, e.target.value || null)}
                      />
                    </label>
                  ))}
                </div>
                <p>日期留空不限制，按 App 用户的本地日期生效。</p>
                {pictures()}
              </>
            )}
          </fieldset>
        </div>
        {preview && <Preview kind={kind} draft={draft} options={options} />}
        <div className="cms-bar">
          {error && (
            <div role="alert" className="cms-alert">
              {error}
            </div>
          )}
          <div className="spread">
            <button type="button" onClick={() => toggle(!preview)}>
              {preview ? (
                <>
                  <PencilLine />
                  返回编辑
                </>
              ) : (
                <>
                  <Eye />
                  预览
                </>
              )}
            </button>
            <div className="line">
              <button type="button" disabled={busy || sending} onClick={close}>
                取消
              </button>
              {!preview && (
                <button className="cms-primary" disabled={busy || sending}>
                  <UploadCloud />
                  {busy ? '保存中…' : live ? '保存并更新 App' : edit ? '保存修改' : '保存草稿'}
                </button>
              )}
            </div>
          </div>
        </div>
      </form>
    </Drawer>
  )
}
