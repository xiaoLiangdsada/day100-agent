import { useState } from 'react'
import { LessonVideo } from './LessonVideo'
import { Dumbbell, CircleCheck, PlayCircle, Search } from 'lucide-react'
import { useData } from '../api'
import { Empty, Modal, taskLabels } from '../shared'
import type { Exercise, ProgressRow } from '../types'

export function useCatalog(enabled = true) {
  return useData<Exercise[]>('/exercises', enabled)
}

// A workout always opens the exact published guide used at approval time.
export function useExercise(row?: ProgressRow | null) {
  const { data: all, error } = useCatalog(!!row?.exercise_id)
  const current = all?.find(
    (e) => e.id === row?.exercise_id && e.version === (row?.exercise_revision || 1),
  )
  const old = useData<Exercise>(
    '/tasks/' + row?.task_id + '/exercises/' + row?.exercise_id,
    !!row?.exercise_id && !!(all || error) && !current,
  )
  return { data: current || old.data, error: current ? null : old.error }
}

export function useTutorial() {
  const [selected, show] = useState<string | ProgressRow>('')
  const { data: all, error } = useCatalog(typeof selected === 'string' && !!selected)
  const old = useExercise(typeof selected === 'string' ? null : selected)
  const detail = typeof selected === 'string' ? all?.find((ex) => ex.id === selected) : old.data
  const failed = typeof selected === 'string' ? error || !!all : old.error
  const dialog = selected ? (
    detail ? (
      <Guide ex={detail} close={() => show('')} />
    ) : (
      <Modal title="动作教程" close={() => show('')}>
        <p>{failed ? '该教程暂时不可用' : '正在读取…'}</p>
      </Modal>
    )
  ) : null
  return { show, dialog }
}

export function Frames({ ex }: { ex: Exercise }) {
  if (!ex.frames.length) return null
  return (
    <div className="fit-frames">
      {ex.frames.map((src, i) => (
        <figure key={src}>
          <img src={src} alt={ex.name + ' 分解图 ' + (i + 1)} />
          <figcaption>
            {ex.frames.length === 1
              ? '保持'
              : i === 0
                ? '起始'
                : i === ex.frames.length - 1
                  ? '结束'
                  : '过渡'}
          </figcaption>
        </figure>
      ))}
    </div>
  )
}

export function Guidance({ ex }: { ex: Exercise }) {
  return (
    <div className="stack compact">
      {ex.clip && <LessonVideo clip={ex.clip} title={ex.name} />}
      <Frames ex={ex} />
      <div className="row wrap">
        <small>
          {ex.group} · {ex.muscle} · {ex.gear}
        </small>
        {ex.frames.length > 0 && (
          <small>
            {ex.frames.every((src) => src.startsWith('/movements/')) ? 'AI 生成示意图' : '动作图解'}
            ，仅供参考
          </small>
        )}
      </div>
      {ex.steps.map((step, i) => (
        <div className="fit-cue" key={step}>
          <i>{i + 1}</i>
          {step}
        </div>
      ))}
      <p className="fit-caution">{ex.caution}。如感到疼痛或不适，请立即停止。</p>
    </div>
  )
}
export function Guide({ ex, close }: { ex: Exercise; close: () => void }) {
  return (
    <Modal title={ex.name} close={close}>
      <Guidance ex={ex} />
      {ex.english && <small>{ex.english}</small>}
      {ex.frames.some((src) => src.startsWith('/movements/')) && (
        <small>分解图来自 Open Exercise Illustrations（CC0），仅供参考。</small>
      )}
    </Modal>
  )
}

