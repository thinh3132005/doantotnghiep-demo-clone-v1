import type { Controller, Discrepancy, Exception, Verification } from './types'
import { Badge, Empty, EvidenceList, Field, Upload } from './Controls'
import { dateLabel, discrepancyLabels, quantity } from './workflow'

export function DiscrepancyDetails({ controller: c, item }: { controller: Controller; item: Discrepancy }) {
  return <div className="qcw-record-detail"><div className="qcw-section-heading"><div><small>HỒ SƠ SAI LỆCH #{item.id}</small><h3>{discrepancyLabels[item.kind] || item.kind}</h3></div><Badge tone={item.resolved_by ? 'success' : 'warning'}>{item.resolved_by ? 'Đã xác nhận xử lý' : 'Chờ xác nhận'}</Badge></div>
    <p className="qcw-callout">{item.part_id ? `Phạm vi: chỉ phần #${item.part_id}. Các phần khác tiếp tục QC nếu đủ điều kiện.` : item.lot_id ? `Phạm vi: toàn lô #${item.lot_id}.` : ['EXCESS', 'WRONG_SKU'].includes(item.kind) ? 'Hàng giữ ngoài số dư chính thức.' : 'Phạm vi chung theo phiếu nhận hoặc PO.'}</p>
    <dl className="qcw-description"><div><dt>PO / phiếu nhận</dt><dd>{item.po_code}<small>{item.receipt_code || 'Chưa có phiếu nhận hợp lệ'}</small></dd></div><div><dt>Hàng đang giữ</dt><dd>{item.observed_sku || 'Chưa xác minh SKU'} · {item.quantity ? quantity(item.quantity) : '—'} {item.quantity_unit}<small>{item.holding_location}</small></dd></div><div><dt>Lô / người ghi</dt><dd>{item.lot_id ? `Lô #${item.lot_id}` : 'Ngoài sổ tồn'}<small>{item.recorded_by}</small></dd></div></dl>
    <p className="qcw-record-note">{item.description}</p>
    {item.resolved_by ? <div className="qcw-callout">Đã xác nhận bởi <strong>{item.resolved_by}</strong><p>{item.resolution}</p></div> : item.recount ? <p>Vào Thông tin lô → Kiểm đếm sau nhận để xem biên bản và quyết định.</p> : c.allowed('inventory.discrepancy.resolve') ? <form className="qcw-inline-form" onSubmit={event => { event.preventDefault(); c.confirm({ title: 'Xác nhận xử lý sai lệch?', description: `Hồ sơ #${item.id} · ${item.receipt_code || item.po_code}. Xác nhận này không sửa PO, giá hoặc tự cộng tồn. Backend kiểm tra người xác nhận khác người ghi.`, label: 'Xác nhận xử lý', action: 'resolve_discrepancy', payload: { discrepancy_id: item.id, resolution: c.value(`resolve-${item.id}`) } }) }}>
      <Field label="Kết quả xử lý và căn cứ xác nhận" required value={c.value(`resolve-${item.id}`)} onChange={event => c.set(`resolve-${item.id}`, event.target.value)} disabled={c.busy} />
      <button className="qcw-button qcw-button--primary" disabled={c.busy}>Xác nhận xử lý</button>
    </form> : <p className="qcw-muted">Quản lý có quyền tại kho trung tâm xác nhận xử lý hồ sơ này.</p>}
    <EvidenceList items={c.data.evidence.filter(proof => proof.discrepancy_id === item.id)} />
    {!item.recount && (c.allowed('inventory.discrepancy.record') || c.allowed('inventory.qc.check')) && <Upload controller={c} scopeKey={`discrepancy-${item.id}`} payload={{ discrepancy_id: String(item.id), purpose: 'DISCREPANCY' }} title="Bổ sung bằng chứng sai lệch" />}
  </div>
}

