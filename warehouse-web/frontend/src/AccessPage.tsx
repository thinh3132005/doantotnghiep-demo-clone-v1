import { useState, type FormEvent } from 'react'

type Choice = { code: string; label: string }
type Location = { code: string; name: string }
type ProfileGrant = Choice & { actions: string[] }
type AccessResponse = {
  subject: {
    username: string
    active: boolean
    profiles: ProfileGrant[]
    locations: Location[]
  }
  options: {
    profiles: Choice[]
    actions: Choice[]
    locations: Location[]
  }
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { detail?: string }
    return payload.detail || `Yêu cầu thất bại (${response.status}).`
  } catch {
    return `Yêu cầu thất bại (${response.status}).`
  }
}

export default function AccessPage({ csrfToken }: { csrfToken: string }) {
  const [username, setUsername] = useState('')
  const [access, setAccess] = useState<AccessResponse | null>(null)
  const [operation, setOperation] = useState<'grant' | 'revoke'>('grant')
  const [kind, setKind] = useState<'profile' | 'action' | 'location'>('profile')
  const [profile, setProfile] = useState('')
  const [actionCode, setActionCode] = useState('')
  const [locationCode, setLocationCode] = useState('')
  const [reason, setReason] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState(false)
  const [busy, setBusy] = useState(false)

  async function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setMessage('')
    setAccess(null)
    try {
      const query = new URLSearchParams({ username: username.trim() })
      const response = await fetch(`/api/admin/access/?${query}`, { credentials: 'same-origin' })
      if (!response.ok) throw new Error(await readError(response))
      const result = await response.json() as AccessResponse
      setAccess(result)
      setProfile(result.options.profiles[0]?.code || '')
      setActionCode(result.options.actions[0]?.code || '')
      setLocationCode(result.options.locations[0]?.code || '')
    } catch (caught) {
      setError(true)
      setMessage(caught instanceof Error ? caught.message : 'Không tra cứu được tài khoản.')
    } finally {
      setBusy(false)
    }
  }

  async function changeAccess(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!access) return
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch('/api/admin/access/', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({
          username: access.subject.username,
          operation,
          kind,
          profile,
          action_code: actionCode,
          location_code: locationCode,
          reason: reason.trim(),
        }),
      })
      if (!response.ok) throw new Error(await readError(response))
      setAccess(await response.json() as AccessResponse)
      setReason('')
      setError(false)
      setMessage('Đã lưu thay đổi và ghi nhật ký kiểm toán.')
    } catch (caught) {
      setError(true)
      setMessage(caught instanceof Error ? caught.message : 'Không thay đổi được quyền truy cập.')
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="content-heading"><div><p className="page-eyebrow">ADMIN PANEL</p><h1>Tài khoản & quyền</h1><p className="page-description">Tra cứu tài khoản nội bộ hiện có và thay đổi quyền, phạm vi điểm với lý do được ghi audit.</p></div></div>
    <section className="surface-panel access-panel">
      <div className="panel-title"><div><p className="section-kicker">TRA CỨU</p><h2>Tài khoản nội bộ</h2></div></div>
      <form className="access-lookup" onSubmit={lookup}>
        <label>Tên đăng nhập<input value={username} onChange={event => setUsername(event.target.value)} placeholder="Nhập đúng tên đăng nhập" required /></label>
        <button className="primary-button" type="submit" disabled={busy}>Tra cứu</button>
      </form>
    </section>
    {message && <p className={error ? 'alert-message' : 'access-success'} role={error ? 'alert' : 'status'}>{message}</p>}
    {access && <>
      <section className="surface-panel access-panel" aria-label="Quyền hiện tại">
        <div className="panel-title"><div><p className="section-kicker">PHÂN CÔNG HIỆN TẠI</p><h2>{access.subject.username}</h2></div><span className="soft-badge">{access.subject.active ? 'Đang hoạt động' : 'Ngừng hoạt động'}</span></div>
        <div className="access-grants">
          <div><h3>Hồ sơ và thao tác</h3>{access.subject.profiles.length ? <ul>{access.subject.profiles.map(grant => <li key={grant.code}><strong>{grant.label}</strong>{grant.actions.length ? <small>{grant.actions.join(', ')}</small> : <small>Chưa có quyền thao tác</small>}</li>)}</ul> : <p>Chưa gán hồ sơ quyền.</p>}</div>
          <div><h3>Điểm phụ trách</h3>{access.subject.locations.length ? <ul>{access.subject.locations.map(location => <li key={location.code}><strong>{location.code}</strong><small>{location.name}</small></li>)}</ul> : <p>Chưa gán điểm tồn.</p>}</div>
        </div>
      </section>
      <section className="surface-panel access-panel" aria-label="Thay đổi quyền truy cập">
        <div className="panel-title"><div><p className="section-kicker">THAY ĐỔI CÓ AUDIT</p><h2>Gán hoặc thu hồi</h2></div></div>
        <form className="access-change" onSubmit={changeAccess}>
          <label>Thao tác<select value={operation} onChange={event => setOperation(event.target.value as 'grant' | 'revoke')}><option value="grant">Gán</option><option value="revoke">Thu hồi</option></select></label>
          <label>Loại quyền<select value={kind} onChange={event => setKind(event.target.value as 'profile' | 'action' | 'location')}><option value="profile">Hồ sơ quyền</option><option value="action">Quyền thao tác</option><option value="location">Điểm phụ trách</option></select></label>
          {kind !== 'location' && <label>Hồ sơ quyền<select value={profile} onChange={event => setProfile(event.target.value)} required>{access.options.profiles.map(choice => <option key={choice.code} value={choice.code}>{choice.label}</option>)}</select></label>}
          {kind === 'action' && <label>Quyền thao tác<select value={actionCode} onChange={event => setActionCode(event.target.value)} required>{access.options.actions.map(choice => <option key={choice.code} value={choice.code}>{choice.label}</option>)}</select></label>}
          {kind === 'location' && <label>Điểm tồn<select value={locationCode} onChange={event => setLocationCode(event.target.value)} required>{access.options.locations.map(location => <option key={location.code} value={location.code}>{location.code} · {location.name}</option>)}</select></label>}
          <label className="access-reason">Lý do<textarea value={reason} onChange={event => setReason(event.target.value)} rows={3} required /></label>
          <button className="primary-button" type="submit" disabled={busy || (kind === 'location' && !locationCode)}>Lưu thay đổi</button>
        </form>
      </section>
    </>}
  </>
}
