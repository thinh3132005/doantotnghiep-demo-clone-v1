import { sizeLabel } from './pendingEvidence'
import { documentChoices, documentLabel, documentList, requiredDocuments, validDocument } from './documents'
import { WarehouseDate } from '../WarehouseDate'

import type { Controller } from './types'
import CatalogLookup from '../catalog/CatalogLookup'
import { lookupPolicyProducts } from '../catalog/productDirectory'
import { Badge, Empty, Field, QCIcon } from './Controls'
import { dateLabel, evidenceLabel } from './workflow'

function PolicyReplacement({ controller: c }: { controller: Controller }) {
  const policy = c.data.policies.find(item => String(item.id) === c.value('replacement-policy'))
  return <section className="qcw-panel"><div className="qcw-section-heading"><div><h3>Thay thế chính sách chưa có ngày kết thúc</h3><p>Giữ nguyên lịch sử. Bản mới áp dụng từ ngày tương lai; bản cũ kết thúc ngày liền trước.</p></div></div>
    <form className="qcw-form qcw-form--columns" onSubmit={event => { event.preventDefault(); if (!policy) return; c.confirm({ title: 'Xác nhận thay thế chính sách QC?', description: `${policy.sku || policy.group_code} · v${policy.version}. Giữ các tiêu chí và chứng từ (${documentList(policy.required_document_types)}). Tạo phiên bản ngưỡng mới từ ${dateLabel(c.value('replacement-start'))}. Các quyết định cũ giữ nguyên căn cứ.`, label: 'Tạo phiên bản thay thế', action: 'create_policy', payload: { sku: policy.sku, group_code: policy.group_code, replaces_policy_id: policy.id, effective_from: c.value('replacement-start'), effective_until: null, expiry_mode: policy.expiry_mode, min_remaining_days: policy.expiry_mode === 'REQUIRED' ? Number(c.value('replacement-days')) : null, na_allowed: policy.na_allowed, required_document_types: policy.required_document_types, reason: c.value('replacement-reason') } }) }}>
      <label className="qcw-field"><span>Chính sách cần thay</span><select required disabled={c.busy} value={c.value('replacement-policy')} onChange={event => { c.set('replacement-policy', event.target.value); c.set('replacement-days', '') }}><option value="">Chọn phiên bản</option>{c.data.policies.filter(item => !item.effective_until).map(item => <option key={item.id} value={item.id}>{item.sku || item.group_code} · v{item.version}</option>)}</select></label>
      <WarehouseDate label="Ngày bắt đầu bản thay thế" required disabled={c.busy} value={c.value('replacement-start')} onValue={day => c.set('replacement-start', day)} />
      {policy?.expiry_mode === 'REQUIRED' && <Field label="Ngưỡng hạn dùng mới (ngày)" type="number" min="0" required disabled={c.busy} value={c.value('replacement-days')} onChange={event => c.set('replacement-days', event.target.value)} />}
      <Field label="Lý do thay thế chính sách" required disabled={c.busy} value={c.value('replacement-reason')} onChange={event => c.set('replacement-reason', event.target.value)} />
      <div className="qcw-span"><button className="qcw-button qcw-button--primary" disabled={c.busy || !policy}>Xem và xác nhận thay thế</button></div>
    </form>
  </section>
}

