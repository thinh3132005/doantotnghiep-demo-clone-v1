import { useEffect, useState, type FormEvent } from 'react'
import CatalogLookup from './catalog/CatalogLookup'
import { productUnitLabel } from './catalog/lookup'
import { lookupPriceProducts, type Product } from './catalog/productDirectory'

type Supplier = { code: string; name: string; is_active: boolean }
type PriceStatus = 'DRAFT' | 'SUBMITTED' | 'APPROVED' | 'REJECTED'
type PriceVersion = {
  id: number
  supplier_code: string
  supplier_name: string
  sku: string
  version: string
  unit_price: string
  valid_from: string
  valid_to: string | null
  status: PriceStatus
  created_by: string | null
  created_at: string | null
  submitted_by: string | null
  submitted_at: string | null
  approved_by: string | null
  approved_at: string | null
  rejected_by: string | null
  rejected_at: string | null
  rejection_reason: string
}
type PriceData = { can_create: boolean; can_approve: boolean; results: PriceVersion[] }
type PriceForm = {
  supplier_code: string
  version: string
  unit_price: string
  valid_from: string
  valid_to: string
  reason: string
  sourceRejectedId: number | null
}

const emptyForm: PriceForm = {
  supplier_code: '', version: '', unit_price: '', valid_from: '', valid_to: '', reason: '', sourceRejectedId: null,
}

const statusLabels: Record<PriceStatus, string> = {
  DRAFT: 'Bản nháp', SUBMITTED: 'Chờ duyệt', APPROVED: 'Đã duyệt', REJECTED: 'Đã từ chối',
}

async function readError(response: Response) {
  const payload = await response.json().catch(() => ({})) as { detail?: string }
  return payload.detail || `Yêu cầu thất bại (${response.status}).`
}

async function loadPriceData(): Promise<PriceData> {
  const response = await fetch('/api/inventory/supplier-price-versions/', { credentials: 'same-origin' })
  if (!response.ok) throw new Error(await readError(response))
  return response.json() as Promise<PriceData>
}

async function loadSuppliers(): Promise<Supplier[]> {
  const response = await fetch('/api/inventory/suppliers/', { credentials: 'same-origin' })
  if (!response.ok) throw new Error(await readError(response))
  const payload = await response.json() as { results: Supplier[] }
  return payload.results
}

function dateTime(value: string | null) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value))
}

