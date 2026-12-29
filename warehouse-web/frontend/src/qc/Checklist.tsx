import type { Controller, Lot, Part } from './types'
import { Badge, QCIcon } from './Controls'
import { criterionLabels, resultLabels } from './workflow'

export default function Checklist({ controller: c, lot, part, onSave, progress, onEvidence }: { controller: Controller; lot: Lot; part: Part; onSave: (part: Part) => void; progress: { partId: number; done: number; total: number } | null; onEvidence: () => void }) {
  const editable = (c.allowed('inventory.qc.checklist') || c.allowed('inventory.qc.check')) && part.status === 'PENDING'
  const completed = c.data.criteria.filter(code => part.checks.some(check => check.criterion === code && check.note.trim())).length
  const dirty = c.data.criteria.filter(code => {
    const key = `check-${part.id}-${code}`, saved = part.checks.find(check => check.criterion === code)
    return (c.drafts[`${key}-result`] !== undefined && c.drafts[`${key}-result`] !== (saved?.result || '')) || (c.drafts[`${key}-note`] !== undefined && c.drafts[`${key}-note`] !== (saved?.note || ''))
  }).length
  const hasFailure = c.data.criteria.some(code => c.value(`check-${part.id}-${code}-result`, part.checks.find(check => check.criterion === code)?.result || '') === 'FAIL')
  const hasDefectProof = c.data.evidence.some(item => item.part_id === part.id && item.purpose === 'DEFECT')
  return <section className="qcw-panel">
    <div className="qcw-section-heading"><div><small>KIỂM TRA TỪNG TIÊU CHÍ</small><h2>Checklist · phần #{part.id}</h2><p>Ghi chú từng tiêu chí hoặc dùng ghi chú chung cho mục đạt. Bổ sung bằng chứng lỗi khi không đạt. Chọn Lưu checklist để ghi kết quả.</p></div><Badge tone={completed === c.data.criteria.length ? 'success' : 'neutral'}>{completed}/{c.data.criteria.length} đã ghi</Badge></div>
    <div className="qcw-progress" aria-label="Tiến độ checklist đã lưu"><progress max={c.data.criteria.length || 1} value={completed} /><span>{Math.round(completed * 100 / (c.data.criteria.length || 1))}% hoàn thành</span></div>
    {!editable && <div className="qcw-callout">{part.status === 'PENDING' ? 'Bạn đang xem checklist. Chỉ người có quyền QC mới được ghi kết quả.' : 'Phần hàng đã có quyết định. Checklist được giữ để truy vết.'}</div>}
    {editable && <div className="qcw-common-note"><label className="qcw-field"><span>Ghi chú kiểm tra chung cho các mục Đạt</span><textarea rows={2} disabled={c.busy} aria-describedby={`qc-note-help-${part.id}`} placeholder="Nhập ghi chú thực tế; dùng cho các mục Đạt chưa có ghi chú riêng." value={c.value(`common-${part.id}`)} onChange={event => c.set(`common-${part.id}`, event.target.value)} /></label><p id={`qc-note-help-${part.id}`} className="qcw-muted">Mỗi tiêu chí vẫn cần ghi chú. Mục Không đạt / Không áp dụng phải có giải thích riêng.</p></div>}
    {hasFailure && !hasDefectProof && editable && <div className="qcw-callout qcw-callout--warning"><strong>Cần bằng chứng cho phần hàng Không đạt</strong><p>Tải ảnh hoặc tài liệu trước khi lưu tiêu chí lỗi.</p><button className="qcw-button" type="button" onClick={onEvidence}><QCIcon name="upload" size={15} />Bổ sung bằng chứng lỗi</button></div>}
    <div className="qcw-checklist">{c.data.criteria.map((code, index) => {
      const saved = part.checks.find(check => check.criterion === code), key = `check-${part.id}-${code}`
      const result = c.value(`${key}-result`, saved?.result || ''), note = c.value(`${key}-note`, saved?.note || '')
      const allowNA = !!lot.policy?.na_allowed.includes(code) && !['SKU', 'QUANTITY', 'DOCUMENT'].includes(code) && !(code === 'EXPIRY' && lot.policy?.expiry_mode === 'REQUIRED')
      const noteOpen = result === 'FAIL' || result === 'NA' || c.value(`${key}-note-open`) === 'yes'
      const changed = (c.drafts[`${key}-result`] !== undefined && result !== (saved?.result || '')) || (c.drafts[`${key}-note`] !== undefined && note !== (saved?.note || ''))
      return <div key={code} className={`qcw-criterion ${result === 'FAIL' ? 'has-failure' : ''}`}>
        <div className="qcw-criterion-main"><span className="qcw-criterion-number">{String(index + 1).padStart(2, '0')}</span><div><strong>{criterionLabels[code] || code}</strong><small>{changed ? 'Bản nháp chưa lưu' : saved ? `${resultLabels[saved.result]} · đã ghi${saved.checked_by ? ` bởi ${saved.checked_by}` : ''}` : 'Chưa kiểm tra'}</small>{note && !noteOpen && <p className="qcw-saved-note">{note}</p>}</div></div>
        {editable ? <div className="qcw-result-options" role="group" aria-label={`Kết quả ${criterionLabels[code] || code}`}>{(['PASS', 'FAIL', 'NA'] as const).map(value => <button key={value} type="button" aria-pressed={result === value} disabled={c.busy || (value === 'NA' && !allowNA)} title={value === 'NA' && !allowNA ? 'Chính sách không cho phép Không áp dụng với tiêu chí này.' : undefined} className={result === value ? `is-${value.toLowerCase()}` : ''} onClick={() => c.set(`${key}-result`, !saved && result === value ? '' : value)}><span aria-hidden="true">{value === 'PASS' ? '✓' : value === 'FAIL' ? '×' : '—'}</span>{resultLabels[value]}</button>)}</div> : <Badge tone={saved?.result === 'PASS' ? 'success' : saved?.result === 'FAIL' ? 'danger' : 'neutral'}>{saved ? resultLabels[saved.result] : 'Chưa kiểm tra'}</Badge>}
        {editable && result && <div className="qcw-criterion-note">{noteOpen ? <label className="qcw-field"><span>{result === 'PASS' ? 'Ghi chú riêng' : 'Giải thích / lý do bắt buộc'}</span><textarea aria-label={`Ghi chú ${criterionLabels[code] || code} phần ${part.id}`} disabled={c.busy} rows={2} value={note} onChange={event => c.set(`${key}-note`, event.target.value)} /></label> : <button type="button" className="qcw-text-button" onClick={() => c.set(`${key}-note-open`, 'yes')}>+ Ghi chú riêng</button>}</div>}
      </div>
    })}</div>
    {editable && <div className="qcw-checklist-footer"><div><strong>{dirty ? `${dirty} tiêu chí có thay đổi` : 'Không có thay đổi chưa lưu'}</strong><small>{progress?.partId === part.id && c.busy ? `Đã xác nhận ${progress.done}/${progress.total} tiêu chí…` : 'Lưu lần lượt từng tiêu chí. Nếu có lỗi, các mục đã ghi vẫn được giữ.'}</small></div><div className="qcw-actions"><button className="qcw-button" disabled={c.busy || !dirty} onClick={() => { c.data.criteria.forEach(code => { const saved = part.checks.find(check => check.criterion === code); c.set(`check-${part.id}-${code}-result`, saved?.result || ''); c.set(`check-${part.id}-${code}-note`, saved?.note || '') }); c.set(`common-${part.id}`, '') }}>Hoàn tác bản nháp</button><button className="qcw-button qcw-button--primary" disabled={c.busy || !dirty} onClick={() => onSave(part)}><QCIcon name="check" size={17} />{c.busy && progress?.partId === part.id ? 'Đang lưu…' : 'Lưu checklist'}</button></div></div>}
  </section>
}