export function Library() {
  const { data: all = [], error, isLoading } = useCatalog()
  const [search, write] = useState(''),
    [group, choose] = useState('全部'),
    [gear, setGear] = useState('全部'),
    [selected, show] = useState('')
  const ex = all.find((item) => item.id === selected)
  const matches = all.filter(
    (e) =>
      (group === '全部' || e.group === group) &&
      (gear === '全部' || e.gear === gear) &&
      [e.name, e.english, e.gear, e.muscle, e.group]
        .join(' ')
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  )
  if (isLoading || error) return <Empty>{error?.message || '正在读取动作库…'}</Empty>
  return (
    <section className="stack">
      <div className="panel stack compact">
        <div className="fit-search">
          <label>
            <Search size={17} />
            <input
              aria-label="搜索动作"
              placeholder="搜索动作、肌群或器械"
              type="search"
              value={search}
              onChange={(e) => write(e.target.value)}
            />
          </label>
          <select aria-label="筛选器械" value={gear} onChange={(e) => setGear(e.target.value)}>
            <option value="全部">全部器械</option>
            {[...new Set(all.map((e) => e.gear))].map((g) => (
              <option key={g}>{g}</option>
            ))}
          </select>
        </div>
        <div className="fit-filter">
          {['全部', ...new Set(all.map((e) => e.group))].map((v) => (
            <button className="chip" key={v} aria-pressed={v === group} onClick={() => choose(v)}>
              {v}
            </button>
          ))}
        </div>
      </div>
      <div className="row wrap">
        <h2>{matches.length} 个动作</h2>
        <small>点击查看动作要点与教程</small>
      </div>
      <div className="fit-library">
        {matches.map((e) => (
          <button onClick={() => show(e.id)} key={e.id}>
            <div>
              {e.frames.length ? (
                <img loading="lazy" src={e.frames.at(-1)} alt="" />
              ) : (
                <div className="no-photo">
                  <Dumbbell size={35} />
                </div>
              )}
              <span>{e.group}</span>
              {e.clip && <PlayCircle size={20} />}
            </div>
            <h3>{e.name}</h3>
            <p>
              {e.gear} · {e.muscle}
            </p>
          </button>
        ))}
      </div>
      {!matches.length && (
        <Empty>
          没有符合条件的动作。
          <button
            className="link"
            onClick={() => {
              choose('全部')
              setGear('全部')
              write('')
            }}
          >
            重置筛选
          </button>
        </Empty>
      )}
      {ex && <Guide ex={ex} close={() => show('')} />}
    </section>
  )
}

export function ProgressTable({
  rows,
  next,
  onGuide,
}: {
  rows: ProgressRow[]
  next?: ProgressRow | null
  onGuide?: (row: ProgressRow) => void
}) {
  const fitness = rows.some((r) => r.exercise_id)
  if (!rows.length) return null
  return (
    <div className="fit-table">
      <table aria-label={fitness ? '训练进度' : '行动进度'}>
        <thead>
          <tr>
            <th>{fitness ? '动作' : '行动'}</th>
            <th>{fitness ? '目标' : '预计'}</th>
            <th>{fitness ? '实记' : '用时'}</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const current = next?.task_id === r.task_id && next.exercise_id === r.exercise_id
            return (
              <tr key={i} className={current ? 'is-next' : ''}>
                <td>
                  {r.exercise_id && onGuide ? (
                    <button title="查看动作教程" onClick={() => onGuide(r)}>
                      {r.name}
                    </button>
                  ) : (
                    r.name
                  )}
                  {r.exercise_id && (
                    <small>
                      {r.group} · {r.done}/{r.sets} 组
                    </small>
                  )}
                </td>
                <td>{r.exercise_id ? r.sets + ' × ' + r.target + r.unit : r.minutes + ' 分'}</td>
                <td>
                  {r.exercise_id
                    ? r.records?.length
                      ? r.records.map((rec) => (
                          <span className="fit-value" key={rec.id}>
                            {rec.value}
                            {r.unit}
                            {rec.kg ? ' · ' + rec.kg + ' kg' : ''}
                            <small>{rec.effort}</small>
                          </span>
                        ))
                      : '—'
                    : (r.actual || 0) + ' 分'}
                </td>
                <td>
                  {r.status === 'COMPLETED' ? (
                    <span className="fit-complete">
                      <CircleCheck size={14} />
                      完成
                    </span>
                  ) : current ? (
                    '下一项'
                  ) : (
                    taskLabels[r.status]
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