function PriceCard({
  price, canCreate, canApprove, username, onEdit, onCopy, onAction,
}: {
  price: PriceVersion
  canCreate: boolean
  canApprove: boolean
  username: string
  onEdit: (price: PriceVersion) => void
  onCopy: (price: PriceVersion) => void
  onAction: (price: PriceVersion, action: 'submit' | 'approve' | 'reject' | 'withdraw', reason: string) => Promise<boolean>
}) {
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const canApprovePrice = canApprove && price.status === 'SUBMITTED' && price.created_by !== username
  const canRejectPrice = canApprove && price.status === 'SUBMITTED' && price.created_by !== username
  const canWithdrawPrice = canCreate && price.status === 'SUBMITTED' && price.created_by === username
  const canCopyRejected = canCreate && price.status === 'REJECTED' && price.created_by === username

  async function submit(event: FormEvent<HTMLFormElement>, action: 'submit' | 'approve' | 'reject') {
    event.preventDefault()
    setBusy(true)
    try {
      const completed = await onAction(price, action, reason.trim())
      if (completed) setReason('')
    } finally {
      setBusy(false)
    }
  }

  async function withdraw() {
    setBusy(true)
    try {
      await onAction(price, 'withdraw', '')
    } finally {
      setBusy(false)
    }
  }

  return <article className="po-card price-card">
    <div className="price-card-heading">
      <div><strong>{price.supplier_name} · {price.sku}</strong><small>{price.supplier_code} · Phiên bản {price.version}</small></div>
      <span className={`soft-badge price-status price-status-${price.status.toLowerCase()}`}>{statusLabels[price.status]}</span>
    </div>
    <div className="price-facts">
      <div><span>Đơn giá</span><strong>{price.unit_price}</strong></div>
      <div><span>Hiệu lực từ</span><strong>{price.valid_from}</strong></div>
      <div><span>Hiệu lực đến</span><strong>{price.valid_to || 'Không giới hạn'}</strong></div>
    </div>
    <div className="price-audit">
      <span>Lập bởi <strong>{price.created_by || 'Không lưu trong dữ liệu cũ'}</strong> · {dateTime(price.created_at)}</span>
      {price.submitted_by && <span>Gửi duyệt bởi <strong>{price.submitted_by}</strong> · {dateTime(price.submitted_at)}</span>}
      {price.approved_by && <span>Duyệt bởi <strong>{price.approved_by}</strong> · {dateTime(price.approved_at)}</span>}
      {price.rejected_by && <span>Từ chối bởi <strong>{price.rejected_by}</strong> · {dateTime(price.rejected_at)}</span>}
    </div>
    {price.status === 'REJECTED' && <div className="price-rejection"><strong>Lý do từ chối</strong><p>{price.rejection_reason}</p></div>}
    {canCreate && price.status === 'DRAFT' && <div className="price-actions">
      <button type="button" className="secondary-button" onClick={() => onEdit(price)}>Chỉnh sửa bản nháp</button>
      <form onSubmit={event => submit(event, 'submit')}>
        <label>Lý do gửi duyệt<input required value={reason} onChange={event => setReason(event.target.value)} /></label>
        <button className="primary-button" type="submit" disabled={busy}>{busy ? 'Đang gửi…' : 'Gửi duyệt'}</button>
      </form>
    </div>}
    {canApprovePrice && <form className="price-approval" onSubmit={event => submit(event, 'approve')}>
      <label>Lý do phê duyệt<input required value={reason} onChange={event => setReason(event.target.value)} /></label>
      <button className="primary-button" type="submit" disabled={busy}>{busy ? 'Đang duyệt…' : 'Phê duyệt bảng giá'}</button>
    </form>}
    {canRejectPrice && <form className="price-approval" onSubmit={event => submit(event, 'reject')}>
      <label>Lý do từ chối (bắt buộc)<input required value={reason} onChange={event => setReason(event.target.value)} /></label>
      <button className="secondary-button" type="submit" disabled={busy}>{busy ? 'Đang xử lý…' : 'Từ chối bảng giá'}</button>
    </form>}
    {canWithdrawPrice && <div className="price-actions"><button type="button" className="secondary-button" disabled={busy} onClick={withdraw}>{busy ? 'Đang rút…' : 'Rút yêu cầu duyệt'}</button></div>}
    {canCopyRejected && <div className="price-actions"><button type="button" className="secondary-button" onClick={() => onCopy(price)}>Tạo bản nháp từ phiên bản bị từ chối</button></div>}
    {canApprove && price.status === 'SUBMITTED' && price.created_by === username && <p className="ledger-note">Người lập không được tự phê duyệt hoặc từ chối bảng giá này. Nếu cần sửa hoặc hủy yêu cầu, hãy rút duyệt bằng quyền lập bảng giá.</p>}
  </article>
}

