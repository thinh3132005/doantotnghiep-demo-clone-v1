import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import CatalogLookup, { CatalogPagination } from './CatalogLookup'
import type { DirectoryKind, Unit } from './productDirectory'
import { base, directoryLookup, mappingLookup, request, type Detail, type Item, type Kind, type Listing, type Point } from './locationDirectory'

type Editing = { code: string; name: string; address: string; is_central: boolean; is_active: boolean; reason: string }
const initial: Editing = { code: '', name: '', address: '', is_central: false, is_active: true, reason: '' }
const ProductCatalog = lazy(() => import('./ProductCatalog'))

export default function LocationCatalog({ csrfToken, initialKind = 'locations' }: { csrfToken: string; initialKind?: Kind }) {
  const [kind, setKind] = useState<Kind>(initialKind)
  const [directory, setDirectory] = useState<DirectoryKind | null>(null)
  const [productUnitFilter, setProductUnitFilter] = useState<Unit | null>(null)

  useEffect(() => {
    setDirectory(null)
    setKind(initialKind)
  }, [initialKind])
  const [filters, setFilters] = useState({ q: '', status: '', type: '', page: 1 })
  const [query, setQuery] = useState('')
  const [version, setVersion] = useState(0)
  const [listing, setListing] = useState<Listing | null>(null)
  const [listError, setListError] = useState('')
  const [selected, setSelected] = useState<Item | null>(null)
  const [identity, setIdentity] = useState<number | null>(null)
  const [historyPage, setHistoryPage] = useState(1)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [editing, setEditing] = useState<Editing | null>(null)
  const [mapping, setMapping] = useState<Point | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [creating, setCreating] = useState(false)
  const may = (action: string) => listing?.actions.includes(`inventory.location_catalog.${action}`) ?? false

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ ...filters, page: String(filters.page) })
    request<Listing>(`${base}${kind}/?${params}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setListing(result) })
      .catch(cause => { if (!controller.signal.aborted) setListError(String(cause.message)) })
    return () => controller.abort()
  }, [kind, filters, version])

  useEffect(() => {
    if (!identity) return
    const controller = new AbortController()
    request<Detail>(`${base}${kind}/${identity}/?history_page=${historyPage}`, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setDetail(result) })
      .catch(cause => { if (!controller.signal.aborted) setError(String(cause.message)) })
    return () => controller.abort()
  }, [kind, identity, historyPage, version])

  function resetDetail(item: Item | null) {
    if (item?.id === identity) setVersion(previous => previous + 1)
    setIdentity(item?.id ?? null)
    setDetail(null)
    setEditing(null)
    setCreating(false)
    setHistoryPage(1)
    setError('')
  }

  function filter(values: Partial<typeof filters>) {
    setListing(null)
    setListError('')
    setFilters(current => ({ ...current, page: 1, ...values }))
  }

  function tab(next: Kind) {
    if (next === kind || saving) return
    setKind(next)
    setQuery('')
    filter({ q: '', type: '', status: '' })
    setSelected(null)
    resetDetail(null)
  }

  function edit(item?: Detail) {
    setCreating(!item)
    setEditing(item ? { ...initial, code: item.code, name: item.name, address: item.address || '',
      is_active: item.is_active, is_central: Boolean(item.is_central) } : initial)
    setMapping(item?.location ?? null)
    setNotice('')
    setError('')
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!editing || saving) return
    if (kind === 'stores' && !mapping) {
      setError('Chọn điểm tồn để lưu ánh xạ.')
      return
    }
    const current = creating ? null : detail
    setSaving(true)
    setError('')
    try {
      const headers: Record<string, string> = { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken }
      if (current) headers['If-Match'] = current.revision
      await request(`${base}${kind}/${current ? `${current.id}/` : ''}`, {
        method: current ? 'PUT' : 'POST', headers,
        body: JSON.stringify(kind === 'locations' ? editing : { code: editing.code, location_id: mapping?.id, reason: editing.reason }),
      })
      setEditing(null)
      setCreating(false)
      setVersion(previous => previous + 1)
      setNotice('Đã lưu và cập nhật danh mục.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không thể lưu danh mục.')
    } finally {
      setSaving(false)
    }
  }

  return <div className="qc-workspace">
    <div className="purchase-tabs" role="navigation" aria-label="Danh mục Web Kho">
      <button type="button" disabled={saving} className={!directory && kind === 'locations' ? 'is-active' : ''} aria-pressed={!directory && kind === 'locations'} onClick={() => { setDirectory(null); tab('locations'); window.history.replaceState({}, '', '/warehouse/catalog/locations') }}>Kho và điểm tồn</button>
      <button type="button" disabled={saving} className={!directory && kind === 'stores' ? 'is-active' : ''} aria-pressed={!directory && kind === 'stores'} onClick={() => { setDirectory(null); tab('stores'); window.history.replaceState({}, '', '/warehouse/catalog/stores') }}>Cửa hàng</button>
      <a className="secondary-button" href="/warehouse/catalog/suppliers">Nhà cung cấp</a>
      <a className="secondary-button" href="/warehouse/catalog/products">Sản phẩm</a>
      <a className="secondary-button" href="/warehouse/catalog/units">Đơn vị tính</a>
    </div>
    {directory && <Suspense fallback={<p role="status">Đang mở danh mục…</p>}>
      <ProductCatalog key={directory} kind={directory} initialUnit={directory === 'products' ? productUnitFilter : null}
        onProducts={unit => { setProductUnitFilter(unit); setDirectory('products') }} />
    </Suspense>}
    <div className={directory ? '' : 'qc-workspace'} hidden={Boolean(directory)}>
    <section className="surface-panel access-panel">
      <div className="panel-title"><h2>{kind === 'locations' ? 'Kho và điểm tồn' : 'Cửa hàng'}</h2>
        {may(kind === 'locations' ? 'create' : 'map') && <button className="primary-button" disabled={saving} onClick={() => edit()}>
          {kind === 'locations' ? 'Thêm điểm tồn' : 'Thêm cửa hàng'}</button>}
      </div>
      <CatalogLookup label={kind === 'locations' ? 'Tra mã điểm tồn' : 'Tra mã cửa hàng'} key={kind} value={selected}
        load={directoryLookup[kind]} disabled={saving} onChange={item => { setSelected(item); resetDetail(item) }} />
      <form className="po-form catalog-search" onSubmit={event => { event.preventDefault(); filter({ q: query }) }}>
        <label>Tìm theo mã hoặc tên<input value={query} maxLength={255} onChange={event => setQuery(event.target.value)} /></label>
        {kind === 'locations' && <label>Loại điểm tồn<select value={filters.type} onChange={event => filter({ type: event.target.value })}>
          <option value="">Tất cả</option><option value="central">Kho trung tâm</option><option value="other">Điểm tồn khác</option>
        </select></label>}
        <label>Trạng thái điểm tồn<select value={filters.status} onChange={event => filter({ status: event.target.value })}>
          <option value="">Tất cả</option><option value="active">Đang hoạt động</option><option value="inactive">Ngừng hoạt động</option>
        </select></label>
        <button className="secondary-button">Tìm kiếm</button>
      </form>
      {listError ? <p role="alert">{listError}</p> : !listing ? <p role="status">Đang tải danh mục…</p>
        : !listing.results.length ? <p>Không có hồ sơ trong phạm vi bộ lọc.</p> : <>
          <div className="catalog-table-wrap"><table className="catalog-table">
            <thead><tr><th>Mã</th><th>Tên</th><th>{kind === 'locations' ? 'Loại / cửa hàng' : 'Điểm tồn'}</th><th>Trạng thái điểm tồn</th><th>Hồ sơ</th></tr></thead>
            <tbody>{listing.results.map(item => <tr key={item.id}>
              <td>{item.code}</td><td>{item.name}</td>
              <td>{item.location?.code || (item.is_central ? 'Kho trung tâm' : item.store_code || 'Điểm tồn khác')}</td>
              <td>{item.is_active ? 'Đang hoạt động' : 'Ngừng hoạt động'}</td>
              <td><button className="secondary-button" disabled={saving} aria-label={`Xem ${item.code}`} onClick={() => resetDetail(item)}>Chi tiết</button></td>
            </tr>)}</tbody>
          </table></div>
          <CatalogPagination page={listing.page} pages={listing.pages} onPage={page => filter({ page })} />
        </>}
      {notice && <p className="access-success" role="status">{notice}</p>}
      {error && <p className="alert-message" role="alert">{error}</p>}
    </section>
    {(detail || editing) && <section className="surface-panel access-panel">
      <div className="panel-title"><h2>{creating ? (kind === 'locations' ? 'Thêm điểm tồn' : 'Thêm cửa hàng') : detail?.code}</h2>
        {detail && !editing && (may('edit') || may(kind === 'locations' ? 'status' : 'map'))
          && <button className="secondary-button" onClick={() => edit(detail)}>Chỉnh sửa</button>}
      </div>
      {editing && <form className="po-form" onSubmit={save}>
        <label>Mã<input required maxLength={128} disabled={saving || (!creating && !may('edit'))} value={editing.code}
          onChange={event => setEditing({ ...editing, code: event.target.value })} /></label>
        {kind === 'locations' ? <>
          <label>Tên<input required maxLength={255} disabled={saving || (!creating && !may('edit'))} value={editing.name}
            onChange={event => setEditing({ ...editing, name: event.target.value })} /></label>
          <label>Địa chỉ<input maxLength={4000} disabled={saving || (!creating && !may('edit'))} value={editing.address}
            onChange={event => setEditing({ ...editing, address: event.target.value })} /></label>
          <label>Loại điểm tồn<select disabled={saving || !creating} value={editing.is_central ? 'central' : 'other'}
            onChange={event => setEditing({ ...editing, is_central: event.target.value === 'central' })}>
            <option value="other">Điểm tồn khác</option><option value="central">Kho trung tâm</option>
          </select></label>
          {!creating && <label>Trạng thái<select disabled={saving || !may('status')} value={editing.is_active ? 'active' : 'inactive'}
            onChange={event => setEditing({ ...editing, is_active: event.target.value === 'active' })}>
            <option value="active">Đang hoạt động</option><option value="inactive">Ngừng hoạt động</option>
          </select></label>}
        </> : <CatalogLookup label="Điểm tồn liên kết" value={mapping ?? null} load={mappingLookup}
          onChange={setMapping} disabled={saving || !may('map')} />}
        <label className="po-reason">Lý do<textarea required maxLength={2000} disabled={saving} value={editing.reason}
          onChange={event => setEditing({ ...editing, reason: event.target.value })} /></label>
        <div className="supplier-actions">
          <button className="primary-button" disabled={saving}>Lưu hồ sơ</button>
          <button type="button" className="secondary-button" disabled={saving} onClick={() => { setEditing(null); setCreating(false) }}>Hủy</button>
        </div>
      </form>}
      {detail && <><p>{detail.name} · {detail.address || detail.location?.code || 'Chưa ghi địa chỉ'} · {detail.is_active ? 'Đang hoạt động' : 'Ngừng hoạt động'}</p>
        <h3>Nhật ký thay đổi</h3>
        {detail.history.length === 0 ? <p>Chưa có nhật ký.</p> : <ul className="catalog-history">
          {detail.history.map(row => <li key={row.id}><strong>{row.actor}</strong>
            <p>{new Date(row.at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })} · {row.reason}</p>
            <details><summary>Dữ liệu trước và sau</summary><pre>{JSON.stringify({ 'Trước': row.before, 'Sau': row.after }, null, 2)}</pre></details>
          </li>)}
        </ul>}
        <CatalogPagination page={detail.history_page} pages={detail.history_pages} onPage={setHistoryPage} />
      </>}
    </section>}
    </div>
  </div>
}
