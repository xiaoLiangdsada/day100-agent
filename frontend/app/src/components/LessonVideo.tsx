import { useState } from 'react'
import { useData } from '../api'

export function LessonVideo({ clip, title }: { clip: string; title: string }) {
  const [failed, setFailed] = useState('')
  const { data } = useData<{ reviewed: Record<string, boolean>; illustrations: boolean }>(
    '/teaching-assets/availability',
  )
  if (!/^[a-z0-9-]+$/.test(clip) || !data) return null
  if (data.reviewed[clip] === false)
    return <small>连续动作演示待专业复核，可先查看图解与注意事项。</small>
  if (!(clip in data.reviewed) && !data.illustrations && !clip.startsWith('english-')) return null
  return failed === clip ? (
    <p role="alert" className="lesson-retry">
      视频暂时无法载入，可先查看下方步骤。{' '}
      <button type="button" className="link" onClick={() => setFailed('')}>
        重新加载
      </button>
    </p>
  ) : (
    <video
      key={clip}
      className="lesson-video"
      aria-label={title + ' · 教学视频'}
      controls
      playsInline
      preload="metadata"
      src={'/lessons/' + clip + '.mp4#t=0.1'}
      onError={() => setFailed(clip)}
      onPlay={(e) => {
        for (const el of document.querySelectorAll('video')) if (el !== e.currentTarget) el.pause()
      }}
    />
  )
}
