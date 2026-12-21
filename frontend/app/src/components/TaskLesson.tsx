import { Course } from './Course'
import { useState } from 'react'
import { PlayCircle } from 'lucide-react'
import { useData } from '../api'
import type { Brief, Lesson } from '../types'
import { useCatalog, useExercise } from './Movement'
import { useFeed } from './Published'
import { LessonVideo } from './LessonVideo'

export function TaskLesson({
  brief,
  task,
  requested,
  exercise,
  assistant = false,
}: {
  brief: Brief
  task?: number
  requested?: Lesson
  exercise?: string | null
  assistant?: boolean
}) {
  const [picked, choose] = useState('')
  const rows = brief.rows.filter((r) => (!task || r.task_id === task) && (r.exercise_id || r.lesson))
  const active = rows.find(
    (r) => r.task_id === brief.next?.task_id && r.exercise_id === brief.next.exercise_id,
  )
  const keyFor = (r: Brief['rows'][number]) => r.task_id + '-' + (r.exercise_id || '')
  const preferred = exercise ? rows.find((r) => r.exercise_id === exercise) : (active ?? rows[0])
  const selected = rows.find((r) => keyFor(r) === picked) || preferred
  const { data: version } = useExercise(selected?.exercise_id ? selected : null)
  const { data: list } = useCatalog(!!exercise && !selected)
  const move = version || list?.find((e) => e.id === exercise)
  const lesson = requested || selected?.lesson
  const { data: feed } = useFeed()
  const { data: materials } = useData<{ reviewed: Record<string, boolean> }>(
    '/teaching-assets/availability',
    !!move,
  )
  const item =
    lesson &&
    feed?.article.find(
      (a) => a.id === lesson.id && a.revision === lesson.revision && a.lesson === lesson.lesson,
    )
  const { data: detail } = useData<{ body: string }>(
    '/content/articles/' + item?.id + '?v=' + item?.revision,
    !!item,
  )
  if (!move && !item)
    return task && selected ? <Course task={task} exercise={selected.exercise_id || undefined} /> : null
  const clip = move?.clip || item?.lesson
  const title = move?.name || item?.title || ''
  return (
    <section className="task-lesson" aria-label="任务讲解">
      <div className="lesson-head">
        <PlayCircle size={19} />
        <span>{move ? '动作讲解' : '配套微课'}</span>
        {move && selected?.target && (
          <small>
            {selected.sets} 组 · 每组 {selected.target} {selected.unit}
          </small>
        )}
      </div>
      {!assistant && rows.length > 1 ? (
        <select
          aria-label="选择讲解任务"
          value={selected ? keyFor(selected) : ''}
          onChange={(e) => choose(e.target.value)}
        >
          {rows.map((r, i) => (
            <option key={keyFor(r)} value={keyFor(r)}>
              {i + 1}. {r.name}
              {r === active ? ' · 下一项' : ''}
            </option>
          ))}
        </select>
      ) : (
        <h3>{title}</h3>
      )}
      {!move && selected && !assistant && (
        <small>
          {selected.name} · {title}
        </small>
      )}
      {move && materials && !(move.clip && move.clip in materials.reviewed) ? (
        <small>本动作提供分解教学。专属合成需要完整动作演示素材。</small>
      ) : (
        <Course
          key={selected?.task_id + '-' + move?.id}
          task={selected?.task_id}
          exercise={move?.id}
          topic={title}
        />
      )}
      {clip && <LessonVideo clip={clip} title={title} />}
      {move ? (
        <>
          <ol>
            {move.steps.map((v, i) => (
              <li key={i}>{v}</li>
            ))}
          </ol>
          <p className="lesson-caution">注意 · {move.caution}</p>
        </>
      ) : (
        <>
          <p>{selected?.criteria || selected?.first || '跟读一遍，再暂停视频独立完成一次。'}</p>
          {detail && (
            <details>
              <summary>查看分步讲解与例句</summary>
              <div className="reading-text">{detail.body}</div>
            </details>
          )}
        </>
      )}
    </section>
  )
}
