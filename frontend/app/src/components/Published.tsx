import { LessonVideo } from './LessonVideo'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { BookOpen, ChevronRight, Megaphone, X } from 'lucide-react'
import { useData } from '../api'
import { Modal, Empty } from '../shared'

type Scope = 'fitness' | 'general' | 'all'
export type Direction = {
  id: number
  title: string
  summary: string
  icon: 'code' | 'book' | 'write' | 'flag' | 'fitness'
  example: string
  outcome: string
  minutes: number | null
}
interface Notice {
  id: number
  revision: number
  title: string
  body: string
  scope: Scope
  target: string
  cover: string
}
interface Article {
  lesson?: string
  id: number
  revision: number
  title: string
  category: string
  cover: string
}
interface Feed {
  banner: Notice[]
  article: Article[]
  direction: Direction[]
  prompt: { title: string; scope: Scope }[]
}
export function useFeed() {
  return useData<Feed>('/content')
}
export const audience = (scope: Scope, fitness: boolean) =>
  scope === 'all' || scope === (fitness ? 'fitness' : 'general')

export function Bulletin({ fitness }: { fitness: boolean }) {
  const { data } = useFeed()
  const [hidden, hide] = useState<string[]>([])
  const notices =
    data?.banner.filter(
      (n) => audience(n.scope, fitness) && !hidden.includes(n.id + '-' + n.revision),
    ) || []
  const notice = notices[0]
  if (!notice) return null
  const core = (
    <>
      {notice.cover ? (
        <img src={notice.cover} alt="" />
      ) : (
        <span className="notice-icon">
          <Megaphone size={18} />
        </span>
      )}
      <div>
        <strong>{notice.title}</strong>
        <p>{notice.body}</p>
      </div>
      {notice.target && <ChevronRight size={16} />}
    </>
  )
  return (
    <section className="news-strip" aria-label="首页公告">
      {notice.target ? <Link to={notice.target}>{core}</Link> : <div>{core}</div>}
      <button
        aria-label="收起公告"
        onClick={() => hide([...hidden, notice.id + '-' + notice.revision])}
      >
        <X size={16} />
      </button>
    </section>
  )
}

function Reading({ entry, close }: { entry: Article; close: () => void }) {
  const { data, error } = useData<Article & { body: string; link: string }>(
    '/content/articles/' + entry.id + '?v=' + entry.revision,
  )
  return (
    <Modal title={entry.title} close={close}>
      {error ? (
        <p role="alert">{error.message}</p>
      ) : !data ? (
        <p>正在打开教程…</p>
      ) : (
        <>
          {data.cover && <img src={data.cover} className="reading-cover" alt="" />}
          <small>{data.category}</small>
          {data.lesson && <LessonVideo clip={data.lesson} title={data.title} />}
          <div className="reading-text">{data.body}</div>
        </>
      )}
    </Modal>
  )
}

export function Learning() {
  const { data, error } = useFeed()
  const [selected, open] = useState(0)
  const [query, search] = useState('')
  const [category, setCategory] = useState('')
  const articles = data?.article || []
  const current = articles.find((a) => a.id === selected)
  const matches = articles.filter(
    (a) =>
      (!category || a.category === category) &&
      (a.title + ' ' + a.category).toLowerCase().includes(query.trim().toLowerCase()),
  )
  return (
    <div className="stack">
      <section className="panel stack compact">
        <h2>教程与常见问题</h2>
        <input
          type="search"
          placeholder="搜索教程标题或分类"
          aria-label="搜索教程"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <div className="fit-filter">
          {['', ...new Set(articles.map((a) => a.category))].map((c) => (
            <button
              key={c}
              className="chip"
              aria-pressed={category === c}
              onClick={() => setCategory(c)}
            >
              {c || '全部'}
            </button>
          ))}
        </div>
      </section>
      <div className="panel read-list">
        {matches.map((a) => (
          <button key={a.id} onClick={() => open(a.id)}>
            {a.cover ? (
              <img src={a.cover} alt="" />
            ) : (
              <span className="mark">
                <BookOpen size={19} />
              </span>
            )}
            <span>
              <small>{a.category}</small>
              <strong>{a.title}</strong>
            </span>
            <ChevronRight size={16} />
          </button>
        ))}
        {!matches.length && (
          <Empty>{error?.message || (!data ? '正在读取教程…' : '暂无匹配的教程')}</Empty>
        )}
      </div>
      {current && <Reading entry={current} close={() => open(0)} />}
    </div>
  )
}
