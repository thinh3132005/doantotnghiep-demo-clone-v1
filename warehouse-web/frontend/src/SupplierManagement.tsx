import { useEffect, useState, type FormEvent } from 'react'
import { CatalogPagination } from './catalog/CatalogLookup'
import { catalogRowNumber } from './catalog/lookup'
import { supplierRequest, supplierUrl, type Supplier } from './catalog/suppliers'

type SupplierForm = Supplier & { reason: string }
type Page<T> = { results: T[]; page: number; pages: number; count: number }
type Listing = Page<Supplier> & { can_manage: boolean }
type Change = { id: number; action: string; at: string; actor: string; reason: string; before: Partial<Supplier>; after: Supplier }
type Detail = Supplier & { code_locked: boolean; revision: string; history: Page<Change> }

const emptyForm: SupplierForm = {
  code: '', name: '', contact_name: '', email: '', phone: '', address: '', is_active: true, reason: '',
}
const fields: { key: keyof Supplier; label: string }[] = [
  { key: 'code', label: 'Mã' }, { key: 'name', label: 'Tên' }, { key: 'contact_name', label: 'Người liên hệ' },
  { key: 'email', label: 'Email' }, { key: 'phone', label: 'Điện thoại' },
  { key: 'address', label: 'Địa chỉ' }, { key: 'is_active', label: 'Trạng thái' },
]

function display(value: string | boolean | undefined) {
  if (typeof value === 'boolean') return value ? 'Đang hoạt động' : 'Ngừng hoạt động'
  return value || '—'
}

function message(cause: unknown) {
  return cause instanceof Error ? cause.message : 'Không thể tải dữ liệu nhà cung cấp.'
}

function detailUrl(code: string) {
  return `${supplierUrl}${encodeURIComponent(code)}/`
}