export function ApprovalDetails({ controller: c, item, kind }: { controller: Controller; item: Verification | Exception; kind: 'verification' | 'exception' }) {
  const verification = kind === 'verification' ? item as Verification : null
  const exception = kind === 'exception' ? item as Exception : null
  const canDecide = c.allowed(verification ? 'inventory.qc.verify' : 'inventory.qc.exception.approve')
  const decided = verification ? verification.accepted !== null : exception?.approved !== null
  const reasonKey = `${kind}-reason-${item.id}`
  function decide(approved: boolean) {
    c.confirm({ title: `${approved ? 'Chấp thuận' : 'Từ chối'} ${verification ? 'xác minh bổ sung' : 'ngoại lệ hạn dùng'}?`, description: `Hồ sơ #${item.id} do ${item.requested_by} gửi. Quyết định được lưu audit; phê duyệt không tự giải phóng hàng.`, label: approved ? 'Xác nhận chấp thuận' : 'Xác nhận từ chối', danger: !approved,
      action: verification ? 'decide_verification' : 'decide_exception', payload: verification ? { verification_id: item.id, accepted: approved, reason: c.value(reasonKey) } : { exception_id: item.id, approved, reason: c.value(reasonKey) } })
  }
  return <div className="qcw-record-detail"><div className="qcw-section-heading"><h3>{verification ? 'Xác minh lô / hạn dùng' : 'Ngoại lệ hạn dùng'} #{item.id}</h3><Badge tone={decided ? 'neutral' : 'warning'}>{decided ? 'Đã có quyết định' : 'Chờ quyết định'}</Badge></div>
    <p className="qcw-muted">Người yêu cầu: {item.requested_by}</p>
    {verification ? <dl className="qcw-description"><div><dt>Lô</dt><dd>#{verification.lot_id}</dd></div><div><dt>Mã lô đề xuất</dt><dd>{verification.proposed_lot_code || 'Không thay đổi'}</dd></div><div><dt>Hạn đề xuất</dt><dd>{verification.proposed_expires_on ? dateLabel(verification.proposed_expires_on) : 'Không thay đổi'}</dd></div></dl> : <p className="qcw-record-note">Phần #{exception?.part_id} · {exception?.reason}</p>}
    <EvidenceList items={c.data.evidence.filter(proof => verification ? proof.lot_id === verification.lot_id && proof.purpose === 'LOT_VERIFICATION' : proof.part_id === exception?.part_id && proof.purpose === 'EXCEPTION')} />
    {!decided && canDecide && <form onSubmit={event => { event.preventDefault(); decide(true) }} className="qcw-form"><Field label="Lý do quyết định" required value={c.value(reasonKey)} disabled={c.busy} onChange={event => c.set(reasonKey, event.target.value)} /><div className="qcw-actions"><button className="qcw-button qcw-button--primary" disabled={c.busy}>Chấp thuận</button><button type="button" className="qcw-button qcw-button--danger-outline" disabled={c.busy || !c.value(reasonKey).trim()} onClick={() => decide(false)}>Từ chối</button></div></form>}
    {!canDecide && !decided && <p className="qcw-muted">Bạn không có quyền ra quyết định cho hồ sơ này. Người yêu cầu ngoại lệ không được tự phê duyệt.</p>}
  </div>
}

function NewDiscrepancy({ controller: c }: { controller: Controller }) {
  const order = c.value('new-d-po'), receipt = c.value('new-d-receipt')
  const lot = c.data.lots.find(item => String(item.lot_id) === c.value('new-d-lot'))
  const receipts = [...new Map(c.data.lots.filter(lot => lot.po_code === order).map(lot => [lot.receipt_id, lot.receipt_code])).entries()]
  return <section className="qcw-panel"><div className="qcw-section-heading"><div><small>GHI NHẬN THỰC TẾ</small><h2>Hồ sơ sai lệch mới</h2></div><button className="qcw-button" onClick={() => c.set('record-open', '')}>Đóng biểu mẫu</button></div>
    <p className="qcw-muted">Hàng thừa / sai SKU chưa xác minh được giữ riêng, không được cộng vào tồn khả dụng.</p>
    <form className="qcw-form qcw-form--columns" onSubmit={event => { event.preventDefault(); void c.action('record_discrepancy', { po_code: order, receipt_id: receipt || null, lot_id: c.value('new-d-lot') || null, part_id: c.value('new-d-kind') === 'QUALITY' ? c.value('new-d-part') || null : null, kind: c.value('new-d-kind'), observed_sku: c.value('new-d-sku'), quantity: c.value('new-d-qty') || null, quantity_unit: c.value('new-d-unit'), holding_location: c.value('new-d-location'), description: c.value('new-d-description') }, 'Đã ghi nhận hồ sơ sai lệch.').then(saved => { if (saved) c.set('record-open', '') }) }}>
      <label className="qcw-field"><span>PO đã duyệt</span><select required disabled={c.busy} value={order} onChange={event => { c.set('new-d-po', event.target.value); c.set('new-d-receipt', ''); c.set('new-d-lot', '') }}><option value="">Chọn PO</option>{c.data.orders.map(item => <option key={item.code} value={item.code}>{item.code} · {item.supplier_code}</option>)}</select></label>
      <label className="qcw-field"><span>Phiếu nhận</span><select disabled={c.busy} value={receipt} onChange={event => { c.set('new-d-receipt', event.target.value); c.set('new-d-lot', '') }}><option value="">Chưa có phiếu nhận hợp lệ</option>{receipts.map(([id, code]) => <option key={id} value={id}>{code}</option>)}</select></label>
      <label className="qcw-field"><span>Lô liên quan</span><select disabled={c.busy} value={c.value('new-d-lot')} onChange={event => c.set('new-d-lot', event.target.value)}><option value="">Hàng ngoài lô / PO</option>{c.data.lots.filter(lot => String(lot.receipt_id) === receipt).map(lot => <option key={lot.lot_id} value={lot.lot_id}>#{lot.lot_id} · {lot.sku}</option>)}</select></label>
      <label className="qcw-field"><span>Loại sai lệch</span><select required disabled={c.busy} value={c.value('new-d-kind')} onChange={event => c.set('new-d-kind', event.target.value)}><option value="">Chọn loại sai lệch</option>{Object.entries(discrepancyLabels).map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select></label>
      <Field label="SKU quan sát được" disabled={c.busy} value={c.value('new-d-sku')} onChange={event => c.set('new-d-sku', event.target.value)} />
      {c.value('new-d-kind') === 'QUALITY' && <label className="qcw-field"><span>Phạm vi lỗi chất lượng</span><select disabled={c.busy} value={c.value('new-d-part')} onChange={event => c.set('new-d-part', event.target.value)}><option value="">Toàn lô đã chọn</option>{lot?.parts.filter(item => item.status === 'PENDING').map(item => <option key={item.id} value={item.id}>Chỉ phần #{item.id} · {quantity(item.quantity)}</option>)}</select><small>Chỉ chọn phần khi đã xác định rõ vùng hàng lỗi. Sai lệch chung không được thu hẹp vào một phần.</small></label>}
      {c.value('new-d-kind') === 'SHORTAGE' && <p className="qcw-callout qcw-span">Ghi sai lệch ở đây chỉ để đối soát. Nếu phiếu đã ghi thừa so với kiểm đếm, mở hồ sơ lô → Thông tin lô → Kiểm đếm sau nhận để đề nghị trừ thiếu.</p>}
      <Field label="Số lượng thực tế" inputMode="decimal" disabled={c.busy} value={c.value('new-d-qty')} onChange={event => c.set('new-d-qty', event.target.value)} />
      <Field label="Đơn vị kiểm đếm" disabled={c.busy} value={c.value('new-d-unit')} onChange={event => c.set('new-d-unit', event.target.value)} />
      <Field label="Vị trí hàng thực tế đang giữ" required disabled={c.busy} value={c.value('new-d-location')} onChange={event => c.set('new-d-location', event.target.value)} />
      <label className="qcw-field qcw-span"><span>Mô tả sai lệch</span><textarea required disabled={c.busy} value={c.value('new-d-description')} onChange={event => c.set('new-d-description', event.target.value)} /></label>
      <div className="qcw-actions qcw-span"><button className="qcw-button qcw-button--primary" disabled={c.busy}>Ghi nhận sai lệch</button></div>
    </form>
  </section>
}

export default function WorkQueue({ controller: c }: { controller: Controller }) {
  const filter = c.value('queue-filter', 'open')
  const records = [
    ...c.data.discrepancies.map(item => ({ key: `d-${item.id}`, title: discrepancyLabels[item.kind] || item.kind, reference: item.receipt_code || item.po_code, requester: item.recorded_by, open: !item.resolved_by, kind: 'discrepancy' as const, item })),
    ...c.data.verifications.map(item => ({ key: `v-${item.id}`, title: 'Xác minh lô / hạn dùng', reference: `Lô #${item.lot_id}`, requester: item.requested_by, open: item.accepted === null, kind: 'verification' as const, item })),
    ...c.data.exceptions.map(item => ({ key: `e-${item.id}`, title: 'Ngoại lệ hạn dùng', reference: `Phần #${item.part_id}`, requester: item.requested_by, open: item.approved === null, kind: 'exception' as const, item })),
  ].filter(item => filter === 'all' || (filter === 'open' ? item.open : !item.open))
  const pageSize = 10, pages = Math.max(1, Math.ceil(records.length / pageSize)), page = Math.min(pages, Number(c.value('queue-page', '1')))
  const selected = records.find(item => item.key === c.value('queue-focus'))
  return <>
    <div className="qcw-section-heading"><div><h2>Hồ sơ cần theo dõi</h2><p>Đối soát sai lệch, xác minh dữ liệu và phê duyệt ngoại lệ tại đúng hồ sơ.</p></div>{c.allowed('inventory.discrepancy.record') && <button className="qcw-button qcw-button--primary" onClick={() => c.set('record-open', c.value('record-open') ? '' : 'yes')}>+ Ghi nhận sai lệch</button>}</div>
    {c.value('record-open') && c.allowed('inventory.discrepancy.record') && <NewDiscrepancy controller={c} />}
    <section className="qcw-panel"><div className="qcw-toolbar"><label className="qcw-field"><span>Trạng thái hồ sơ</span><select value={filter} onChange={event => { c.set('queue-filter', event.target.value); c.set('queue-page', '1') }}><option value="open">Chưa xử lý</option><option value="closed">Đã xử lý</option><option value="all">Tất cả hồ sơ</option></select></label><span className="qcw-muted">{records.length} hồ sơ trong dữ liệu đã tải</span></div>
      {records.length ? <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Hồ sơ</th><th>Tham chiếu</th><th>Người ghi / yêu cầu</th><th>Trạng thái</th><th><span className="qcw-sr-only">Thao tác</span></th></tr></thead><tbody>{records.slice((page - 1) * pageSize, page * pageSize).map(record => <tr key={record.key} className={selected?.key === record.key ? 'is-selected' : ''}><td><strong>{record.title}</strong><small>#{record.item.id}</small></td><td>{record.reference}</td><td>{record.requester}</td><td><Badge tone={record.open ? 'warning' : 'success'}>{record.open ? 'Chờ xử lý' : 'Đã xử lý'}</Badge></td><td><button className="qcw-button qcw-button--quiet" onClick={() => c.set('queue-focus', record.key)}>Xem hồ sơ</button></td></tr>)}</tbody></table></div> : <Empty title="Không có hồ sơ phù hợp">Các hồ sơ mới sẽ xuất hiện tại đây khi được ghi nhận.</Empty>}
      <footer className="qcw-pagination"><span>{records.length} hồ sơ · tối đa 10 mỗi trang</span><div><button className="qcw-button" disabled={page <= 1} onClick={() => c.set('queue-page', String(page - 1))}>← Trước</button><span>{page}/{pages}</span><button className="qcw-button" disabled={page >= pages} onClick={() => c.set('queue-page', String(page + 1))}>Sau →</button></div></footer>
    </section>
    {selected && <section className="qcw-panel">{selected.kind === 'discrepancy' ? <DiscrepancyDetails controller={c} item={selected.item as Discrepancy} /> : <ApprovalDetails controller={c} item={selected.item as Verification | Exception} kind={selected.kind} />}</section>}
  </>
}
