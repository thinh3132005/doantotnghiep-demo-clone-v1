import { useState, type FormEvent } from 'react'
import './login.css'

type LoginPageProps = {
  warehouse?: boolean
  username: string
  password: string
  onUsername: (value: string) => void
  onPassword: (value: string) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  busy: boolean
  message: string
}

function LoginBrand() {
  return (
    <div className="login-brand">
      <span className="login-brand-mark" aria-hidden="true"><span /><span /><span /><span /></span>
      <span className="login-brand-name">
        <strong>Hệ thống bán lẻ</strong>
        <small>BÁN HÀNG · KHO HÀNG</small>
      </span>
    </div>
  )
}

function RetailIllustration() {
  return <div className="login-visual" aria-hidden="true">
    <div className="login-orbit login-orbit-one" />
    <div className="login-orbit login-orbit-two" />
    <div className="login-preview">
      <div className="login-preview-rail">
        <span className="login-preview-glyph" />
        <span /><span /><span /><span />
      </div>
      <div className="login-preview-main">
        <div className="login-preview-top">
          <span>TỔNG QUAN VẬN HÀNH</span>
          <span className="login-preview-top-dots"><i /><i /><i /></span>
        </div>
        <div className="login-preview-cards">
          <div><span>Doanh thu</span><strong className="login-preview-value login-preview-value-long" /><small /></div>
          <div><span>Đơn hàng</span><strong className="login-preview-value" /><small /></div>
          <div><span>Tồn kho</span><strong className="login-preview-value login-preview-value-short" /><small /></div>
        </div>
        <div className="login-preview-chart">
          <div className="login-preview-chart-heading">
            <span>Xu hướng hoạt động</span>
            <span className="login-preview-chart-key"><i /> Theo thời gian</span>
          </div>
          <svg viewBox="0 0 480 156" preserveAspectRatio="none" focusable="false">
            <path className="login-chart-grid" d="M0 34H480 M0 82H480 M0 130H480" />
            <defs>
              <linearGradient id="login-chart-fill" x1="0" x2="0" y1="0" y2="1">
                <stop stopColor="#6E9BFF" stopOpacity=".31" />
                <stop offset="1" stopColor="#6E9BFF" stopOpacity="0" />
              </linearGradient>
            </defs>
            <path fill="url(#login-chart-fill)" d="M0 118 C40 110 55 119 82 99 S140 109 174 78 S226 96 260 64 S310 76 348 41 S414 67 480 19 V156 H0Z" />
            <path className="login-chart-line" d="M0 118 C40 110 55 119 82 99 S140 109 174 78 S226 96 260 64 S310 76 348 41 S414 67 480 19" />
            <circle cx="348" cy="41" r="5" fill="#A9C3FF" stroke="#435FBE" strokeWidth="3" />
          </svg>
        </div>
      </div>
    </div>
    <div className="login-floating-card">
      <span className="login-floating-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d="m3 8 9-5 9 5v11l-9 5-9-5V8Z" /><path d="m3 8 9 5 9-5M12 13v11" />
        </svg>
      </span>
      <span><strong>Kho hàng</strong><small>Theo dõi theo từng điểm</small></span>
      <span className="login-floating-status" />
    </div>
  </div>
}

function PasswordVisibilityIcon({ visible }: { visible: boolean }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    {visible ? <><path d="M3 3l18 18" /><path d="M10.6 5.2A10.8 10.8 0 0 1 12 5c5.4 0 9.2 5.2 9.8 6-.3 1.2-1.7 3.5-3.9 5.2M6.1 6.1C3.8 7.5 2.4 10 2.2 11c.6 2 4.4 6 9.8 6 1.2 0 2.3-.2 3.3-.6" /><path d="M10 10a2.8 2.8 0 0 0 4 4" /></> : <><path d="M2.2 12s3.5-6 9.8-6 9.8 6 9.8 6-3.5 6-9.8 6-9.8-6-9.8-6Z" /><circle cx="12" cy="12" r="3" /></>}
  </svg>
}

