import { useEffect, useRef, useState } from 'react'
import type { Confirmation, Controller, Drafts, Part, QCData } from './qc/types'
import { checkChanges, dateLabel, lotState, lotStates, postQC, QCRequestError, quantity, readQC, responseBody, saveChecksSequentially, units } from './qc/workflow'
import { Badge, ConfirmDialog, Empty, QCIcon, Tabs } from './qc/Controls'
import LotDetail from './qc/LotDetail'
import Settings from './qc/Settings'
import WorkQueue from './qc/WorkQueue'
import { clearPolicyDraft, existingPolicy, policyAcknowledged } from './qc/policyDraft'
import { appendFiles, issue, updateFile, type Queues } from './qc/pendingEvidence'
import './qc/qc.css'

type LoadState = 'loading' | 'ready' | 'error' | 'forbidden'

export default function QCPage({ csrfToken }: { csrfToken: string }) {
  const [data, setData] = useState<QCData | null>(null)
  const [loadState, setLoadState] = useState<LoadState>('loading')
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [updated, setUpdated] = useState<Date | null>(null)
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const [view, setView] = useState('overview')
  const [query, setQuery] = useState('')
  const [selectedLot, setSelectedLot] = useState<number | null>(null)
  const [drafts, setDrafts] = useState<Drafts>({})
  const [policyProduct, selectPolicyProduct] = useState<Controller['policyProduct']>(null)
  const [policyRevision, setPolicyRevision] = useState(0)
  const [files, setFiles] = useState<Queues>({})
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)
  const [progress, setProgress] = useState<{ partId: number; done: number; total: number } | null>(null)
  const value = (key: string, fallback = '') => drafts[key] ?? fallback
  const set = (key: string, next: string) => setDrafts(current => ({ ...current, [key]: next }))

  function readFailure(cause: unknown) {
    const forbidden = cause instanceof QCRequestError && [401, 403].includes(cause.status)
    if (forbidden) setData(null)
    setLoadState(forbidden ? 'forbidden' : 'error')
    setLoadError(cause instanceof Error ? cause.message : 'Không kết nối được hồ sơ QC.')
  }
  useEffect(() => {
    const abort = new AbortController()
    readQC(abort.signal, query).then(result => { if (!abort.signal.aborted) { setData(result); setLoadState('ready'); setUpdated(new Date()) } })
      .catch(cause => { if (!abort.signal.aborted) readFailure(cause) })
    return () => abort.abort()
  }, [query])

  async function reload() {
    setLoadState('loading'); setLoadError('')
    try { setData(await readQC(AbortSignal.timeout(30000), query)); setLoadState('ready'); setUpdated(new Date()); return true }
    catch (cause) { readFailure(cause); return false }
  }
  async function action(name: string, payload: Record<string, unknown>, message: string) {
    if (lock.current || loadState !== 'ready') return false
    lock.current = true; setBusy(true); setProgress(null); setError(''); setNotice('')
    const creating = name === 'create_policy' && !payload.replaces_policy_id
    try {
      if (creating && data) {
        const existing = existingPolicy(data.policies, payload)
        if (existing) {
          setError(`Đã có chính sách #${existing.id} cùng phạm vi và ngày bắt đầu. Kiểm tra danh sách trước khi tạo bản khác.`)
          return false
        }
      }
      const result = await postQC(name, payload, csrfToken)
      if (creating) {
        if (!policyAcknowledged(result)) throw new Error('Chưa xác định được phiên bản.')
        message = `Đã tạo chính sách QC #${result.id} cho ${payload.sku || payload.group_code} từ ${dateLabel(String(payload.effective_from))}.`
        setDrafts(clearPolicyDraft)
        selectPolicyProduct(null)
        setPolicyRevision(n => n + 1)
      }
      setNotice(message)
      const refreshed = await reload()
      if (!refreshed && !creating) setNotice(`${message} Chưa làm mới được dữ liệu; hãy tải lại trước thao tác tiếp theo.`)
      return true // POST was acknowledged even if the follow-up GET failed.
    } catch (cause) {
      if (creating && (!(cause instanceof QCRequestError) || cause.status >= 500 || cause.status === 408)) {
        setError('Chưa xác nhận được kết quả. Đang đối chiếu danh sách chính sách…')
        const refreshed = await reload()
        setError(refreshed
          ? 'Chưa xác nhận được kết quả gửi. Đã tải lại danh sách. Kiểm tra phạm vi và ngày bắt đầu trước khi thử lại.'
          : 'Chưa xác nhận được kết quả. Bấm Làm mới để đối chiếu trước khi thử lại.')
      } else setError(cause instanceof Error ? cause.message : 'Không ghi được thao tác.')
      return false
    }
    finally { lock.current = false; setBusy(false) }
  }
  async function addFiles(key: string, chosen: File[]) {
    if (lock.current || !chosen.length) return
    lock.current = true
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const current = files[key] ?? []
      const next = await appendFiles(current, chosen)
      setFiles(all => ({ ...all, [key]: next }))
      if (next.length < current.length + chosen.length) setNotice('Đã bỏ qua tệp trùng tên và nội dung trong danh sách chờ.')
    } catch {
      setError('Không đọc được tệp vừa chọn. Danh sách trước đó vẫn được giữ.')
    } finally { lock.current = false; setBusy(false) }
  }

  function removeFile(key: string, id: string) {
    if (!lock.current) setFiles(all => updateFile(all, key, id))
  }

  async function upload(key: string, payload: Record<string, string>) {
    const pending = files[key] ?? []
    const limit = data?.evidence_config?.max_file_bytes
    if (lock.current || loadState !== 'ready' || !limit || !pending.length ||
        pending.some(item => item.uncertain || issue(item.file, limit))) return false
    lock.current = true; setBusy(true); setProgress(null); setError(''); setNotice('')
    let saved = 0
    let uncertain = false
    try {
      for (const { file, id } of pending) {
        const form = new FormData()
        Object.entries(payload).forEach(([name, field]) => form.set(name, field))
        form.set('file', file)
        try {
          const response = await fetch('/api/inventory/qc/evidence/', {
            method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrfToken },
            signal: AbortSignal.timeout(60000), body: form,
          })
          const result = await responseBody(response)
          if (response.status !== 201 || !Number.isSafeInteger(result.id) || Number(result.id) <= 0) throw new Error()
        } catch (cause) {
          uncertain = !(cause instanceof QCRequestError) || cause.status >= 500 || cause.status === 408
          if (uncertain) setFiles(all => updateFile(all, key, id, true))
          setError(`${file.name} — ${uncertain ? 'Chưa xác nhận được kết quả. Kiểm tra hồ sơ trước khi chọn lại.' : cause instanceof Error ? cause.message : 'Không tải được tệp.'}`)
          break
        }
        setFiles(all => updateFile(all, key, id))
        saved++
      }
      if (saved) setNotice(`Đã lưu ${saved}/${pending.length} tệp bằng chứng.`)
      if (saved || uncertain) await reload()
      return saved === pending.length
    } finally { lock.current = false; setBusy(false) }
  }
  async function saveChecklist(part: Part) {
    if (lock.current || !data || loadState !== 'ready') return
    let changes
    try { changes = checkChanges(part, data.criteria, drafts) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Checklist chưa hợp lệ.'); return }
    if (!changes.length) { setNotice('Không có thay đổi cần lưu. Mục chưa kiểm tra vẫn để trống.'); return }
    lock.current = true; setBusy(true); setError(''); setNotice(''); setProgress({ partId: part.id, done: 0, total: changes.length })
    try {
      const result = await saveChecksSequentially(changes, async change => { await postQC('save_check', { part_id: part.id, ...change }, csrfToken) }, (change, done) => {
        // Update only rows explicitly acknowledged by the server. No optimistic PASS.
        setData(current => current && ({ ...current, lots: current.lots.map(lot => ({ ...lot, parts: lot.parts.map(item => item.id !== part.id ? item : ({ ...item, checks: [...item.checks.filter(check => check.criterion !== change.criterion), { ...change, checked_by: '' }] })) })) }))
        setDrafts(current => { const next = { ...current }; delete next[`check-${part.id}-${change.criterion}-result`]; delete next[`check-${part.id}-${change.criterion}-note`]; return next })
        setProgress({ partId: part.id, done, total: changes.length })
      })
      setNotice(`Đã xác nhận lưu ${result.confirmed.length}/${changes.length} tiêu chí của phần #${part.id}.`)
      if (result.failed) setError(`${result.error} Các mục đã lưu được giữ; mục lỗi và các mục chưa gửi vẫn còn bản nháp.`)
      await reload()
    } finally { lock.current = false; setBusy(false) }
  }
  function openLot(id: number) { setSelectedLot(id); setView('lot'); setError(''); setNotice('') }

  const allowed = (code: string) => !!data?.actions.includes(code)
  const header = <header className={`qcw-header ${view === 'lot' ? 'qcw-header--detail' : ''}`}><div><div className="qcw-eyebrow">QUẢN LÝ KHO / KIỂM TRA CHẤT LƯỢNG</div><h1>Trung tâm kiểm soát QC</h1><p>Theo dõi lô nhận, kiểm tra chất lượng và giải phóng hàng đủ điều kiện.</p></div><div className="qcw-header-actions">{data && <Badge tone="success"><span className="qcw-dot" />{data.location_code}</Badge>}<button className="qcw-button" disabled={busy || loadState === 'loading'} onClick={() => void reload()}><QCIcon name="refresh" size={16} />Làm mới</button></div></header>
  if (!data) return <div className="qc-workspace">{header}<section className="qcw-panel">{loadState === 'loading' ? <div className="qcw-loading" role="status"><span className="qcw-spinner" /><h2>Đang tải hồ sơ QC</h2><p>Đang kiểm tra quyền và đồng bộ dữ liệu theo kho.</p><div className="qcw-skeleton" /><div className="qcw-skeleton" /></div> : <><Empty title={loadState === 'forbidden' ? 'Chưa có quyền truy cập hồ sơ QC' : 'Chưa tải được dữ liệu QC'}>{loadState === 'forbidden' ? 'Kiểm tra phiên đăng nhập và quyền được cấp tại điểm tồn.' : 'Kiểm tra kết nối localhost rồi thử lại.'}</Empty>{notice && <p role="status">{notice}</p>}<p className="qcw-state-error" role="alert">{loadError}</p><div className="qcw-centered"><button className="qcw-button qcw-button--primary" onClick={() => void reload()}>Thử tải lại</button></div></>}</section></div>

  const controller: Controller = { policyProduct, selectPolicyProduct, policyRevision, data, busy: busy || loadState !== 'ready', drafts, value, set, allowed, action, confirm: next => { setError(''); setConfirmation(next) }, files, addFiles, removeFile, upload }
  const lot = data.lots.find(item => item.lot_id === selectedLot)
  const filtered = data.lots.filter(item => {
    return (!value('list-state') || lotState(item, data) === value('list-state')) && (!value('list-expiry') || (value('list-expiry') === 'missing' ? !item.effective_expires_on && item.policy?.expiry_mode !== 'NOT_APPLICABLE' : !!item.effective_expires_on || item.policy?.expiry_mode === 'NOT_APPLICABLE'))
  })
  const pageSize = Number(value('list-size', '10')), pages = Math.max(1, Math.ceil(filtered.length / pageSize)), page = Math.min(pages, Number(value('list-page', '1')))
  const pendingWork = data.discrepancies.filter(item => !item.resolved_by).length + data.verifications.filter(item => item.accepted === null).length + data.exceptions.filter(item => item.approved === null).length
  function search(next: string) {
    set('list-page', '1')
    if (next === query) {
      void reload()
      return
    }
    setLoadState('loading')
    setLoadError('')
    setQuery(next)
  }

  function resetFilters() {
    set('list-query', '')
    set('list-state', '')
    set('list-expiry', '')
    search('')
  }
  return <div className="qc-workspace">
    {header}
    <div className="qcw-feedback" aria-live="polite">
      {notice && <div className="qcw-message qcw-message--success" role="status"><QCIcon name="check" size={18} /><span>{notice}</span><button aria-label="Đóng thông báo" onClick={() => setNotice('')}><QCIcon name="close" size={15} /></button></div>}
      {error && !confirmation && <div className="qcw-message qcw-message--error" role="alert"><QCIcon name="alert" size={18} /><span>{error}</span><button aria-label="Đóng lỗi thao tác" onClick={() => setError('')}><QCIcon name="close" size={15} /></button></div>}
      {loadState === 'error' && <div className="qcw-message qcw-message--error" role="alert">{loadError} Dữ liệu dưới đây chưa được đồng bộ. Bấm Làm mới để tải lại danh sách trước khi tiếp tục.</div>}
      {loadState === 'loading' && <div className="qcw-message" role="status"><span className="qcw-spinner" />Đang đồng bộ dữ liệu QC…</div>}
      {busy && progress && <div className="qcw-message" role="status">Đang lưu checklist phần #{progress.partId}: {progress.done}/{progress.total} tiêu chí đã được xác nhận.</div>}
    </div>
    {view !== 'lot' && <Tabs label="Không gian QC" current={view} onChange={setView} items={[{ id: 'overview', label: 'Tổng quan lô hàng' }, { id: 'queue', label: 'Hồ sơ & phê duyệt', count: pendingWork }, ...(allowed('inventory.qc.configure') ? [{ id: 'settings', label: 'Cấu hình QC' }] : [])]} />}
    {view === 'overview' && <>
      <div className="qcw-stats">{[
        { label: 'Lô đang theo dõi', value: data.lots.length, icon: 'box', tone: 'green', caption: 'Trong phạm vi kho được cấp quyền' },
        { label: 'Lô chưa hoàn tất QC', value: data.lots.filter(item => units(item.quarantined) > 0n).length, icon: 'clock', tone: 'amber', caption: 'Còn lượng hàng đang cách ly' },
        { label: 'Sai lệch chờ xử lý', value: data.discrepancies.filter(item => !item.resolved_by).length, icon: 'alert', tone: 'orange', caption: 'Cần người có quyền xác nhận' },
        { label: 'Lô đã hoàn tất', value: data.lots.filter(item => lotState(item, data) === 'released').length, icon: 'check', tone: 'blue', caption: 'Toàn bộ lượng nhận đã giải phóng' },
      ].map(item => <div key={item.label} className="qcw-stat"><div><span>{item.label}</span><strong>{item.value}</strong><small>{item.caption}</small></div><span className={`qcw-stat-icon is-${item.tone}`}><QCIcon name={item.icon} size={23} /></span></div>)}</div>
      <section className="qcw-panel qcw-list-panel"><div className="qcw-section-heading"><div><h2>Danh sách lô nhận hàng</h2><p>Mở một lô để kiểm tra hồ sơ, checklist và ra quyết định.</p></div><Badge>{filtered.length} lô</Badge></div>
        <form className="qcw-toolbar qcw-filters" onSubmit={event => { event.preventDefault(); search(value('list-query').trim()) }}>
          <label className="qcw-search"><QCIcon name="search" size={18} /><input type="search" maxLength={255} aria-label="Tìm kiếm lô QC"
            placeholder="SKU, tên hàng, mã lô hoặc phiếu nhận" value={value('list-query')} onChange={event => set('list-query', event.target.value)} /></label>
          <button className="qcw-button qcw-button--primary" disabled={busy || loadState === 'loading'}>Tìm lô</button>
          <label className="qcw-field"><span>Trạng thái QC</span><select value={value('list-state')} onChange={event => { set('list-state', event.target.value); set('list-page', '1') }}><option value="">Tất cả trạng thái</option>{Object.entries(lotStates).map(([code, text]) => <option key={code} value={code}>{text}</option>)}</select></label>
          <label className="qcw-field"><span>Dữ liệu hạn dùng</span><select value={value('list-expiry')} onChange={event => { set('list-expiry', event.target.value); set('list-page', '1') }}><option value="">Tất cả lô</option><option value="missing">Chưa xác minh hạn</option><option value="known">Đã có thông tin hạn</option></select></label>
          {(query || value('list-state') || value('list-expiry')) && <button type="button" className="qcw-text-button" disabled={busy || loadState === 'loading'} onClick={resetFilters}>Xóa bộ lọc</button>}
        </form>
        {loadState === 'loading' ? <p role="status">Đang tải lô từ Kho…</p> : loadState !== 'ready' ? null : filtered.length ? <div className="qcw-table-wrap"><table className="qcw-table qcw-lot-table"><thead><tr><th>SKU / hàng hóa</th><th>Lô / phiếu nhận</th><th className="qcw-number">Thực nhận sau kiểm đếm</th><th className="qcw-number">Cách ly</th><th>Hạn sử dụng</th><th>Trạng thái QC</th><th><span className="qcw-sr-only">Mở hồ sơ</span></th></tr></thead><tbody>{filtered.slice((page - 1) * pageSize, page * pageSize).map(item => {
          const state = lotState(item, data)
          return <tr key={item.lot_id}><td><div className="qcw-product-cell"><span className="qcw-product-icon"><QCIcon name="box" /></span><div><strong>{item.sku}</strong><small>{item.product_name}</small></div></div></td><td><strong>{item.effective_lot_code || `Lô nội bộ #${item.lot_id}`}</strong><small>{item.receipt_code}</small></td><td className="qcw-number">{quantity(item.net_received)}</td><td className="qcw-number"><strong className="is-amber">{quantity(item.quarantined)}</strong></td><td>{item.policy?.expiry_mode === 'NOT_APPLICABLE' ? <span className="qcw-muted">Không áp dụng</span> : item.effective_expires_on ? dateLabel(item.effective_expires_on) : <Badge tone="warning">Chưa xác minh</Badge>}</td><td><Badge tone={state === 'released' ? 'success' : state === 'partial' || state === 'review' ? 'info' : state === 'discrepancy' || state === 'rejected' ? 'warning' : 'neutral'}>{lotStates[state]}</Badge></td><td><button className="qcw-button qcw-button--quiet" aria-label={`Mở hồ sơ lô #${item.lot_id}`} onClick={() => openLot(item.lot_id)}>Mở hồ sơ<QCIcon name="arrow" size={16} /></button></td></tr>
        })}</tbody></table></div> : <Empty title={query || data.lots.length ? 'Không có lô phù hợp bộ lọc' : 'Chưa có lô nhận hàng để kiểm tra'}>{query || data.lots.length ? <button className="qcw-text-button" onClick={resetFilters}>Xóa bộ lọc để xem lại danh sách</button> : 'Lô mới sẽ xuất hiện khi phiếu nhận được ghi nhận tại kho trung tâm.'}</Empty>}
        <footer className="qcw-pagination"><span>{filtered.length ? `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, filtered.length)} / ${filtered.length} lô` : '0 lô'}</span><label>Hiển thị<select aria-label="Số lô mỗi trang" value={pageSize} onChange={event => { set('list-size', event.target.value); set('list-page', '1') }}>{[10, 20, 50].map(size => <option key={size} value={size}>{size} lô</option>)}</select></label><div><button className="qcw-button" disabled={page <= 1} onClick={() => set('list-page', String(page - 1))}>← Trước</button><span>{page}/{pages}</span><button className="qcw-button" disabled={page >= pages} onClick={() => set('list-page', String(page + 1))}>Sau →</button></div></footer>
      </section>
      <div className="qcw-footnote"><span className="qcw-dot" />Đã tải {data.lots.length} / {data.matching_lots} lô {query ? 'khớp từ khóa' : 'tại kho trung tâm'}.
        {data.matching_lots > data.lots.length && <span>Thu hẹp từ khóa để xem các lô khác.</span>}{updated && <span>Cập nhật {updated.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' })} · giờ Việt Nam</span>}</div>
    </>}
    {view === 'lot' && (lot ? <LotDetail controller={controller} lot={lot} onBack={() => setView('overview')} onSave={part => void saveChecklist(part)} progress={busy ? progress : null} /> : <section className="qcw-panel"><Empty title="Lô không còn trong dữ liệu hiện tại">Bản nháp vẫn được giữ trong phiên này. <button className="qcw-text-button" onClick={() => setView('overview')}>Về danh sách</button></Empty></section>)}
    {view === 'queue' && <WorkQueue controller={controller} />}
    {view === 'settings' && <Settings controller={controller} />}
    {confirmation && <ConfirmDialog confirmation={confirmation} busy={busy} error={error} onCancel={() => setConfirmation(null)} onConfirm={() => { const request = confirmation; void action(request.action, request.payload, request.action === 'decide_part' ? request.payload.outcome === 'RELEASE' ? 'Đã giải phóng phần hàng đạt đủ điều kiện.' : 'Đã ghi nhận Không đạt. Hàng tiếp tục cách ly.' : 'Đã ghi nhận quyết định và lưu dấu vết xử lý.').then(saved => { if (saved) setConfirmation(null) }) }} />}
  </div>
}