export default function SupplierPriceManagement({ csrfToken, username }: { csrfToken: string; username: string }) {
  const [data, setData] = useState<PriceData | null>(null)
  const [suppliers, setSuppliers] = useState<Supplier[]>([])
  const [form, setForm] = useState<PriceForm | null>(null)
  const [product, setProduct] = useState<Product | null>(null)
  const [initialSku, setInitialSku] = useState('')
  const [editingId, setEditingId] = useState<number | null>(null)
  const [supplierFilter, setSupplierFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [busy, setBusy] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function refresh() {
    setData(await loadPriceData())
  }

  useEffect(() => {
    if (!initialSku) return
    const controller = new AbortController()
    lookupPriceProducts(initialSku, 1, controller.signal)
      .then(page => {
        if (controller.signal.aborted) return
        setProduct(page.exact)
        if (!page.exact) setError('SKU của phiên bản không còn tra cứu được.')
      })
      .catch(cause => { if (!controller.signal.aborted) setError(String(cause.message)) })
      .finally(() => { if (!controller.signal.aborted) setInitialSku('') })
    return () => controller.abort()
  }, [initialSku])

  useEffect(() => {
    let active = true
    Promise.all([loadPriceData(), loadSuppliers()])
      .then(([prices, supplierList]) => {
        if (active) {
          setData(prices)
          setSuppliers(supplierList)
        }
      })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Không tải được bảng giá.') })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [])

  function newDraft() {
    setEditingId(null)
    setInitialSku('')
    setProduct(null)
    setForm({ ...emptyForm, supplier_code: suppliers.find(item => item.is_active)?.code || '' })
    setError('')
    setNotice('')
  }

  function editDraft(price: PriceVersion) {
    setEditingId(price.id)
    setProduct(null)
    setInitialSku(price.sku)
    setForm({
      supplier_code: price.supplier_code,
      version: price.version,
      unit_price: price.unit_price,
      valid_from: price.valid_from,
      valid_to: price.valid_to || '',
      reason: '',
      sourceRejectedId: null,
    })
    setError('')
    setNotice('')
  }

  function copyRejected(price: PriceVersion) {
    setEditingId(null)
    setProduct(null)
    setInitialSku(price.sku)
    setForm({
      supplier_code: price.supplier_code,
      version: '',
      unit_price: price.unit_price,
      valid_from: price.valid_from,
      valid_to: price.valid_to || '',
      reason: '',
      sourceRejectedId: price.id,
    })
    setError('')
    setNotice('Đã nạp thông tin phiên bản bị từ chối. Nhập mã phiên bản mới, chỉnh sửa nội dung nếu cần rồi lưu bản nháp.')
  }

  function setField<K extends keyof PriceForm>(field: K, value: PriceForm[K]) {
    setForm(current => current ? { ...current, [field]: value } : current)
  }

  async function saveDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!form || !product) return
    if (form.valid_from && form.valid_to && form.valid_from > form.valid_to) {
      setError('Ngày hiệu lực từ không được lớn hơn ngày hiệu lực đến.')
      return
    }
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const { sourceRejectedId, ...payload } = form
      const response = await fetch(
        sourceRejectedId !== null
          ? `/api/inventory/supplier-price-versions/${sourceRejectedId}/draft-from-rejected/`
          : editingId === null
            ? '/api/inventory/supplier-price-versions/'
            : `/api/inventory/supplier-price-versions/${editingId}/`,
        {
          method: editingId === null ? 'POST' : 'PUT',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
          body: JSON.stringify({ ...payload, sku: product.sku }),
        },
      )
      if (!response.ok) throw new Error(await readError(response))
      await refresh()
      setForm(null)
      setEditingId(null)
      setNotice(sourceRejectedId !== null ? 'Đã tạo bản nháp từ phiên bản bị từ chối và ghi audit.' : editingId === null ? 'Đã lưu bản nháp và ghi audit.' : 'Đã cập nhật bản nháp và ghi audit.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không lưu được bản nháp.')
    } finally {
      setSaving(false)
    }
  }

  async function action(price: PriceVersion, operation: 'submit' | 'approve' | 'reject' | 'withdraw', reason: string): Promise<boolean> {
    setError('')
    setNotice('')
    const endpoint = operation === 'withdraw' ? 'withdraw' : operation
    const response = await fetch(`/api/inventory/supplier-price-versions/${price.id}/${endpoint}/`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
      body: JSON.stringify({ reason }),
    })
    if (!response.ok) {
      const message = await readError(response)
      setError(message)
      return false
    }
    await refresh()
    const notices = {
      submit: 'Đã gửi bảng giá đi duyệt và ghi audit.',
      approve: 'Đã phê duyệt bảng giá và ghi audit.',
      reject: 'Đã từ chối bảng giá và ghi audit.',
      withdraw: 'Đã rút yêu cầu duyệt; phiên bản trở về bản nháp.',
    }
    setNotice(notices[operation])
    return true
  }

  const filtered = (data?.results || []).filter(price =>
    (!supplierFilter || price.supplier_code === supplierFilter)
    && (!statusFilter || price.status === statusFilter),
  )

  return <>
    <section className="surface-panel access-panel" aria-label="Quản lý phiên bản bảng giá">
      <div className="panel-title">
        <div><p className="section-kicker">NGUỒN GIÁ PO</p><h2>Phiên bản bảng giá nhà cung cấp</h2></div>
        {data?.can_create && <button className="primary-button" type="button" onClick={newDraft}>Tạo bản nháp</button>}
      </div>
      <p className="panel-intro">Chỉ phiên bản đã duyệt và còn hiệu lực được dùng lập PO. Khoảng ngày bắt đầu/kết thúc đều được tính; phiên bản tiếp theo bắt đầu từ ngày sau ngày kết thúc phiên bản trước.</p>
      {error && <p className="alert-message" role="alert">{error}</p>}
      {notice && <p className="access-success" role="status">{notice}</p>}
      {busy ? <p className="ledger-status" role="status">Đang tải bảng giá…</p> : <>
        <div className="price-filters">
          <label>Nhà cung cấp<select value={supplierFilter} onChange={event => setSupplierFilter(event.target.value)}><option value="">Tất cả</option>{suppliers.map(supplier => <option key={supplier.code} value={supplier.code}>{supplier.code} · {supplier.name}</option>)}</select></label>
          <label>Trạng thái<select value={statusFilter} onChange={event => setStatusFilter(event.target.value)}><option value="">Tất cả</option><option value="DRAFT">Bản nháp</option><option value="SUBMITTED">Chờ duyệt</option><option value="APPROVED">Đã duyệt</option><option value="REJECTED">Đã từ chối</option></select></label>
        </div>
        {filtered.length === 0 ? <p className="lot-empty">Không có phiên bản giá phù hợp.</p> : <div className="po-orders">{filtered.map(price => <PriceCard key={price.id} price={price} canCreate={data?.can_create || false} canApprove={data?.can_approve || false} username={username} onEdit={editDraft} onCopy={copyRejected} onAction={action} />)}</div>}
      </>}
    </section>

    {form && <section className="surface-panel access-panel" aria-label={editingId === null ? 'Tạo bản nháp bảng giá' : 'Chỉnh sửa bản nháp bảng giá'}>
      <div className="panel-title"><div><p className="section-kicker">BẢN NHÁP CÓ AUDIT</p><h2>{form.sourceRejectedId !== null ? 'Tạo bản nháp từ phiên bản bị từ chối' : editingId === null ? 'Tạo phiên bản bảng giá' : 'Chỉnh sửa bản nháp'}</h2></div><button className="secondary-button" type="button" disabled={saving} onClick={() => { setInitialSku(''); setForm(null) }}>Đóng</button></div>
      <form className="po-form supplier-form" onSubmit={saveDraft}>
        <label>Nhà cung cấp<select required value={form.supplier_code} onChange={event => setField('supplier_code', event.target.value)}><option value="">Chọn nhà cung cấp</option>{suppliers.filter(item => item.is_active).map(supplier => <option key={supplier.code} value={supplier.code}>{supplier.code} · {supplier.name}</option>)}</select></label>
        <CatalogLookup label="SKU từ danh mục dùng chung" load={lookupPriceProducts} value={product}
          disabled={saving || Boolean(initialSku)} onChange={setProduct} details={productUnitLabel} />
        {initialSku && <p role="status">Đang tra SKU {initialSku}…</p>}
        <label>Mã phiên bản<input required maxLength={128} value={form.version} onChange={event => setField('version', event.target.value)} placeholder="Ví dụ: V2026-12" /></label>
        <label>Đơn giá<input required type="number" min="0.000001" step="0.000001" value={form.unit_price} onChange={event => setField('unit_price', event.target.value)} /></label>
        <label>Hiệu lực từ<input required type="date" max={form.valid_to || undefined} value={form.valid_from} onChange={event => setField('valid_from', event.target.value)} /></label>
        <label>Hiệu lực đến<input type="date" min={form.valid_from || undefined} value={form.valid_to} onChange={event => setField('valid_to', event.target.value)} /><small>Để trống nếu chưa xác định ngày kết thúc.</small></label>
        <label className="po-reason">Lý do tạo hoặc chỉnh sửa<textarea required rows={2} maxLength={2000} value={form.reason} onChange={event => setField('reason', event.target.value)} /></label>
        <div className="supplier-actions"><button className="primary-button" type="submit" disabled={saving || !product}>{saving ? 'Đang lưu…' : 'Lưu bản nháp'}</button><button className="secondary-button" type="button" disabled={saving} onClick={() => { setInitialSku(''); setForm(null) }}>Hủy</button></div>
      </form>
    </section>}
  </>
}
