import { Recount } from './Recount'
import { documentLabel, requiredDocuments } from './documents'
import { WarehouseDate } from '../WarehouseDate'
import type { Controller, Lot, Part } from './types'
import { Badge, Empty, EvidenceList, Field, QCIcon, Tabs, Upload } from './Controls'
import Checklist from './Checklist'
import { ApprovalDetails, DiscrepancyDetails } from './WorkQueue'
import { criterionLabels, dateLabel, lotState, lotStates, partLabels, quantity, unallocated, units } from './workflow'

function PartSelector({ controller: c, lot, part }: { controller: Controller; lot: Lot; part: Part | undefined }) {
  return <div className="qcw-part-selector"><label className="qcw-field"><span>Phần hàng đang xem</span><select aria-label="Chọn phần hàng QC" value={part?.id || ''} onChange={event => c.set(`part-selection-${lot.lot_id}`, event.target.value)}>{!lot.parts.length && <option value="">Chưa tách phần QC</option>}{lot.parts.map(item => <option key={item.id} value={item.id}>Phần #{item.id} · {quantity(item.quantity)} · {partLabels[item.status] || item.status}</option>)}</select></label>{part && <Badge tone={part.status === 'RELEASED' ? 'success' : part.status === 'REJECTED' ? 'danger' : 'warning'}>{partLabels[part.status] || part.status}</Badge>}<span className="qcw-muted">Tách từng phần để kiểm tra và giải phóng độc lập.</span></div>
}

function Documents({ controller: c, lot, part }: { controller: Controller; lot: Lot; part: Part | undefined }) {
  const purpose = c.value(`proof-purpose-${lot.lot_id}`, 'DOCUMENT:DELIVERY_NOTE')
  const codes = requiredDocuments(lot.policy?.required_document_types ?? [])
  const stale = purpose.startsWith('DOCUMENT:') && !codes.includes(purpose.slice(9))
  const needsPart = purpose === 'DEFECT' || purpose === 'EXCEPTION'
  const targetPart = c.value(`proof-part-${lot.lot_id}`, part ? String(part.id) : '')
  const proofs = c.data.evidence.filter(item => item.receipt_id === lot.receipt_id && (item.lot_id === lot.lot_id || item.lot_id === null))
  const discrepancies = c.data.discrepancies.filter(item => item.receipt_id === lot.receipt_id)
  const selectedDiscrepancy = discrepancies.find(item => String(item.id) === c.value(`lot-discrepancy-${lot.lot_id}`))
  const canUpload = c.allowed('inventory.qc.checklist') || c.allowed('inventory.qc.check') || c.allowed('inventory.qc.verify')
  return <>
    <div className="qcw-detail-columns">
      <section className="qcw-panel"><div className="qcw-section-heading"><div><small>HỒ SƠ ĐÍNH KÈM</small><h2>Chứng từ & bằng chứng</h2></div><Badge>{proofs.length} tệp</Badge></div>
        <EvidenceList items={proofs} />
        {canUpload && <><div className="qcw-form qcw-form--columns"><label className="qcw-field"><span>Mục đích bổ sung</span><select disabled={c.busy} value={purpose} onChange={event => c.set(`proof-purpose-${lot.lot_id}`, event.target.value)}>{stale && <option disabled value={purpose}>Chọn lại loại chứng từ</option>}{codes.map(code => <option key={code} value={`DOCUMENT:${code}`}>{documentLabel(code)}</option>)}<option value="LOT_VERIFICATION">Xác minh nhãn / lô / hạn dùng</option><option value="DEFECT">Lỗi chất lượng của phần hàng</option><option value="EXCEPTION">Ngoại lệ hạn dùng của phần hàng</option></select></label>
          {needsPart && <label className="qcw-field"><span>Phần hàng liên quan</span><select required disabled={c.busy} value={targetPart} onChange={event => c.set(`proof-part-${lot.lot_id}`, event.target.value)}><option value="">Chọn phần hàng</option>{lot.parts.map(item => <option key={item.id} value={item.id}>Phần #{item.id} · {quantity(item.quantity)}</option>)}</select></label>}</div>
          {stale ? <p role="alert">Chính sách đã thay đổi. Hãy chọn lại chứng từ trước khi tải tệp.</p> : !needsPart || targetPart ? <Upload key={`${lot.lot_id}-${purpose}-${needsPart ? targetPart : 'lot'}`} controller={c} scopeKey={`proof-${lot.lot_id}-${purpose}-${needsPart ? targetPart : 'lot'}`} payload={{ receipt_id: String(lot.receipt_id), lot_id: String(lot.lot_id), purpose, ...(needsPart ? { part_id: targetPart } : {}) }} title="Chọn bằng chứng để tải lên" /> : <p className="qcw-muted">Chọn hoặc tạo phần hàng trước khi đính kèm bằng chứng lỗi / ngoại lệ.</p>}
        </>}
        <p className="qcw-muted">Chứng từ giao hàng là bắt buộc. Tải tệp không tự xác minh nội dung hoặc giải phóng hàng.</p>
      </section>
      <section className="qcw-panel"><div className="qcw-section-heading"><div><small>ĐỐI CHIẾU PHIẾU NHẬN</small><h2>Sai lệch liên quan</h2></div><Badge tone={discrepancies.some(item => !item.resolved_by) ? 'warning' : 'success'}>{discrepancies.filter(item => !item.resolved_by).length} chờ xử lý</Badge></div>
        {discrepancies.length ? <><label className="qcw-field"><span>Chọn hồ sơ để đối soát</span><select value={selectedDiscrepancy?.id || ''} onChange={event => c.set(`lot-discrepancy-${lot.lot_id}`, event.target.value)}><option value="">Chọn sai lệch</option>{discrepancies.map(item => <option key={item.id} value={item.id}>#{item.id} · {item.lot_id ? `Lô #${item.lot_id}` : 'Ngoài lô'} · {item.resolved_by ? 'Đã xử lý' : 'Chờ xử lý'}</option>)}</select></label>
          {selectedDiscrepancy ? <DiscrepancyDetails controller={c} item={selectedDiscrepancy} /> : <p className="qcw-muted">Hiển thị các sai lệch của phiếu {lot.receipt_code}. Chọn một hồ sơ để xem căn cứ và quyền xác nhận.</p>}</> : <Empty title="Không có sai lệch được ghi nhận">Tiếp tục đối chiếu chứng từ và checklist trước khi ra quyết định.</Empty>}
      </section>
    </div>
    {c.allowed('inventory.qc.verify') && <section className="qcw-panel"><div className="qcw-section-heading"><div><h3>Xác minh bổ sung lô / hạn dùng</h3><p>Giữ nguyên dữ liệu phiếu nhận ban đầu. Chỉ dùng thông tin bổ sung sau khi được xác minh.</p></div><button className="qcw-button" onClick={() => c.set(`verify-open-${lot.lot_id}`, c.value(`verify-open-${lot.lot_id}`) ? '' : 'yes')}>{c.value(`verify-open-${lot.lot_id}`) ? 'Thu gọn' : 'Tạo yêu cầu xác minh'}</button></div>
      {c.value(`verify-open-${lot.lot_id}`) && <form className="qcw-form qcw-form--columns" onSubmit={event => { event.preventDefault(); void c.action('request_verification', { lot_id: lot.lot_id, proposed_lot_code: c.value(`verify-code-${lot.lot_id}`), proposed_expires_on: c.value(`verify-date-${lot.lot_id}`), evidence_id: c.value(`verify-proof-${lot.lot_id}`), reason: c.value(`verify-reason-${lot.lot_id}`) }, 'Đã gửi yêu cầu xác minh bổ sung.') }}>
        <Field label="Mã lô đề xuất" disabled={c.busy} value={c.value(`verify-code-${lot.lot_id}`)} onChange={event => c.set(`verify-code-${lot.lot_id}`, event.target.value)} /><WarehouseDate label="Hạn dùng đề xuất" disabled={c.busy} value={c.value(`verify-date-${lot.lot_id}`)} onValue={day => c.set(`verify-date-${lot.lot_id}`, day)} />
        <label className="qcw-field"><span>Bằng chứng xác minh</span><select required disabled={c.busy} value={c.value(`verify-proof-${lot.lot_id}`)} onChange={event => c.set(`verify-proof-${lot.lot_id}`, event.target.value)}><option value="">Chọn bằng chứng đã tải</option>{proofs.filter(item => item.purpose === 'LOT_VERIFICATION' && item.lot_id === lot.lot_id).map(item => <option key={item.id} value={item.id}>#{item.id} · {item.name}</option>)}</select></label><Field label="Lý do / căn cứ xác minh" required disabled={c.busy} value={c.value(`verify-reason-${lot.lot_id}`)} onChange={event => c.set(`verify-reason-${lot.lot_id}`, event.target.value)} /><div className="qcw-span"><button className="qcw-button qcw-button--primary" disabled={c.busy}>Gửi yêu cầu xác minh</button></div>
      </form>}
      {c.data.verifications.filter(item => item.lot_id === lot.lot_id).map(item => <ApprovalDetails key={item.id} controller={c} item={item} kind="verification" />)}
    </section>}
  </>
}

function Decision({ controller: c, lot, part, onEvidence }: { controller: Controller; lot: Lot; part: Part; onEvidence: () => void }) {
  const completed = c.data.criteria.filter(code => part.checks.some(check => check.criterion === code)).length
  const failures = part.checks.filter(check => check.result === 'FAIL')
  const discrepancies = c.data.discrepancies.filter(item => !item.resolved_by && (item.lot_id === lot.lot_id ? !item.part_id || item.part_id === part.id : !item.lot_id && ['DOCUMENT', 'IDENTITY', 'EXPIRY', 'SHORTAGE'].includes(item.kind) && (item.receipt_id === lot.receipt_id || !item.receipt_id && item.po_code === lot.po_code)))
  const proofs = c.data.evidence.filter(item => item.part_id === part.id && item.purpose === 'EXCEPTION')
  const pending = part.status === 'PENDING'
  return <div className="qcw-detail-columns"><section className="qcw-panel"><div className="qcw-section-heading"><div><small>ĐỐI CHIẾU TRƯỚC QUYẾT ĐỊNH</small><h2>Phần #{part.id} · {quantity(part.quantity)}</h2></div><Badge tone={pending ? 'warning' : part.status === 'RELEASED' ? 'success' : 'danger'}>{partLabels[part.status]}</Badge></div>
    <ul className="qcw-gates"><li><span>Checklist đã ghi</span><strong>{completed}/{c.data.criteria.length}</strong></li><li><span>Tiêu chí Không đạt</span><strong>{failures.length ? failures.map(item => criterionLabels[item.criterion] || item.criterion).join(', ') : 'Chưa ghi nhận lỗi'}</strong></li><li><span>Sai lệch lô chưa xử lý</span><strong>{discrepancies.length} hồ sơ</strong></li><li><span>Chính sách hiệu lực</span><strong>{lot.policy ? `v${lot.policy.version} · ${lot.policy.expiry_mode === 'REQUIRED' ? `${lot.policy.min_remaining_days} ngày` : 'Không áp dụng hạn dùng'}` : 'Chưa cấu hình'}</strong></li><li><span>Hạn dùng hiệu lực</span><strong>{dateLabel(lot.effective_expires_on)}</strong></li></ul>
    <p className="qcw-muted">Các điều kiện được kiểm tra lại khi xác nhận. Đủ checklist không tự đồng nghĩa với được giải phóng.</p>
    {part.decision && <div className="qcw-callout"><strong>{part.decision.outcome === 'RELEASE' ? 'Đã chuyển lượng đạt sang khả dụng' : 'Không đạt · tiếp tục cách ly'}</strong><p>{part.decision.reason}</p></div>}
    {pending && part.own_checks && <p role="status">Bạn đã ghi checklist. Cần người khác có quyền quyết định QC.</p>}
    {pending && !part.own_checks && c.allowed('inventory.qc.release') && <form className="qcw-form" onSubmit={event => { event.preventDefault(); c.confirm({ title: `Giải phóng ${quantity(part.quantity)} đơn vị?`, description: `Phần #${part.id}, lô #${lot.lot_id} (${lot.effective_lot_code || lot.sku}). Chỉ lượng đạt đủ điều kiện được chuyển từ cách ly sang khả dụng. Quyết định được ghi vào sổ tồn và audit.`, label: 'Xác nhận giải phóng', action: 'decide_part', payload: { part_id: part.id, outcome: 'RELEASE', reason: c.value(`decision-${part.id}`) } }) }}>
      <label className="qcw-field"><span>Lý do quyết định</span><textarea required disabled={c.busy} rows={3} value={c.value(`decision-${part.id}`)} onChange={event => c.set(`decision-${part.id}`, event.target.value)} /></label>
      <div className="qcw-actions"><button className="qcw-button qcw-button--primary" disabled={c.busy}><QCIcon name="check" size={17} />Giải phóng lượng đạt</button><button type="button" className="qcw-button qcw-button--danger-outline" disabled={c.busy || !c.value(`decision-${part.id}`).trim()} onClick={() => c.confirm({ title: 'Xác nhận phần hàng Không đạt?', description: `Phần #${part.id} gồm ${quantity(part.quantity)} đơn vị tiếp tục cách ly. Cần bằng chứng lỗi chất lượng. Không tự hủy hoặc ghi giảm tồn.`, label: 'Xác nhận Không đạt', danger: true, action: 'decide_part', payload: { part_id: part.id, outcome: 'REJECT', reason: c.value(`decision-${part.id}`) } })}>Không đạt, giữ cách ly</button></div>
    </form>}
    {pending && !c.allowed('inventory.qc.release') && <p className="qcw-muted">Bạn không có quyền giải phóng hoặc từ chối QC tại kho này.</p>}
  </section><section className="qcw-panel"><div className="qcw-section-heading"><div><small>TRƯỜNG HỢP DƯỚI NGƯỠNG</small><h2>Ngoại lệ hạn dùng</h2></div></div><p className="qcw-muted">Cần lý do, bằng chứng và người đủ quyền khác người yêu cầu phê duyệt. Ngoại lệ không thay thế checklist hoặc xử lý sai lệch.</p>
    {pending && c.allowed('inventory.qc.check') && <><button className="qcw-button" onClick={() => c.set(`exception-open-${part.id}`, c.value(`exception-open-${part.id}`) ? '' : 'yes')}>{c.value(`exception-open-${part.id}`) ? 'Thu gọn yêu cầu' : 'Lập yêu cầu ngoại lệ'}</button>
      {c.value(`exception-open-${part.id}`) && <form className="qcw-form" onSubmit={event => { event.preventDefault(); void c.action('request_exception', { part_id: part.id, evidence_id: c.value(`exception-proof-${part.id}`), reason: c.value(`exception-reason-${part.id}`) }, 'Đã gửi yêu cầu ngoại lệ, hàng tiếp tục cách ly.') }}>
        <label className="qcw-field"><span>Bằng chứng ngoại lệ của phần hàng</span><select required disabled={c.busy} value={c.value(`exception-proof-${part.id}`)} onChange={event => c.set(`exception-proof-${part.id}`, event.target.value)}><option value="">Chọn bằng chứng</option>{proofs.map(item => <option key={item.id} value={item.id}>#{item.id} · {item.name}</option>)}</select></label>
        {!proofs.length && <button type="button" className="qcw-text-button" onClick={onEvidence}>Bổ sung bằng chứng tại tab Chứng từ & sai lệch →</button>}
        <Field label="Lý do đề nghị ngoại lệ" required disabled={c.busy} value={c.value(`exception-reason-${part.id}`)} onChange={event => c.set(`exception-reason-${part.id}`, event.target.value)} /><div><button className="qcw-button qcw-button--primary" disabled={c.busy}>Gửi yêu cầu ngoại lệ</button></div>
      </form>}
    </>}
    {c.data.exceptions.filter(item => item.part_id === part.id).map(item => <ApprovalDetails key={item.id} controller={c} item={item} kind="exception" />)}
  </section></div>
}

export default function LotDetail({ controller: c, lot, onBack, onSave, progress }: { controller: Controller; lot: Lot; onBack: () => void; onSave: (part: Part) => void; progress: { partId: number; done: number; total: number } | null }) {
  const tab = c.value(`lot-tab-${lot.lot_id}`, 'info')
  const part = lot.parts.find(item => String(item.id) === c.value(`part-selection-${lot.lot_id}`)) || lot.parts.find(item => item.status === 'PENDING') || lot.parts[0]
  const changeTab = (next: string) => c.set(`lot-tab-${lot.lot_id}`, next)
  const frozen = lot.revisions.some(r => r.part_id === part?.id && r.approved === null)
  const state = lotState(lot, c.data), remaining = unallocated(lot)
  function evidence(purpose: string) { c.set(`proof-purpose-${lot.lot_id}`, purpose); if (part) c.set(`proof-part-${lot.lot_id}`, String(part.id)); changeTab('documents') }
  return <>
    <button className="qcw-text-button qcw-back" onClick={onBack}><QCIcon name="back" size={17} />Danh sách lô QC</button>
    <section className="qcw-panel qcw-lot-header"><div className="qcw-section-heading"><div><div className="qcw-eyebrow">HỒ SƠ LÔ #{lot.lot_id} · {c.data.location_code}</div><h2>{lot.product_name}</h2><p>{lot.sku} <span>·</span> {lot.effective_lot_code || 'Chưa xác minh mã lô'}</p></div><Badge tone={state === 'released' ? 'success' : state === 'discrepancy' || state === 'rejected' ? 'warning' : 'neutral'}>{lotStates[state]}</Badge></div>
      <div className="qcw-lot-metrics"><div><span>Thực nhận sau kiểm đếm</span><strong>{quantity(lot.net_received)}</strong></div><div><span>Đang cách ly</span><strong className="is-amber">{quantity(lot.quarantined)}</strong></div><div><span>Khả dụng hiện tại</span><strong className="is-green">{quantity(lot.available)}</strong></div><div><span>Hạn sử dụng</span><strong className="is-date">{dateLabel(lot.effective_expires_on)}</strong></div></div>
    </section>
    <Tabs label="Các bước kiểm tra chất lượng" current={tab} onChange={changeTab} items={[{ id: 'info', label: 'Thông tin lô' }, { id: 'checklist', label: 'Checklist' }, { id: 'documents', label: 'Chứng từ & sai lệch' }, { id: 'decision', label: 'Kết quả & quyết định' }]} />
    <div role="tabpanel" aria-label={{ info: 'Thông tin lô', checklist: 'Checklist', documents: 'Chứng từ & sai lệch', decision: 'Kết quả & quyết định' }[tab]}>
      {tab === 'info' && <div className="qcw-detail-columns"><section className="qcw-panel"><div className="qcw-section-heading"><h2>Thông tin nhận hàng</h2><Badge>Phiếu đã ghi</Badge></div><dl className="qcw-description qcw-description--two"><div><dt>Đơn mua hàng</dt><dd>{lot.po_code}</dd></div><div><dt>Phiếu nhận</dt><dd>{lot.receipt_code}</dd></div><div><dt>Mã lô ban đầu</dt><dd>{lot.original_lot_code || 'Chưa được ghi'}</dd></div><div><dt>Mã lô hiệu lực</dt><dd>{lot.effective_lot_code || 'Chưa xác minh'}</dd></div><div><dt>Hạn dùng ban đầu</dt><dd>{dateLabel(lot.original_expires_on)}</dd></div><div><dt>Hạn dùng hiệu lực</dt><dd>{dateLabel(lot.effective_expires_on)}</dd></div><div><dt>Lượng chứng từ</dt><dd>{quantity(lot.document_quantity)}</dd></div><div><dt>Thực nhận ghi trên phiếu gốc</dt><dd>{quantity(lot.received_quantity)}</dd></div></dl><p className="qcw-muted">Số lượng tính theo đơn vị cơ sở của SKU. Dữ liệu phiếu nhận gốc không bị sửa khi có xác minh bổ sung.</p></section>
        <section className="qcw-panel"><div className="qcw-section-heading"><div><h2>Phân chia phần hàng QC</h2><p>{quantity(remaining)} chưa phân bổ trong lô</p></div></div>
          {lot.parts.length ? <div className="qcw-part-list">{lot.parts.map(item => <button key={item.id} className="qcw-part-card" onClick={() => { c.set(`part-selection-${lot.lot_id}`, String(item.id)); changeTab(item.status === 'PENDING' ? 'checklist' : 'decision') }}><div><strong>Phần #{item.id}</strong><small>{quantity(item.quantity)} đơn vị cơ sở</small></div><Badge tone={item.status === 'RELEASED' ? 'success' : item.status === 'REJECTED' ? 'danger' : 'warning'}>{partLabels[item.status]}</Badge><QCIcon name="arrow" size={17} /></button>)}</div> : <Empty title="Chưa tách phần kiểm tra">Tạo phần hàng theo lượng thực tế cần kiểm tra.</Empty>}
          {c.allowed('inventory.qc.check') && units(remaining) > 0n && <form className="qcw-inline-form" onSubmit={event => { event.preventDefault(); void c.action('create_part', { lot_id: lot.lot_id, quantity: c.value(`part-qty-${lot.lot_id}`) }, 'Đã tạo phần hàng QC. Chọn phần hàng để bắt đầu checklist.') }}><Field label="Số lượng phần QC mới" inputMode="decimal" required disabled={c.busy} value={c.value(`part-qty-${lot.lot_id}`)} onChange={event => c.set(`part-qty-${lot.lot_id}`, event.target.value)} placeholder={`Tối đa ${quantity(remaining)}`} /><button className="qcw-button qcw-button--primary" disabled={c.busy}>Tạo phần hàng</button></form>}
        </section></div>}
      {tab === 'info' && <Recount controller={c} lot={lot} />}
      {frozen && (tab === 'checklist' || tab === 'decision') && <p className="qcw-callout">Đang chờ duyệt thiếu. Xem đề nghị trong Thông tin lô.</p>}
      {(tab === 'checklist' || tab === 'decision') && <PartSelector controller={c} lot={lot} part={part} />}
      {tab === 'checklist' && !frozen && (part ? <Checklist controller={c} lot={lot} part={part} onSave={onSave} progress={progress} onEvidence={() => evidence('DEFECT')} /> : <section className="qcw-panel"><Empty title="Cần tạo phần hàng trước khi kiểm tra"><button className="qcw-text-button" onClick={() => changeTab('info')}>Đi đến Thông tin lô →</button></Empty></section>)}
      {tab === 'documents' && <Documents controller={c} lot={lot} part={part} />}
      {tab === 'decision' && !frozen && (part ? <Decision controller={c} lot={lot} part={part} onEvidence={() => evidence('EXCEPTION')} /> : <section className="qcw-panel"><Empty title="Chưa có phần hàng để ra quyết định" /></section>)}
    </div>
  </>
}