export default function SupplierManagement({ csrfToken }: { csrfToken: string }) {
  const [draftQuery, setDraftQuery] = useState('')
  const [filter, setFilter] = useState({ q: '', status: 'all', page: 1 })
  const [version, setVersion] = useState(0)
  const [listing, setListing] = useState<Listing | null>(null)
  const [listError, setListError] = useState('')
  const [selectedCode, setSelectedCode] = useState('')
  const [historyPage, setHistoryPage] = useState(1)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [detailError, setDetailError] = useState('')
  const [form, setForm] = useState<SupplierForm | null>(null)
  const [editingCode, setEditingCode] = useState<string | null>(null)
  const [editingRevision, setEditingRevision] = useState<string | null>(null)
  const [originalForm, setOriginalForm] = useState<SupplierForm | null>(null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [notice, setNotice] = useState('')
  const dirty = Boolean(form && originalForm && (form.reason || fields.some(({ key }) => form[key] !== originalForm[key])))

  useEffect(() => {
    if (!dirty) return
    function preventDiscard(event: BeforeUnloadEvent) { event.preventDefault() }
    window.addEventListener('beforeunload', preventDiscard)
    return () => window.removeEventListener('beforeunload', preventDiscard)
  }, [dirty])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const params = new URLSearchParams({ ...filter, page: String(filter.page) })
    supplierRequest<Listing>(`${supplierUrl}?${params}`, { signal })
      .then(result => { if (!signal.aborted) setListing(result) })
      .catch(cause => { if (!signal.aborted) setListError(message(cause)) })
    return () => controller.abort()
  }, [filter, version])

  useEffect(() => {
    if (!selectedCode) return
    const controller = new AbortController()
    supplierRequest<Detail>(`${detailUrl(selectedCode)}?history_page=${historyPage}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setDetail(result) })
      .catch(cause => { if (!controller.signal.aborted) setDetailError(message(cause)) })
    return () => controller.abort()
  }, [selectedCode, historyPage, version])

  function filterList(next: typeof filter) {
    setFilter(next)
    setListing(null)
    setListError('')
  }

  function view(code: string) {
    setSelectedCode(code)
    setHistoryPage(1)
    setDetail(null)
    setDetailError('')
    setForm(null)
    setVersion(current => current + 1)
  }

  function beginForm(supplier?: Detail) {
    if (!canDiscard()) return
    const next = supplier ? { ...supplier, reason: '' } : { ...emptyForm }
    setEditingCode(supplier?.code ?? null)
    setEditingRevision(supplier?.revision ?? null)
    setForm(next)
    setOriginalForm(next)
    setSaveError('')
    setNotice('')
  }

  function canDiscard() {
    return !dirty || window.confirm('Bỏ các thay đổi nhà cung cấp chưa lưu?')
  }

  function closeForm() {
    if (canDiscard()) setForm(null)
  }

  function setField<K extends keyof SupplierForm>(field: K, value: SupplierForm[K]) {
    setForm(current => current ? { ...current, [field]: value } : current)
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!form || saving) return
    setSaving(true)
    setSaveError('')
    setNotice('')
    const { code, name, contact_name, email, phone, address, is_active, reason } = form
    try {
      const saved = await supplierRequest<Supplier>(editingCode ? detailUrl(editingCode) : supplierUrl, {
        method: editingCode ? 'PUT' : 'POST',
        headers: {
          'Content-Type': 'application/json', 'X-CSRFToken': csrfToken,
          ...(editingRevision ? { 'If-Match': editingRevision } : {}),
        },
        body: JSON.stringify({ code, name, contact_name, email, phone, address, is_active, reason }),
      })
      view(saved.code)
      setListError('')
      setNotice(editingCode ? 'Đã lưu thay đổi nhà cung cấp.' : 'Đã tạo nhà cung cấp.')
    } catch (cause) {
      setSaveError(message(cause))
    } finally {
      setSaving(false)
    }
  }

  return <>
    <section className="surface-panel access-panel" aria-label="Quản lý nhà cung cấp">
      <div className="panel-title">
        <div><p className="section-kicker">DANH MỤC KHO</p><h2>Nhà cung cấp</h2></div>
        {listing?.can_manage && <button className="primary-button" type="button" disabled={saving} onClick={() => beginForm()}>Thêm nhà cung cấp</button>}
      </div>
      {listing && !listing.can_manage && <p>Tài khoản có quyền tra cứu nhà cung cấp. Để thêm mới, cần quyền lập đơn mua hàng.</p>}
      {notice && <p className="access-success" role="status">{notice}</p>}
      <form className="po-form catalog-search" onSubmit={event => { event.preventDefault(); filterList({ ...filter, q: draftQuery.trim(), page: 1 }) }}>
        <label>Tìm nhà cung cấp<input type="search" maxLength={255} placeholder="Mã hoặc tên" value={draftQuery} onChange={event => setDraftQuery(event.target.value)} /></label>
        <label>Trạng thái danh sách<select value={filter.status} onChange={event => filterList({ ...filter, status: event.target.value, page: 1 })}>
          <option value="all">Tất cả</option><option value="active">Đang hoạt động</option><option value="inactive">Ngừng hoạt động</option>
        </select></label>
        <button className="secondary-button" type="submit">Tìm kiếm</button>
      </form>
      {listError ? <p className="alert-message" role="alert">{listError}</p> : !listing ? <p role="status">Đang tải danh sách…</p>
        : listing.count === 0 ? <p className="lot-empty">Không tìm thấy nhà cung cấp.</p> : <>
          <div className="catalog-table-wrap"><table className="catalog-table">
            <thead><tr><th scope="col">STT</th><th scope="col">Mã</th><th scope="col">Nhà cung cấp</th><th scope="col">Liên hệ</th><th scope="col">Trạng thái</th><th scope="col">Thao tác</th></tr></thead>
            <tbody>{listing.results.map((item, index) => <tr key={item.code}>
              <td>{catalogRowNumber(listing.page, index)}</td><td><strong>{item.code}</strong></td><td>{item.name}</td><td>{item.contact_name || item.email || item.phone || '—'}</td>
              <td><span className={`soft-badge${item.is_active ? '' : ' is-muted'}`}>{display(item.is_active)}</span></td>
              <td><button className="secondary-button" type="button" disabled={saving} aria-label={`Xem ${item.code}`} onClick={() => { if (canDiscard()) view(item.code) }}>Chi tiết</button></td>
            </tr>)}</tbody>
          </table></div>
          <CatalogPagination {...listing} onPage={page => filterList({ ...filter, page })} />
        </>}
    </section>

    {selectedCode && <section className="surface-panel access-panel" aria-label="Hồ sơ nhà cung cấp">
      <div className="panel-title">
        <h2>{detail ? `${detail.code} · ${detail.name}` : selectedCode}</h2>
        <div className="catalog-field">
          {detail && listing?.can_manage && <button className="primary-button" type="button" disabled={saving} onClick={() => beginForm(detail)}>Chỉnh sửa</button>}
          <button className="secondary-button" type="button" disabled={saving} onClick={() => { if (canDiscard()) { setSelectedCode(''); setForm(null) } }}>Đóng hồ sơ</button>
        </div>
      </div>
      {detailError ? <p className="alert-message" role="alert">{detailError}</p> : !detail ? <p role="status">Đang tải hồ sơ…</p> : <>
        <dl className="catalog-info">{fields.slice(2).map(field => <div key={field.key}><dt>{field.label}</dt><dd>{display(detail[field.key])}</dd></div>)}</dl>
        {detail.code_locked && <p>Mã đã được dùng trong đơn mua hoặc bảng giá.</p>}
        <h3>Nhật ký thay đổi</h3>
        {detail.history.count === 0 ? <p>Chưa có nhật ký thay đổi.</p> : <ul className="catalog-history">
          {detail.history.results.map(change => <li key={change.id}>
            <strong>{change.action.endsWith('.created') ? 'Tạo nhà cung cấp' : 'Cập nhật nhà cung cấp'}</strong>
            <p>{change.actor} · {new Date(change.at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</p>
            <p>{change.reason}</p>
            <ul>{fields.filter(({ key }) => change.before[key] !== change.after[key]).map(({ key, label }) =>
              <li key={key}>{label} · {display(change.before[key])} → {display(change.after[key])}</li>)}</ul>
          </li>)}
        </ul>}
        <CatalogPagination {...detail.history} onPage={page => { setDetailError(''); setHistoryPage(page) }} />
      </>}
    </section>}

    {form && <section className="surface-panel access-panel" aria-label={editingCode ? 'Cập nhật nhà cung cấp' : 'Tạo nhà cung cấp'}>
      <div className="panel-title"><div><p className="section-kicker">HỒ SƠ NHÀ CUNG CẤP</p><h2>{editingCode ? `Cập nhật ${editingCode}` : 'Thêm nhà cung cấp'}</h2></div><button type="button" className="secondary-button" disabled={saving} onClick={closeForm}>Đóng</button></div>
      {saveError && <p className="alert-message" role="alert">{saveError}</p>}
      <form onSubmit={save}><fieldset className="po-form supplier-form catalog-editor" disabled={saving}>
        <label>Mã nhà cung cấp<input required maxLength={128} readOnly={Boolean(editingCode && detail?.code_locked)} value={form.code} onChange={event => setField('code', event.target.value)} /></label>
        <label>Tên nhà cung cấp<input required maxLength={255} value={form.name} onChange={event => setField('name', event.target.value)} /></label>
        <label>Người liên hệ<input maxLength={255} value={form.contact_name} onChange={event => setField('contact_name', event.target.value)} /></label>
        <label>Email<input required={!editingCode} type="email" maxLength={254} value={form.email} onChange={event => setField('email', event.target.value)} /></label>
        <label>Số điện thoại<input required={!editingCode} type="tel" maxLength={64} value={form.phone} onChange={event => setField('phone', event.target.value)} /></label>
        <label>Địa chỉ<textarea required={!editingCode} rows={2} maxLength={4000} value={form.address} onChange={event => setField('address', event.target.value)} /></label>
        <label>Trạng thái<select value={form.is_active ? 'active' : 'inactive'} onChange={event => setField('is_active', event.target.value === 'active')}><option value="active">Đang hoạt động</option><option value="inactive">Ngừng hoạt động</option></select></label>
        <label className="po-reason">Lý do thay đổi<textarea required rows={2} maxLength={2000} value={form.reason} onChange={event => setField('reason', event.target.value)} /></label>
        <div className="supplier-actions"><button className="primary-button" type="submit">{saving ? 'Đang lưu…' : 'Lưu nhà cung cấp'}</button><button className="secondary-button" type="button" onClick={closeForm}>Hủy</button></div>
      </fieldset></form>
    </section>}
  </>
}