export default function LoginPage({ warehouse, username, password, onUsername, onPassword, onSubmit, busy, message }: LoginPageProps) {
  const [showPassword, setShowPassword] = useState(false)

  return <main className={warehouse ? 'login-layout warehouse-login' : 'login-layout'}>
    {warehouse ? <section className="warehouse-login-intro" aria-labelledby="warehouse-login-name">
      <svg aria-hidden="true" width="54" height="54" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.35" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 9.5 12 4l9 5.5V20H3zM7 20v-8h10v8M7 16h10" />
      </svg>
      <div>
        <h1 id="warehouse-login-name">Web Kho</h1>
        <p>Quản lý tồn kho, mua hàng và nhận hàng theo điểm tồn.</p>
      </div>
    </section> : <section className="login-intro" aria-label="Giới thiệu hệ thống">
      <LoginBrand />
      <div className="login-intro-content">
        <span className="login-intro-eyebrow"><span /> KHÔNG GIAN VẬN HÀNH THỐNG NHẤT</span>
        <h1>Mọi vận hành.<br /><em>Một góc nhìn.</em></h1>
        <p>Kết nối bán hàng, kho hàng và dữ liệu trên cùng một không gian làm việc, rõ ràng trong từng quyết định.</p>
      </div>
      <RetailIllustration />
      <div className="login-intro-footer">
        <span>BÁN HÀNG</span><i /><span>KHO HÀNG</span><i /><span>PHÂN TÍCH</span>
      </div>
    </section>}

    <section className="login-form-side" aria-labelledby="login-title">
      {!warehouse && <div className="login-side-top"><span className="login-side-dot" /> ỨNG DỤNG NỘI BỘ</div>}
      <div className="login-card">
        {!warehouse && <><div className="login-form-emblem" aria-hidden="true">
          <span className="login-brand-mark"><span /><span /><span /><span /></span>
        </div>
        <p className="login-form-eyebrow">DÀNH CHO NHÂN VIÊN</p></>}
        <h2 id="login-title">{warehouse ? 'Đăng nhập Web Kho' : 'Chào mừng trở lại'}</h2>
        <p className="login-form-description">Đăng nhập để tiếp tục công việc trong khu vực được phân quyền của bạn.</p>

        {message && <div className="login-error" role="alert">
          <span className="login-error-icon" aria-hidden="true">!</span>
          <span>{message}</span>
        </div>}

        <form onSubmit={onSubmit} aria-busy={busy}>
          <div className="login-field">
            <label htmlFor="staff-username">Tên đăng nhập</label>
            <input id="staff-username" name="username" type="text" value={username} onChange={event => onUsername(event.target.value)} autoComplete="username" placeholder="Nhập tên đăng nhập" required />
          </div>
          <div className="login-field">
            <label htmlFor="staff-password">Mật khẩu</label>
            <div className="login-password-wrap">
              <input id="staff-password" name="password" type={showPassword ? 'text' : 'password'} value={password} onChange={event => onPassword(event.target.value)} autoComplete="current-password" placeholder="Nhập mật khẩu" required />
              <button type="button" className="login-password-toggle" onClick={() => setShowPassword(value => !value)} aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'} aria-pressed={showPassword}>
                <PasswordVisibilityIcon visible={showPassword} />
              </button>
            </div>
          </div>
          <button className="login-submit" type="submit" disabled={busy}>
            {busy ? <><span className="login-button-spinner" aria-hidden="true" />Đang đăng nhập…</> : <>
              Đăng nhập
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14m-6-6 6 6-6 6" /></svg>
            </>}
          </button>
        </form>
        <p className="login-access-note">
          <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="10" width="14" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></svg>
          Chỉ dành cho tài khoản nội bộ đã được phân quyền
        </p>
        <a className="login-back-link" href="/"><span aria-hidden="true">←</span> Về website khách hàng</a>
      </div>
      {!warehouse && <footer className="login-side-footer">© Hệ thống bán lẻ. Ứng dụng nội bộ.</footer>}
    </section>
  </main>
}
