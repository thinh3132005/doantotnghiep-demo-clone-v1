import { useEffect, useState, type FormEvent } from 'react'

type Role = 'ADMIN' | 'MANAGER' | 'STAFF'
type AccessRole = { code: Role; label: string; defaults: string[]; allowed: string[] }
type Account = {
  id: number; username: string; full_name: string; role: Role; actions: string[];
  registration_eligible?: boolean;
  routes?: string[]; all_points: boolean; enabled: boolean; points: string[]; legacy: boolean; roles: Role[];
}
type Directory = {
  central: string | null; route_options: {code: string; name: string}[];
  subject: Account | null; roles: AccessRole[];
  groups: Record<string, Record<string, string>>;
  points: { code: string; name: string }[];
}
const endpoint = '/api/inventory/access/'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: 'same-origin', ...init })
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail || 'Không thể quản lý tài khoản Kho.')
  return body as T
}

export default function WarehouseAccessPage({ csrfToken }: { csrfToken: string }) {
  const [directory, setDirectory] = useState<Directory | null>(null)
  const [lookup, setLookup] = useState('')
  const [account, setAccount] = useState<Account | null>(null)
  const [create, setCreate] = useState(true)
  const [username, setUsername] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<Role>('STAFF')
  const [actions, setActions] = useState<string[]>([])
  const [allPoints, setAllPoints] = useState(false)
  const [routes, setRoutes] = useState<string[]>([])
  const [points, setPoints] = useState<string[]>([])
  const [enabled, setEnabled] = useState(true)
  const [approvedConversion, setApprovedConversion] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request<Directory>(endpoint, { signal: controller.signal }).then(result => {
      if (controller.signal.aborted) return
      setDirectory(result)
      setActions(result.roles.find(item => item.code === 'STAFF')?.defaults ?? [])
    }).catch(cause => {
      if (!controller.signal.aborted) setError(String(cause.message))
    })
    return () => controller.abort()
  }, [])

  function show(subject: Account) {
    setAccount(subject)
    setCreate(false)
    setUsername(subject.username)
    setFullName(subject.full_name)
    setPassword('')
    setRole(subject.role)
    const allowed = directory?.roles.find(item => item.code === subject.role)?.allowed
    setActions(allowed ? subject.actions.filter(code => allowed.includes(code)) : subject.actions)
    setAllPoints(subject.all_points)
    setRoutes(subject.routes ?? [])
    setPoints(subject.points)
    setEnabled(subject.enabled)
    setReason('')
    setApprovedConversion(false)
  }

  function selectRole(value: Role) {
    const preset = directory?.roles.find(item => item.code === value)
    setRole(value)
    setActions(current => create ? preset?.defaults ?? [] : current.filter(code => preset?.allowed.includes(code)))
    setAllPoints(current => value !== 'STAFF' && (create || current))
  }

  function newAccount() {
    setCreate(true)
    setAccount(null)
    setUsername('')
    setFullName('')
    setPassword('')
    setRole('STAFF')
    setActions(directory?.roles.find(item => item.code === 'STAFF')?.defaults ?? [])
    setAllPoints(false)
    setPoints([])
    setRoutes([])
    setEnabled(true)
    setError('')
    setMessage('')
  }

  async function find(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await request<Directory>(endpoint + '?' + new URLSearchParams({ username: lookup.trim() }))
      setDirectory(result)
      if (result.subject) show(result.subject)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không tìm thấy tài khoản.')
    } finally {
      setBusy(false)
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const saved = await request<Account>(endpoint, {
        method: create ? 'POST' : 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          username, role, routes: role === 'STAFF' && directory?.central && points.includes(directory.central) ? routes : [], all_points: allPoints, points: allPoints ? [] : points, actions, enabled,
          ...(create ? { full_name: fullName, password } : { reason, replace_legacy: approvedConversion }),
        }),
      })
      show(saved)
      setMessage('Đã lưu phân quyền Kho và nhật ký thay đổi.')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không thể lưu quyền Kho.')
    } finally {
      setBusy(false)
    }
  }

  const selectedRole = directory?.roles.find(item => item.code === role)
  return <>
    <div className="content-heading"><h1>Tài khoản & quyền Kho</h1></div>
    <section className="surface-panel access-panel">
      <div className="panel-title"><h2>Tra cứu tài khoản</h2>
        <button className="secondary-button" type="button" onClick={newAccount} disabled={busy || !directory}>Thêm tài khoản</button>
      </div>
      <form className="access-lookup" onSubmit={find}>
        <label>Tên đăng nhập<input value={lookup} onChange={event => setLookup(event.target.value)} required /></label>
        <button className="primary-button" type="submit" disabled={busy || !directory}>Tra cứu</button>
      </form>
      {error && <p role="alert" className="alert-message">{error}</p>}
      {message && <p role="status" className="access-success">{message}</p>}
    </section>

    {directory && <section className="surface-panel access-panel">
      <h2>{create ? 'Thêm tài khoản Kho' : `Phân quyền ${account?.username ?? ''}`}</h2>
      {account && <p>Mã tài khoản {account.id} · {account.full_name || account.username}</p>}
      <form onSubmit={save}>
        <fieldset className="po-form catalog-editor" disabled={busy}>
          {create && <>
            <label>Tên đăng nhập<input autoComplete="username" required maxLength={150} value={username} onChange={event => setUsername(event.target.value)} /></label>
            <label>Họ và tên<input required maxLength={150} value={fullName} onChange={event => setFullName(event.target.value)} /></label>
            <label>Mật khẩu<input type="password" autoComplete="new-password" required maxLength={256} value={password} onChange={event => setPassword(event.target.value)} /></label>
          </>}
          <label>Hồ sơ quyền<select value={role} onChange={event => selectRole(event.target.value as Role)}>
            {directory.roles.map(item => <option key={item.code} value={item.code}>{item.label}</option>)}
          </select></label>
          <label>Phạm vi<select value={allPoints ? 'all' : 'selected'} onChange={event => setAllPoints(event.target.value === 'all')}>
            {role !== 'STAFF' && <option value="all">Toàn bộ điểm tồn, kể cả điểm mới</option>}
            <option value="selected">Các điểm phụ trách</option>
          </select></label>
          <label>Trạng thái Web Kho<select value={enabled ? 'active' : 'inactive'} onChange={event => setEnabled(event.target.value === 'active')}>
            <option value="active">Đang hoạt động</option><option value="inactive">Ngừng truy cập Kho</option>
          </select></label>
          {role === 'STAFF' && directory.central && points.includes(directory.central) && <fieldset className="catalog-editor po-reason">
            <legend>Điểm nhận theo tuyến từ {directory.central}</legend>
            <p>Chỉ dùng để lập phiếu và đề xuất. Không cấp quyền xem tồn hoặc nhận hàng tại đích.</p>
            <div className="warehouse-access-options">{directory.route_options.map(p =>
              <label key={p.code}><input type="checkbox" checked={routes.includes(p.code)}
                onChange={e => setRoutes(e.target.checked ? [...routes,p.code] : routes.filter(x => x !== p.code))} />
                {p.code} · {p.name}</label>)}</div>
          </fieldset>}
          {!allPoints && <fieldset className="catalog-editor po-reason">
            <legend>Điểm phụ trách</legend>
            <div className="warehouse-access-options">
              {directory.points.map(point => <label key={point.code}>
                <input type="checkbox" checked={points.includes(point.code)} onChange={event => {
                  setPoints(current => event.target.checked ? [...current, point.code] : current.filter(code => code !== point.code))
                }} />{point.code} · {point.name}
              </label>)}
            </div>
          </fieldset>}
          <details className="po-reason">
            <summary>Quyền thao tác nâng cao ({actions.length})</summary>
            <p>Bộ mặc định có {selectedRole?.defaults.length ?? 0} quyền.</p>
            <button className="secondary-button" type="button" onClick={() => setActions(selectedRole?.defaults ?? [])}>Dùng bộ quyền mặc định</button>
            <div className="warehouse-access-groups">
              {Object.entries(directory.groups).map(([label, permissions]) => {
                const entries = Object.entries(permissions).filter(([code]) => selectedRole?.allowed.includes(code)
                  && (code !== 'inventory.catalog.register' || (!create && account?.registration_eligible)))
                return entries.length > 0 && <fieldset className="catalog-editor" key={label}>
                  <legend>{label}</legend>
                  <div className="warehouse-access-options">
                    {entries.map(([code, name]) => <label key={code}>
                      <input type="checkbox" checked={actions.includes(code)} onChange={event => {
                        setActions(current => event.target.checked ? [...current, code] : current.filter(action => action !== code))
                      }} />{role === 'STAFF' && code === 'inventory.purchase.create' ? 'Lập PO chờ duyệt'
                        : role === 'STAFF' && code === 'inventory.purchase-price.create' ? 'Lập và gửi duyệt bảng giá' : name}
                    </label>)}
                  </div>
                </fieldset>
              })}
            </div>
          </details>
          {!create && <label className="po-reason">Lý do phân quyền<textarea required maxLength={2000} value={reason} onChange={event => setReason(event.target.value)} /></label>}
          {!create && account?.legacy && <label className="po-reason warehouse-access-confirm">
            <input type="checkbox" checked={approvedConversion} onChange={event => setApprovedConversion(event.target.checked)} />
            Áp dụng thiết lập trên cho Web Kho. Quyền dùng chung hiện có vẫn được lưu.
          </label>}
          <button className="primary-button" type="submit" disabled={busy || (!create && Boolean(account?.legacy) && !approvedConversion)}>
            {busy ? 'Đang xử lý…' : 'Lưu tài khoản'}
          </button>
        </fieldset>
      </form>
    </section>}
  </>
}
