import { useState } from 'react'
import { EvidenceList, Field, Upload } from './Controls'
import { decimal, quantity, units, criterionLabels, resultLabels } from './workflow'
import type { Controller, Lot, Part } from './types'

export function Recount({ controller: c, lot }: { controller: Controller; lot: Lot }) {
  return <section className="qcw-panel qcw-recount">
    <h2>Kiểm đếm sau nhận</h2>
    <p>Phiếu gốc {quantity(lot.received_quantity)} · Thực nhận hiệu lực {quantity(lot.net_received)} {lot.unit}</p>
    <p>Chỉ báo thiếu khi hàng không có mặt. Nếu có hàng hỏng, chọn Tách phần, kiểm tra riêng và ghi Không đạt kèm bằng chứng. Hàng hỏng vẫn nằm trong tồn vật lý.</p>
    {lot.parts.filter(p => p.status === 'PENDING').map(p =>
      <PartReview key={p.id} lot={lot} part={p} c={c} />)}
    {lot.revisions.map(r => <details key={r.id}>
      <summary>#{r.id} · Phần #{r.part_id} · {r.kind === 'SPLIT' ? 'Đã tách' : r.approved === null ? 'Chờ duyệt thiếu' : r.approved ? 'Đã trừ thiếu' : 'Từ chối trừ thiếu'} · {quantity(r.amount)} {lot.unit}</summary>
      <p>{r.author} · {r.reason} {r.evidence_id && <a href={`/api/inventory/qc/evidence/${r.evidence_id}/`} target="_blank" rel="noreferrer">Biên bản #{r.evidence_id}</a>}</p>
      {r.reviewer && <p>{r.reviewer} · {r.resolution}</p>}
      {r.first && <p>Kiểm tra lại phần #{r.first}{r.second && ` và #${r.second}`}. Không kế thừa kết quả cũ.</p>}
    </details>)}
    {lot.history.map(p => <details key={p.id}><summary>Phần gốc #{p.id} · {quantity(p.quantity)} {lot.unit} · Chỉ xem</summary>
      {p.checks.map(row => <p key={row.criterion}>{criterionLabels[row.criterion]} · {resultLabels[row.result]} · {row.note}</p>)}
    </details>)}
  </section>
}

function PartReview({ c, lot, part }: { c: Controller; lot: Lot; part: Part }) {
  const [split, setSplit] = useState(false)
  const pending = lot.revisions.find(r => r.part_id === part.id && r.approved === null)
  const canRequest = c.allowed('inventory.discrepancy.record')
  const canSplit = c.allowed('inventory.qc.check')
  const key = `recount-${part.id}`
  const evidence = c.data.evidence.filter(e => e.part_id === part.id && e.lot_id === lot.lot_id &&
    e.receipt_id === lot.receipt_id && e.purpose === 'RECOUNT')
  const available = evidence.filter(e => e.mine && !lot.revisions.some(r => r.evidence_id === e.id))
  const selected = available.find(e => String(e.id) === c.value(key+'-proof'))
  const total = units(part.quantity)
  const scope = `Phần #${part.id} · ${quantity(part.quantity)} ${lot.unit}`
  if (pending) {
    const review = key+'-review-'+pending.id
    const reason = c.value(review).trim()
    const impact = `Thiếu ${quantity(pending.amount)}. Kiểm đếm còn ${quantity(decimal(total-units(pending.amount)))} ${lot.unit} trong phần này.`
    function decide(approve: boolean) {
      if (!pending) return
      c.confirm({ title: approve ? 'Duyệt điều chỉnh thiếu?' : 'Từ chối điều chỉnh?',
        description: scope + '. ' + impact + (approve ? ' Giảm cả tồn vật lý và cách ly theo lượng thiếu. PO tăng lượng còn nhận tương ứng.' : ' Tồn và PO giữ nguyên.'),
        label: approve ? 'Xác nhận trừ thiếu' : 'Xác nhận từ chối', danger: approve, action: 'decide_shortage',
        payload: { part_id: part.id, revision_id: pending.id, approve, reason } })
    }
    return <div className="qcw-callout"><strong>{scope} · Chờ duyệt</strong><p>{impact}</p>
      <p>{pending.author} · {pending.reason}</p>
      <a href={`/api/inventory/qc/evidence/${pending.evidence_id}/`} target="_blank" rel="noreferrer">Xem biên bản #{pending.evidence_id}</a>
      {pending.can_review ? <>
        <Field label="Lý do quyết định kiểm đếm" disabled={c.busy} value={c.value(review)} onChange={e=>c.set(review,e.target.value)} />
        <div className="qcw-actions">{[true,false].map(ok=><button type="button" key={String(ok)} className="qcw-button" disabled={!reason || c.busy} onClick={()=>decide(ok)}>{ok?'Duyệt thiếu':'Từ chối'}</button>)}</div>
      </> : <p>Chờ quản lý có quyền duyệt. Người đề nghị không được tự duyệt.</p>}
    </div>
  }
  if (!canRequest && !canSplit) return null
  const splitting = canSplit && (!canRequest || split)
  const prefix = key + (splitting ? '-split' : '-missing')
  const amount = c.value(prefix)
  const reason = c.value(prefix+'-reason').trim()
  const value = /^\d{1,12}(\.\d{1,6})?$/.test(amount) ? units(amount) : -1n
  const valid = value > 0n && (splitting ? value < total : value <= total)
  const summary = valid ? `${splitting ? 'Tách riêng' : 'Thiếu'} ${quantity(amount)} · Còn ${quantity(decimal(total-value))} ${lot.unit}` : ''
  return <details><summary>{scope} · {[canRequest && 'Báo thiếu', canSplit && 'Tách phần'].filter(Boolean).join(' / ')}</summary>
    {canRequest && canSplit && <label className="qcw-field">Nghiệp vụ kiểm đếm<select disabled={c.busy} value={split?'split':'missing'} onChange={e=>setSplit(e.target.value==='split')}>
      <option value="missing">Thiếu thực tế</option><option value="split">Đủ hàng, tách để kiểm tra riêng</option>
    </select></label>}
    {!splitting && <>
      <Upload controller={c} scopeKey={key} title="Biên bản kiểm đếm" payload={{receipt_id:String(lot.receipt_id), lot_id:String(lot.lot_id), part_id:String(part.id), purpose:'RECOUNT'}} />
      <EvidenceList items={available} />
      <label className="qcw-field">Biên bản của bạn<select disabled={c.busy} value={selected?.id ?? ''} onChange={e=>c.set(key+'-proof',e.target.value)}>
        <option value="">Chọn biên bản đã tải</option>{available.map(e=><option key={e.id} value={e.id}>#{e.id} · {e.name}</option>)}
      </select></label>
    </>}
    <Field label={splitting?'Số lượng tách riêng':'Số lượng thiếu'} inputMode="decimal" disabled={c.busy} value={amount} onChange={e=>c.set(prefix,e.target.value.replace(',','.'))} />
    <p role="status">{summary || (amount ? 'Kiểm tra số lượng trong phạm vi phần hàng.' : '')}</p>
    <Field label="Lý do kiểm đếm" disabled={c.busy} value={c.value(prefix+'-reason')} onChange={e=>c.set(prefix+'-reason',e.target.value)} />
    <button type="button" className="qcw-button qcw-button--primary" disabled={c.busy || !valid || !reason || (!splitting && !selected)}
      onClick={()=>c.confirm({ title: splitting?'Tách phần hàng đang cách ly?':'Gửi đề nghị kiểm đếm thiếu?',
        description: scope+'. '+summary+(splitting?'. Giữ nguyên tồn. Hai phần mới đều phải kiểm tra lại.':'. Chỉ trừ tồn khi quản lý khác duyệt.'),
        label: splitting?'Xác nhận tách':'Xác nhận gửi', action:splitting?'split_part':'request_shortage',
        payload:{ part_id:part.id, quantity:amount, reason, evidence_id:splitting?undefined:selected?.id } })}>
      {splitting?'Tách phần hàng':'Đề nghị trừ thiếu'}</button>
  </details>
}
