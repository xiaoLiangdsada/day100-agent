import { useState } from 'react'
import { Link } from 'react-router-dom'
import { request, useReport, stamp } from './api'
import './teaching.css'
type Asset = { slug: string; category: string; license: string; status: string; revision: number }
type Job = {
  id: number
  user_id: number
  task_id?: number
  title: string
  state: string
  label: string
  error: string
  strategy: string
  review: string
  progress: number
  seconds: number
  duration_ms: number
  bytes: number
  created_at: string
  feedback: { category: string; text: string; time: string }[]
  quality: {
    sections?: number
    code_verified?: boolean
    decoded?: boolean
    timeline_error?: number
    model_check?: boolean
  }
  versions: { model: string; script: string; prompt: number; material?: number }
}
const labels: Record<string, string> = {
  approved: '已专业复核',
  private: '个人课程',
  pending: '待专业复核',
  withdrawn: '已下架',
  active: '可用',
  offline: '已停用',
  motion: '动作素材混合',
  code: '代码演示',
  slides: '图文讲解',
  unsafe: '安全隐患',
  feedback: '建议',
  error: '内容错误',
}
export function Teaching({ admin }: { admin: boolean }) {
  const [page, turn] = useState(1)
  const [mode, toggle] = useState(false)
  const [msg, note] = useState('')
  const [busy, wait] = useState(false)
  const jobs = useReport<Job[]>('teaching?size=20&page=' + page, 12000)
  const assets = useReport<Asset[]>('teaching-assets')
  async function update(path: string, confirm: string, body?: object) {
    if (!window.confirm(confirm)) return
    wait(true)
    note('')
    try {
      await request(path, body || {}, undefined, body ? 'PUT' : 'POST')
      await Promise.all([assets.refetch(), jobs.refetch()])
      note('操作已记录')
    } catch (e) {
      note((e as Error).message)
    } finally {
      wait(false)
    }
  }
  const rows = jobs.data || []
  return (
    <div className="teach-admin">
      <div className="heading">
        <div>
          <h1>教学与审核</h1>
          <p>用户专属课程仅本人可看。管理员可预览待审动作，审核操作均留痕。</p>
        </div>
        <button className="cms-primary" onClick={() => toggle(!mode)}>
          {mode ? '查看生成任务' : '素材与授权'}
        </button>
      </div>
      {(jobs.error || assets.error || msg) && (
        <p role="status" className="ai-note">
          {jobs.error?.message || assets.error?.message || msg}
        </p>
      )}
      {mode ? (
        <>
          <p>
            动作上架前需核对来源、授权和专业审核记录。素材停用会影响关联的动态课程。原始图解在动作库中管理。
          </p>
          <div className="teach-materials">
            {assets.data?.map((a) => (
              <form
                className="panel ai-box"
                key={a.slug + '-' + a.revision}
                onSubmit={(e) => {
                  e.preventDefault()
                  const f = new FormData(e.currentTarget)
                  void update(
                    'teaching-assets/' + a.slug,
                    f.get('status') === 'approved'
                      ? '确认授权有效，且专业人员已完成动作复核？'
                      : '确定更新素材记录及版本？',
                    { license: f.get('license'), status: f.get('status'), revision: a.revision },
                  )
                }}
              >
                <div className="spread">
                  <strong>
                    {a.category} · {a.slug}
                  </strong>
                  <small>
                    V{a.revision} · {labels[a.status]}
                  </small>
                </div>
                <label>
                  来源、授权和审核依据
                  <input
                    name="license"
                    required
                    minLength={3}
                    maxLength={240}
                    disabled={!admin}
                    defaultValue={a.license}
                  />
                </label>
                <div className="spread">
                  <select
                    name="status"
                    aria-label="素材审核状态"
                    defaultValue={a.status}
                    disabled={!admin}
                  >
                    {(a.category === '动作视频'
                      ? ['pending', 'approved', 'offline']
                      : ['active', 'offline']
                    ).map((k) => (
                      <option key={k} value={k}>
                        {labels[k]}
                      </option>
                    ))}
                  </select>
                  {admin && (
                    <button className="text-link" disabled={busy}>
                      保存新版本
                    </button>
                  )}
                </div>
              </form>
            ))}
          </div>
        </>
      ) : (
        <>
          <div className="spread">
            <p>
              本页 {rows.length} 个任务 · 生成成功 {rows.filter((r) => r.state === 'SUCCESS').length} ·
              待复核 {rows.filter((r) => r.review === 'pending').length} ·{' '}
              {(rows.reduce((n, r) => n + r.bytes, 0) / 1048576).toFixed(1)} MB
            </p>
            <button onClick={() => void jobs.refetch()} className="text-link">
              刷新
            </button>
          </div>
          {!jobs.isLoading && !rows.length && <div className="panel ai-box">暂无生成记录</div>}
          {rows.map((r) => (
            <section className="panel ai-box" key={r.id}>
              <div className="spread">
                <h3>
                  #{r.id} · {r.title}
                </h3>
                <b>
                  {r.label} {r.progress}% · {labels[r.review]}
                </b>
              </div>
              <p>
                用户 #{r.user_id} · {r.task_id ? '任务 #' + r.task_id : '自主选题'} ·
                {stamp(r.created_at)} · {labels[r.strategy]} · {r.versions.model} · {r.versions.script}{' '}
                · 提示 V{r.versions.prompt} {r.versions.material && '· 素材 V' + r.versions.material}
              </p>
              <div className="teach-facts">
                <span>章节 {r.quality.sections || 0}/8</span>
                <span>视频 {r.seconds.toFixed(1)} 秒</span>
                <span>执行 {(r.duration_ms / 1000).toFixed(1)} 秒</span>
                <span>{(r.bytes / 1048576).toFixed(2)} MB</span>
                <span>
                  {r.quality.decoded ? '解码通过 · 时差 ' + r.quality.timeline_error + ' 秒' : '待质检'}
                </span>
                {r.quality.code_verified && <span>运行结果已核验</span>}
                {r.quality.model_check && <span>脚本评估通过</span>}
              </div>
              {r.error && (
                <p role="alert" className="cms-alert">
                  {r.error}
                </p>
              )}
              {r.feedback.map((f, i) => (
                <div className="ai-note" key={i}>
                  {stamp(f.time)} · {labels[f.category]} · {f.text}
                </div>
              ))}
              {admin && (
                <>
                  <div className="teach-actions">
                    <Link className="text-link" to={'/ai/trace/' + r.id}>
                      查看执行链路
                    </Link>
                    {r.state === 'SUCCESS' && r.review === 'pending' && (
                      <button
                        className="text-link"
                        disabled={busy}
                        onClick={() =>
                          void update(
                            'teaching/' + r.id + '/approve',
                            '确认专业人员已审核动作、讲解与安全提示，允许用户查看？',
                          )
                        }
                      >
                        确认专业审核通过
                      </button>
                    )}
                    {r.review !== 'withdrawn' && (
                      <>
                        <button
                          className="text-link"
                          disabled={busy}
                          onClick={() =>
                            void update(
                              'teaching/' + r.id + '/regenerate',
                              '按最新素材和配置重新生成？',
                            )
                          }
                        >
                          重新生成
                        </button>
                        <button
                          className="danger"
                          disabled={busy}
                          onClick={() =>
                            void update('teaching/' + r.id + '/withdraw', '确定立即停止提供该课程？')
                          }
                        >
                          下架
                        </button>
                      </>
                    )}
                  </div>
                  {r.state === 'SUCCESS' && r.review === 'pending' && (
                    <details>
                      <summary>查看待审动作样片</summary>
                      <video
                        controls
                        playsInline
                        preload="none"
                        src={'/api/v1/admin/teaching/' + r.id + '/preview'}
                      />
                    </details>
                  )}
                </>
              )}
            </section>
          ))}
          <div className="teach-actions">
            <button className="text-link" disabled={page === 1} onClick={() => turn(page - 1)}>
              上一页
            </button>
            第 {page} 页
            <button className="text-link" disabled={rows.length < 20} onClick={() => turn(page + 1)}>
              下一页
            </button>
          </div>
        </>
      )}
    </div>
  )
}
