import { useEffect, useRef, useState, type FormEvent } from 'react'
import CatalogLookup, { CatalogPagination } from './CatalogLookup'
import { base, directoryLookup, mappingLookup, request, type Detail, type Item, type Kind, type Listing, type Point } from './locationDirectory'
import { catalogRowNumber } from './lookup'

type Editing = {
  code: string; name: string; address: string; is_central: boolean; is_active: boolean; reason: string
  contact_name: string; contact_phone: string; area_sqm: string
}
const initial: Editing = {
  code: '', name: '', address: '', is_central: false, is_active: true, reason: '',
  contact_name: '', contact_phone: '', area_sqm: '',
}
function linkedStore(point: Pick<Item, 'is_central' | 'store_code'>) {
  if (point.is_central) return 'Độc lập · Kho trung tâm'
  return point.store_code || 'Chưa liên kết'
}

export default function LocationCatalog({ csrfToken, kind }: { csrfToken: string; kind: Kind }) {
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
  const [confirmedMove, setConfirmedMove] = useState(false)
  const [includeProfile, setIncludeProfile] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [creating, setCreating] = useState(false)
  const formCode = useRef<HTMLInputElement>(null)
  const isLocation = kind === 'locations'
  const moving = !isLocation && !creating && mapping && detail?.location && mapping.id !== detail.location.id
  const createLabel = isLocation ? 'Thêm mới điểm tồn' : 'Thêm mới cửa hàng'
  const may = (action: string) => listing?.actions.includes(`inventory.location_catalog.${action}`) ?? false

  useEffect(() => {
    if (creating) formCode.current?.focus()
  }, [creating])

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ ...filters, page: String(filters.page), summary: '1' })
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

  function edit(item?: Detail) {
    setCreating(!item)
    setIncludeProfile(!isLocation && (!item || Boolean(item.profile)))
    if (!item) setEditing(initial)
    else if (!isLocation) setEditing({ ...initial, code: item.code, ...item.profile })
    else setEditing({ ...initial, code: item.code, name: item.name, address: item.address || '',
      is_active: item.is_active, is_central: Boolean(item.is_central), contact_name: item.contact_name ?? '',
      contact_phone: item.contact_phone ?? '', area_sqm: item.area_sqm ?? '' })
    setMapping(item?.location ?? null)
    setConfirmedMove(false)
    setNotice('')
    setError('')
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editing || saving) return
    if (kind === 'stores' && !mapping) {
      setError('Chọn điểm tồn để lưu ánh xạ.')
      return
    }
    if (moving && !confirmedMove) {
      setError('Xác nhận đổi điểm tồn trước khi lưu.')
      return
    }
    const current = creating ? null : detail
    if (!creating && !current) return
    const submitter = (event.nativeEvent as SubmitEvent).submitter
    const continueCreating = creating && submitter?.getAttribute('value') === 'continue'
    setSaving(true)
    setError('')
    try {
      const headers: Record<string, string> = { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken }
      if (current) headers['If-Match'] = current.revision
      const profile = !isLocation && includeProfile && (creating || current?.actions.includes('inventory.location_catalog.edit'))
        ? { name: editing.name, address: editing.address, contact_name: editing.contact_name, contact_phone: editing.contact_phone }
        : undefined
      const saved = await request<Item>(`${base}${kind}/${current ? `${current.id}/` : ''}`, {
        method: current ? 'PUT' : 'POST', headers,
        body: JSON.stringify(kind === 'locations' ? editing : { code: editing.code, location_id: mapping?.id, reason: editing.reason, profile }),
      })
      if (creating) {
        setQuery(saved.code)
        filter({ q: saved.code, type: '', status: '' })
        resetDetail(saved)
      }
      setEditing(continueCreating ? initial : null)
      setCreating(continueCreating)
      setMapping(null)
      setVersion(previous => previous + 1)
      setNotice(`Đã lưu hồ sơ ${saved.code}.`)
      if (continueCreating) requestAnimationFrame(() => formCode.current?.focus())
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không thể lưu danh mục.')
    } finally {
      setSaving(false)
    }
  }

  const editor = editing && <section className="surface-panel access-panel catalog-edit-panel" aria-label={creating ? createLabel : 'Chỉnh sửa hồ sơ'}>
    <div className="panel-title"><h2>{creating ? createLabel : `Chỉnh sửa ${detail?.code ?? ''}`}</h2></div>
    {error && <p className="alert-message" role="alert">{error}</p>}
    <form onSubmit={save}>
      <fieldset className="po-form catalog-editor" disabled={saving}>
        <legend>Thông tin chung</legend>
        <label>{isLocation ? 'Mã điểm tồn' : 'Mã cửa hàng'}
          <input ref={formCode} required maxLength={128} disabled={!creating && !may('edit')} value={editing.code}
            onChange={event => setEditing({ ...editing, code: event.target.value })} />
        </label>
        {isLocation ? <>
          <label>Tên điểm tồn<input required maxLength={255} disabled={!creating && !may('edit')} value={editing.name}
            onChange={event => setEditing({ ...editing, name: event.target.value })} /></label>
          <label>Loại điểm tồn<select disabled={!creating} value={editing.is_central ? 'central' : 'other'}
            onChange={event => setEditing({ ...editing, is_central: event.target.value === 'central' })}>
            <option value="other">Điểm tồn khác</option><option value="central">Kho trung tâm</option>
          </select></label>
          <label>Trạng thái<select disabled={creating || !may('status')} value={editing.is_active ? 'active' : 'inactive'}
            onChange={event => setEditing({ ...editing, is_active: event.target.value === 'active' })}>
            <option value="active">Đang hoạt động</option><option value="inactive">Ngừng hoạt động</option>
          </select></label>
          <label>Cửa hàng trực thuộc
            <input readOnly value={linkedStore({ is_central: editing.is_central, store_code: creating ? null : detail?.store_code })} />
          </label>
          {editing.is_central ? <p className="po-reason">Kho trung tâm không gắn với cửa hàng.</p>
            : creating && may('map') ? <p className="po-reason">Lưu điểm tồn trước. Sau đó vào Danh mục → Cửa hàng và chọn điểm tồn liên kết.</p>
            : !creating && detail?.store_code && <p className="po-reason">Quản lý liên kết trong Danh mục → Cửa hàng.</p>}
        </> : <>
          <CatalogLookup label="Điểm tồn liên kết" value={mapping} load={mappingLookup}
            onChange={point => { setMapping(point); setConfirmedMove(false) }}
            disabled={saving || !may('map') || (!creating && Boolean(detail?.mapping_locked))} />
          {creating && <p className="po-reason">Chọn điểm tồn đang hoạt động, chưa gắn cửa hàng và chưa phát sinh nghiệp vụ. Kho trung tâm không dùng cho liên kết này.</p>}
          {!creating && detail?.mapping_locked && <p className="po-reason">Đã phát sinh nghiệp vụ. Không thể đổi điểm tồn.</p>}
          {moving && <label className="po-reason">
            <input type="checkbox" checked={confirmedMove} onChange={event => setConfirmedMove(event.target.checked)} />
            Xác nhận chuyển cửa hàng {detail?.code} từ {detail?.location?.code} sang {mapping?.code}. Điểm cũ sẽ không còn liên kết.
          </label>}
        </>}
      </fieldset>
      {!isLocation && <fieldset className="po-form catalog-editor" disabled={saving || (!creating && !detail?.actions.includes('inventory.location_catalog.edit'))}>
        <legend>Hồ sơ cửa hàng</legend>
        {!creating && !detail?.has_profile && <label className="po-reason">
          <input type="checkbox" checked={includeProfile} onChange={event => setIncludeProfile(event.target.checked)} />
          Bổ sung hồ sơ cửa hàng
        </label>}
        {includeProfile && <>
          <label>Tên cửa hàng<input required maxLength={255} value={editing.name}
            onChange={event => setEditing({ ...editing, name: event.target.value })} /></label>
          <label>Địa chỉ cửa hàng<input maxLength={4000} value={editing.address}
            onChange={event => setEditing({ ...editing, address: event.target.value })} /></label>
          <label>Người liên hệ cửa hàng<input maxLength={255} value={editing.contact_name}
            onChange={event => setEditing({ ...editing, contact_name: event.target.value })} /></label>
          <label>Điện thoại cửa hàng<input type="tel" maxLength={64} value={editing.contact_phone}
            onChange={event => setEditing({ ...editing, contact_phone: event.target.value })} /></label>
          <p className="po-reason">Tên cửa hàng là bắt buộc. Địa chỉ và liên hệ có thể bổ sung sau.</p>
        </>}
      </fieldset>}
      {isLocation && <fieldset className="po-form catalog-editor" disabled={saving || (!creating && !may('edit'))}>
        <legend>Thông tin quản lý</legend>
        <label>Người phụ trách<input maxLength={255} value={editing.contact_name}
          onChange={event => setEditing({ ...editing, contact_name: event.target.value })} /></label>
        <label>Số điện thoại người phụ trách<input type="tel" maxLength={64} value={editing.contact_phone}
          onChange={event => setEditing({ ...editing, contact_phone: event.target.value })} /></label>
        <label>Diện tích (m²)<input inputMode="decimal" maxLength={13} value={editing.area_sqm}
          onChange={event => setEditing({ ...editing, area_sqm: event.target.value })} /></label>
      </fieldset>}
      <fieldset className="po-form catalog-editor" disabled={saving}>
        <legend>Thông tin bổ sung</legend>
        {isLocation && <label className="po-reason">Địa chỉ<input maxLength={4000} disabled={!creating && !may('edit')} value={editing.address}
          onChange={event => setEditing({ ...editing, address: event.target.value })} /></label>}
        <label className="po-reason">Lý do<textarea required maxLength={2000} rows={2} value={editing.reason}
          onChange={event => setEditing({ ...editing, reason: event.target.value })} /></label>
      </fieldset>
      <div className="supplier-actions catalog-edit-actions">
        <button type="button" className="secondary-button" disabled={saving} onClick={() => { setEditing(null); setCreating(false); setError('') }}>Hủy</button>
        <button type="submit" className="primary-button" disabled={saving || Boolean(moving && !confirmedMove)}>{saving ? 'Đang lưu…' : 'Lưu hồ sơ'}</button>
        {creating && <button type="submit" value="continue" className="secondary-button" disabled={saving}>Lưu và thêm tiếp</button>}
      </div>
    </form>
  </section>

  return <div className="qc-workspace">
    <div className="panel-title catalog-list-heading">
      <h2>{isLocation ? 'Kho và điểm tồn' : 'Cửa hàng'}</h2>
      {may(isLocation ? 'create' : 'map') && <button type="button" className="primary-button" disabled={Boolean(editing) || saving} onClick={() => edit()}>{createLabel}</button>}
    </div>
    {notice && <p className="access-success" role="status">{notice}</p>}
    {creating && editor}
    {listing?.summary && <dl className="catalog-metrics">
      <div><dt>{isLocation ? 'Tổng điểm tồn' : 'Tổng cửa hàng'}</dt><dd>{listing.summary.total}</dd></div>
      <div><dt>Đang hoạt động</dt><dd>{listing.summary.active}</dd></div>
      <div><dt>Ngừng hoạt động</dt><dd>{listing.summary.total - listing.summary.active}</dd></div>
    </dl>}
    <section className="surface-panel access-panel" aria-label={isLocation ? 'Danh sách điểm tồn' : 'Danh sách cửa hàng'}>
      {listing && !may(kind === 'locations' ? 'create' : 'map') &&
        <p>{kind === 'locations' ? 'Tài khoản chưa được cấp quyền thêm điểm tồn.' : 'Tài khoản chưa được cấp quyền tạo cửa hàng và gắn điểm tồn.'}</p>}
      {!isLocation && may('map') && !editing && <p>
        Nếu chưa có điểm tồn, hãy <a href="/warehouse/catalog/locations">khai báo tại Kho và điểm tồn</a> trước khi thêm cửa hàng.
        Nhập riêng tên cửa hàng. Địa chỉ cửa hàng có thể trùng hoặc khác địa chỉ điểm tồn.
      </p>}
      <CatalogLookup label={kind === 'locations' ? 'Tra mã điểm tồn' : 'Tra mã hoặc tên cửa hàng'} key={kind} value={selected}
        load={directoryLookup[kind]} disabled={Boolean(editing) || saving} onChange={item => { setSelected(item); resetDetail(item) }} />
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
            <thead><tr><th scope="col">STT</th><th scope="col">{isLocation ? 'Mã điểm tồn' : 'Mã cửa hàng'}</th><th scope="col">{isLocation ? 'Tên điểm tồn' : 'Tên cửa hàng'}</th><th scope="col">{isLocation ? 'Cửa hàng trực thuộc' : 'Mã điểm tồn liên kết'}</th><th scope="col">Trạng thái điểm tồn</th><th scope="col">Hồ sơ</th></tr></thead>
            <tbody>{listing.results.map((item, index) => <tr key={item.id}>
              <td>{catalogRowNumber(listing.page, index)}</td><td><strong>{item.code}</strong></td><td>{isLocation ? item.name : item.store_name || 'Chưa có hồ sơ'}</td>
              <td>{isLocation ? linkedStore(item) : item.location?.code}</td>
              <td><span className={`soft-badge${item.is_active ? '' : ' is-muted'}`}>{item.is_active ? 'Đang hoạt động' : 'Ngừng hoạt động'}</span></td>
              <td><button className="secondary-button" disabled={Boolean(editing) || saving} aria-label={`Xem ${item.code}`} onClick={() => resetDetail(item)}>Chi tiết</button></td>
            </tr>)}</tbody>
          </table></div>
          <CatalogPagination page={listing.page} pages={listing.pages} onPage={page => filter({ page })} />
        </>}
      {error && !editing && <p className="alert-message" role="alert">{error}</p>}
    </section>
    {!creating && editor}
    {detail && !creating && <section className="surface-panel access-panel">
      <div className="panel-title"><h2>{detail.code}</h2>
        {detail && !editing && detail.actions.some(action => action === 'inventory.location_catalog.edit' ||
          action === (kind === 'locations' ? 'inventory.location_catalog.status' : 'inventory.location_catalog.map'))
          && <button className="secondary-button" onClick={() => edit(detail)}>Chỉnh sửa</button>}
      </div>
      <dl className="catalog-info">
        {!isLocation && <>
          <div><dt>Tên cửa hàng</dt><dd>{detail.has_profile ? detail.store_name : 'Chưa có hồ sơ'}</dd></div>
          {detail.profile && <>
            <div><dt>Địa chỉ cửa hàng</dt><dd>{detail.profile.address || 'Chưa cập nhật'}</dd></div>
            <div><dt>Người liên hệ cửa hàng</dt><dd>{detail.profile.contact_name || 'Chưa cập nhật'}</dd></div>
            <div><dt>Điện thoại cửa hàng</dt><dd>{detail.profile.contact_phone || 'Chưa cập nhật'}</dd></div>
          </>}
          {'point_address' in detail && <div><dt>Địa chỉ điểm tồn</dt><dd>{detail.point_address || 'Chưa ghi địa chỉ'}</dd></div>}
        </>}
        <div><dt>Tên điểm tồn</dt><dd>{detail.location?.name ?? detail.name}</dd></div>
        {isLocation && 'address' in detail && <div><dt>Địa chỉ điểm tồn</dt><dd>{detail.address || 'Chưa ghi địa chỉ'}</dd></div>}
        {isLocation
          ? <div><dt>Cửa hàng trực thuộc</dt><dd>{linkedStore(detail)}</dd></div>
          : <div><dt>Mã điểm tồn liên kết</dt><dd>{detail.location?.code}</dd></div>}
        <div><dt>Trạng thái điểm tồn</dt><dd>{detail.is_active ? 'Đang hoạt động' : 'Ngừng hoạt động'}</dd></div>
      </dl>
      {!editing && isLocation && !detail.is_central && detail.actions.includes('inventory.location_catalog.map') &&
        (detail.mapping_locked
          ? <p>Đã phát sinh nghiệp vụ. Không thể đổi liên kết cửa hàng.</p>
          : detail.store_code
            ? <p>Tra mã {detail.store_code} trong <a href="/warehouse/catalog/stores">Danh mục cửa hàng</a> để xem liên kết.</p>
            : detail.is_active && <p>Để liên kết điểm {detail.code}, mở <a href="/warehouse/catalog/stores">Danh mục cửa hàng</a>,
              chọn Thêm mới cửa hàng và tra mã điểm {detail.code}. Nếu cửa hàng đã tồn tại, tra mã cửa hàng rồi chọn Chỉnh sửa.</p>)}
      {!editing && !isLocation && detail.mapping_locked && <p>Đã phát sinh nghiệp vụ. Không thể đổi điểm tồn.</p>}
      {isLocation && 'contact_name' in detail && <dl className="catalog-info">
        <div><dt>Người phụ trách</dt><dd>{detail.contact_name || 'Chưa khai báo'}</dd></div>
        <div><dt>Số điện thoại người phụ trách</dt><dd>{detail.contact_phone || 'Chưa khai báo'}</dd></div>
        <div><dt>Diện tích</dt><dd>{detail.area_sqm ? `${Number(detail.area_sqm).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} m²` : 'Chưa khai báo'}</dd></div>
      </dl>}
        <h3>Nhật ký thay đổi</h3>
        {detail.history.length === 0 ? <p>Chưa có nhật ký.</p> : <ul className="catalog-history">
          {detail.history.map(row => <li key={row.id}><strong>{row.actor}</strong>
            <p>{new Date(row.at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })} · {row.reason}</p>
            <details><summary>Dữ liệu trước và sau</summary><pre>{JSON.stringify({ 'Trước': row.before, 'Sau': row.after }, null, 2)}</pre></details>
          </li>)}
        </ul>}
        <CatalogPagination page={detail.history_page} pages={detail.history_pages} onPage={setHistoryPage} />
    </section>}
  </div>
}