export default function Settings({ controller: c }: { controller: Controller }) {
  const product = c.policyProduct
  if (!c.allowed('inventory.qc.configure')) return <Empty title="Bạn chưa được cấp quyền cấu hình QC">Liên hệ người quản lý quyền tại kho trung tâm.</Empty>
  const rule = c.data.evidence_config
  const selectedEvidence = c.data.evidence.find(item => String(item.id) === c.value('retention-evidence'))
  const policyScope = c.value('policy-scope', 'sku'), mode = c.value('policy-mode')
  const selected = requiredDocuments(c.value('policy-documents').split(',').filter(Boolean))
  const options = documentChoices([
    ...c.data.policies.flatMap(item => item.required_document_types),
    ...Object.keys(rule?.document_retention_days ?? {}),
    ...c.data.evidence.filter(item => item.purpose.startsWith('DOCUMENT:')).map(item => item.purpose.slice(9)),
    ...c.value('policy-added').split(',').filter(Boolean),
  ], selected)
  const custom = c.value('policy-custom').trim()
  const problem = !custom ? '' : !validDocument(custom) ? 'Dùng 1–23 chữ in hoa A–Z, số hoặc dấu gạch dưới.'
    : options.includes(custom) ? 'Mã đã có trong danh sách. Hãy chọn trực tiếp ở trên.' : ''
  function toggleDocument(code: string, checked: boolean) {
    const next = checked ? [...selected, code] : selected.filter(item => item !== code)
    c.set('policy-documents', requiredDocuments(next).join(','))
  }
  function addCustom() {
    if (!custom || problem || c.busy) return
    c.set('policy-added', [c.value('policy-added'), custom].filter(Boolean).join(','))
    toggleDocument(custom, true)
    c.set('policy-custom', '')
  }
  const naOptions = ['PACKAGING', 'SEAL', 'EXTERIOR', 'LABEL', 'LOT_CODE', 'EXPIRY']
  const names: Record<string, string> = { PACKAGING: 'Bao bì', SEAL: 'Niêm phong', EXTERIOR: 'Bên ngoài', LABEL: 'Nhãn hàng', LOT_CODE: 'Mã lô', EXPIRY: 'Hạn dùng' }
  return <>
    <div className="qcw-section-heading"><div><h2>Chính sách & lưu trữ QC</h2><p>Mỗi cấu hình được ghi phiên bản và audit. Ngưỡng QC đầu vào tách biệt cảnh báo cận hạn.</p></div><Badge tone="success"><QCIcon name="settings" size={14} />Quản lý chính sách</Badge></div>
    <div className="qcw-settings-grid">
      <section className="qcw-panel"><div className="qcw-section-heading"><div><small>BẰNG CHỨNG</small><h3>Giới hạn & thời gian lưu</h3></div></div>
        <div className="qcw-callout">{rule ? `${sizeLabel(rule.max_file_bytes)} / tệp · ${rule.retention_days} ngày sau đóng hồ sơ` : 'Chưa có cấu hình vận hành. Giải phóng hàng sẽ bị chặn.'}<p>JPG, PNG, PDF · ngày nghiệp vụ Việt Nam</p></div>
        <form className="qcw-form" onSubmit={event => { event.preventDefault(); const entries = c.value('cfg-documents', Object.entries(rule?.document_retention_days || {}).map(([code, days]) => `${code}:${days}`).join(', ')).split(',').filter(item => item.trim()).map(item => item.split(':').map(piece => piece.trim())); void c.action('configure_evidence', { max_file_bytes: Number(c.value('cfg-max', rule ? String(rule.max_file_bytes) : '')), retention_days: Number(c.value('cfg-days', rule ? String(rule.retention_days) : '')), business_timezone: 'Asia/Ho_Chi_Minh', document_retention_days: Object.fromEntries(entries.map(([code, days, extra]) => [code, extra !== undefined ? null : Number(days)])) }, 'Đã tạo phiên bản cấu hình bằng chứng mới.') }}>
          <div className="qcw-form qcw-form--columns"><Field label="Dung lượng tối đa (byte)" type="number" required min="1" disabled={c.busy} value={c.value('cfg-max', rule ? String(rule.max_file_bytes) : '')} onChange={event => c.set('cfg-max', event.target.value)} /><Field label="Lưu sau đóng hồ sơ (ngày)" type="number" required min="1" disabled={c.busy} value={c.value('cfg-days', rule ? String(rule.retention_days) : '')} onChange={event => c.set('cfg-days', event.target.value)} /></div>
          <Field label="Thời hạn riêng chứng từ · MÃ:ngày" placeholder="DELIVERY_NOTE:365" disabled={c.busy} value={c.value('cfg-documents', Object.entries(rule?.document_retention_days || {}).map(([code, days]) => `${code}:${days}`).join(', '))} onChange={event => c.set('cfg-documents', event.target.value)} />
          <p className="qcw-muted">Chứng từ chưa có thời hạn riêng tiếp tục được giữ. Localhost chỉ xem trước lưu trữ, không xóa tệp.</p><button className="qcw-button qcw-button--primary" disabled={c.busy}>Lưu cấu hình bằng chứng</button>
        </form>
      </section>
      <section className="qcw-panel"><div className="qcw-section-heading"><div><small>NGƯỠNG ĐẦU VÀO</small><h3>Thêm phiên bản chính sách</h3></div></div>
        <form key={c.policyRevision} className="qcw-form qcw-form--columns" onSubmit={event => { event.preventDefault(); if (custom || selected.some(code => !validDocument(code)) || (policyScope === 'sku' && !product)) return; void c.action('create_policy', { sku: policyScope === 'sku' ? product?.sku : null, group_code: policyScope === 'group' ? c.value('policy-group').trim() : null, effective_from: c.value('policy-start'), effective_until: c.value('policy-end') || null, expiry_mode: mode, min_remaining_days: mode === 'REQUIRED' ? Number(c.value('policy-days')) : null, na_allowed: naOptions.filter(code => c.value(`policy-na-${code}`) === 'yes'), required_document_types: selected }, 'Đã tạo phiên bản chính sách QC mới.') }}>
          <label className="qcw-field"><span>Phạm vi chính sách</span><select disabled={c.busy} value={policyScope} onChange={event => c.set('policy-scope', event.target.value)}><option value="sku">SKU riêng</option><option value="group">Nhóm hàng chuẩn</option></select></label>
          {policyScope === 'sku' ? <CatalogLookup label="Mã SKU" load={lookupPolicyProducts} value={product} onChange={c.selectPolicyProduct} disabled={c.busy} />
            : <Field label="Mã nhóm từ Bán hàng" required disabled={c.busy} value={c.value('policy-group')} onChange={event => c.set('policy-group', event.target.value)} />}
          <WarehouseDate label="Hiệu lực từ" required disabled={c.busy} value={c.value('policy-start')} onValue={day => c.set('policy-start', day)} /><WarehouseDate label="Hiệu lực đến (không bắt buộc)" disabled={c.busy} value={c.value('policy-end')} onValue={day => c.set('policy-end', day)} />
          <label className="qcw-field"><span>Quản lý hạn sử dụng</span><select required disabled={c.busy} value={mode} onChange={event => c.set('policy-mode', event.target.value)}><option value="">Chọn chế độ</option><option value="REQUIRED">Có hạn sử dụng</option><option value="NOT_APPLICABLE" disabled={policyScope === 'group'}>Không áp dụng (theo SKU)</option></select></label>
          {mode === 'REQUIRED' && <Field label="Số ngày còn lại tối thiểu" type="number" min="0" required disabled={c.busy} value={c.value('policy-days')} onChange={event => c.set('policy-days', event.target.value)} />}
          <label className="qcw-field qcw-span"><span>Mẫu tham khảo đã xác nhận</span><select disabled={c.busy} value={c.value('policy-template')} onChange={event => { c.set('policy-template', event.target.value); if (event.target.value) { c.set('policy-mode', 'REQUIRED'); c.set('policy-days', event.target.value === 'drinks' ? '60' : '90') } }}><option value="">Tự nhập ngưỡng theo chính sách</option><option value="dry">Thực phẩm khô / bánh kẹo · 90 ngày</option><option value="drinks">Đồ uống đóng gói · 60 ngày</option><option value="other">FMCG khác có hạn dùng · 90 ngày</option></select></label>
          <fieldset className="qcw-documents qcw-span" disabled={c.busy}>
            <legend>Chứng từ bắt buộc</legend>
            <p className="qcw-muted">Phiếu giao hàng luôn bắt buộc. Chỉ chọn thêm loại cần có trước khi giải phóng hàng.</p>
            {options.map(code => <label key={code}>
              <input type="checkbox" checked={selected.includes(code)} disabled={code === 'DELIVERY_NOTE'}
                onChange={event => toggleDocument(code, event.target.checked)} />
              <span>{documentLabel(code)}</span>
            </label>)}
            <details open={!!custom || undefined}>
              <summary>Thêm loại theo mã riêng</summary>
              <label className="qcw-field"><span>Mã chứng từ khác</span>
                <input value={c.value('policy-custom')} aria-invalid={!!problem} aria-describedby="qc-document-tip"
                  onChange={event => c.set('policy-custom', event.target.value)}
                  onKeyDown={event => {
                    if (event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); addCustom() }
                  }} />
              </label>
              <small id="qc-document-tip" aria-live="polite">{problem || 'Dùng mã đã thống nhất. Bấm Thêm mã hoặc xóa ô này trước khi tạo chính sách.'}</small>
              <button type="button" className="qcw-button" disabled={!custom || !!problem} onClick={addCustom}>Thêm mã</button>
            </details>
            <p className="qcw-muted" aria-live="polite">Đã chọn {selected.length} loại chứng từ.{custom && ' Còn mã riêng chưa thêm.'}</p>
          </fieldset>
          <fieldset className="qcw-na-options qcw-span"><legend>Cho phép Không áp dụng</legend>{naOptions.map(code => <label key={code}><input type="checkbox" disabled={c.busy} checked={c.value(`policy-na-${code}`) === 'yes'} onChange={event => c.set(`policy-na-${code}`, event.target.checked ? 'yes' : '')} />{names[code]}</label>)}</fieldset>
          <p className="qcw-muted qcw-span">Không tự phân loại SKU. Nhóm hàng chỉ hoạt động khi Bán hàng cung cấp mã chuẩn. Khoảng hiệu lực cùng phạm vi không được chồng lấn.</p><div className="qcw-span"><button className="qcw-button qcw-button--primary" disabled={c.busy || !!custom || (policyScope === 'sku' && !product)}>Tạo phiên bản chính sách</button></div>
        </form>
      </section>
    </div>
    <section className="qcw-panel"><div className="qcw-section-heading"><h3>Phiên bản chính sách gần đây</h3><span className="qcw-muted">Ưu tiên SKU → nhóm hàng</span></div>{c.data.policies.length ? <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>SKU / nhóm</th><th>Phiên bản</th><th>Ngưỡng</th><th>Hiệu lực</th><th>Chứng từ</th></tr></thead><tbody>{c.data.policies.slice(0, 10).map(policy => <tr key={policy.id}><td><strong>{policy.sku || policy.group_code}</strong><small>{policy.sku ? 'Chính sách SKU' : 'Chính sách nhóm'}</small></td><td>v{policy.version}</td><td>{policy.expiry_mode === 'REQUIRED' ? `${policy.min_remaining_days} ngày` : 'Không áp dụng hạn dùng'}</td><td>{dateLabel(policy.effective_from)}<small>Đến {policy.effective_until ? dateLabel(policy.effective_until) : 'khi hết hiệu lực'}</small></td><td>{documentList(policy.required_document_types)}</td></tr>)}</tbody></table></div> : <Empty title="Chưa có chính sách QC" />}</section>
    <PolicyReplacement controller={c} />
    <section className="qcw-panel"><div className="qcw-section-heading"><div><small>BẢO TOÀN HỒ SƠ</small><h3>Giữ bằng chứng & thời hạn bổ sung</h3></div></div>
      <label className="qcw-field"><span>Chọn hồ sơ bằng chứng</span><select value={c.value('retention-evidence')} onChange={event => c.set('retention-evidence', event.target.value)}><option value="">Chọn bằng chứng để quản lý lưu trữ</option>{c.data.evidence.map(item => <option key={item.id} value={item.id}>#{item.id} · {evidenceLabel(item.purpose)} · {item.name}</option>)}</select></label>
      {selectedEvidence && <form className="qcw-form" onSubmit={event => { event.preventDefault(); void c.action('set_evidence_retention', { evidence_id: selectedEvidence.id, hold: c.value(`hold-${selectedEvidence.id}`, String(selectedEvidence.retention_hold)) === 'true', reason: c.value(`hold-reason-${selectedEvidence.id}`), retain_until: c.value(`hold-until-${selectedEvidence.id}`, selectedEvidence.retain_until || '') || null }, 'Đã cập nhật yêu cầu lưu trữ bằng chứng; không xóa tệp.') }}>
        <div className="qcw-callout">{selectedEvidence.retention_hold ? 'Đang có cờ giữ lưu trữ' : 'Lưu theo chính sách'}<p>{selectedEvidence.retention_reason || 'Chưa có yêu cầu bổ sung.'}</p></div>
        <label className="qcw-toggle"><input type="checkbox" disabled={c.busy} checked={c.value(`hold-${selectedEvidence.id}`, String(selectedEvidence.retention_hold)) === 'true'} onChange={event => c.set(`hold-${selectedEvidence.id}`, String(event.target.checked))} />Giữ hồ sơ do tranh chấp / yêu cầu lưu lâu hơn</label>
        <Field label="Lý do cập nhật lưu trữ" required disabled={c.busy} value={c.value(`hold-reason-${selectedEvidence.id}`)} onChange={event => c.set(`hold-reason-${selectedEvidence.id}`, event.target.value)} />
        <Field label="Lưu ít nhất đến · ISO có múi giờ (tùy chọn)" disabled={c.busy} placeholder="2028-01-01T00:00:00+07:00" value={c.value(`hold-until-${selectedEvidence.id}`, selectedEvidence.retain_until || '')} onChange={event => c.set(`hold-until-${selectedEvidence.id}`, event.target.value)} />
        <div><button className="qcw-button qcw-button--primary" disabled={c.busy}>Cập nhật lưu trữ</button></div>
      </form>}
    </section>
  </>
}
