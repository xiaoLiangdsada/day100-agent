import { useState } from 'react'
import { Drawer, Loading } from './Reports'
import { request, useReport } from './api'
import type { Row } from './content'

type RecordRef = { id: number; revision: number; title: string }
type Impact = {
  revision: number
  routines: RecordRef[]
  candidates: (RecordRef & { muscle: string; gear: string })[]
}
const ref = ({ id, revision }: RecordRef) => ({ id, revision })

export function References({
  row,
  admin,
  done,
  close,
  withdraw,
}: {
  row: Row
  admin: boolean
  done: (message: string) => void
  close: () => void
  withdraw: () => void
}) {
  const path = 'content/exercise/' + row.id
  const report = useReport<Impact>(path + '/impact')
  const [chosen, choose] = useState(0)
  const [busy, work] = useState(false)
  const [error, warn] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const info = report.data
  const replacement = info?.candidates.find((c) => c.id === chosen)
  const available = admin && row.state === 'published'
  async function submit() {
    if (!info || !replacement || busy || !confirmed) return
    work(true)
    warn('')
    try {
      const result = await request<{ updated: number }>(path + '/replace', {
        revision: row.revision,
        target: ref(replacement),
        routines: info.routines.map(ref),
      })
      done('已更新 ' + result.updated + ' 套模板并下架「' + row.title + '」')
    } catch (e) {
      warn((e as Error).message)
    } finally {
      work(false)
    }
  }
  return (
    <Drawer
      title={available ? '下架与替换' : '模板引用'}
      close={() => {
        if (!busy) close()
      }}
    >
      <div className="cms-history">
        <h2>{row.title}</h2>
        {!info || report.error ? (
          <Loading error={report.error} reload={report.refetch} />
        ) : info.revision !== row.revision ? (
          <p className="cms-alert" role="alert">
            动作已被修改，请关闭窗口并刷新列表。
          </p>
        ) : (
          <>
            <p>共 {info.routines.length} 套在架模板引用这个动作。已确认的计划和训练记录保留原动作。</p>
            <div className="confirm-list cms-ref-list">
              {info.routines.map((r) => (
                <div key={r.id} className="spread">
                  <strong>{r.title}</strong>
                  <small>V{r.revision}</small>
                </div>
              ))}
            </div>
            {available && (
              <>
                <div className="cms-swap">
                  <label>
                    替代动作
                    <select
                      disabled={busy || confirmed}
                      aria-label="替代动作"
                      value={chosen}
                      onChange={(e) => {
                        choose(Number(e.target.value))
                        warn('')
                      }}
                    >
                      <option value="0">请选择替代动作</option>
                      {info.candidates.map((r) => (
                        <option value={r.id} key={r.id}>
                          {r.title} · {r.gear} · {r.muscle}
                        </option>
                      ))}
                    </select>
                  </label>
                  <small>
                    {info.candidates.length
                      ? '仅显示同分类、同单位且适用于全部模板的在架动作。'
                      : '暂无可统一替换的动作。可在「训练模板」中逐套调整，或先新增并上架替代动作。'}
                  </small>
                  {replacement && (
                    <p>
                      将把上述模板中的「{row.title}」替换为「{replacement.title}
                      」，同时下架原动作。每套模板会保留旧版本。
                    </p>
                  )}
                </div>
                {!replacement && (
                  <p className="cms-warn">
                    直接下架会让新计划跳过这个动作。缺少热身、主训练或放松环节时，系统会尝试其他模板，找不到可用模板时安排恢复记录。
                  </p>
                )}
                {error && (
                  <div className="cms-alert" role="alert">
                    {error}
                  </div>
                )}
                <div className="spread cms-bar">
                  <button disabled={busy} onClick={confirmed ? () => setConfirmed(false) : close}>
                    {confirmed ? '返回修改' : '取消'}
                  </button>
                  {!replacement ? (
                    <button className="text-link" onClick={withdraw}>
                      仅下架，不替换
                    </button>
                  ) : confirmed ? (
                    <button className="cms-primary" disabled={busy} onClick={submit}>
                      {busy ? '提交中…' : '确认替换并下架'}
                    </button>
                  ) : (
                    <button className="cms-primary" onClick={() => setConfirmed(true)}>
                      替换并下架
                    </button>
                  )}
                </div>
              </>
            )}
          </>
        )}
      </div>
    </Drawer>
  )
}
