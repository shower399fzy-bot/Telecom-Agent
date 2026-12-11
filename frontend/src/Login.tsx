import { Eye, EyeOff, Globe2, LoaderCircle, LockKeyhole, RadioTower, Smartphone, Wallet } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from './api'
import { createSession } from './storage'
import type { Session } from './storage'

export function Brand() {
  return <div className="brand"><span className="brand-mark"><RadioTower size={22} /></span><span>电信客服</span></div>
}

export function Login({ onLogin, notice }: { onLogin: (session: Session) => void; notice: string | null }) {
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (waiting) return
    setWaiting(true)
    setError(null)
    try {
      onLogin(createSession(await api.login(phone.trim(), password)))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '登录失败，请重试。')
    } finally {
      setWaiting(false)
    }
  }

  return (
    <main className="login-layout">
      <section className="login-brand" aria-label="电信客服服务">
        <Brand />
        <div className="login-intro">
          <div className="network-art" aria-hidden="true">
            <i /><i /><i /><i /><i /><i />
            <div className="network-center"><RadioTower size={62} strokeWidth={1.25} /></div>
            <span className="network-node node-one" /><span className="network-node node-two" />
            <span className="network-node node-three" />
          </div>
          <h1>在线办理<br />电信业务</h1>
          <p>查话费、选套餐、办漫游，一个会话就能完成。</p>
        </div>
        <div className="login-services">
          <span><Wallet size={17} /> 话费充值</span>
          <span><Globe2 size={17} /> 国际漫游</span>
          <span><Smartphone size={17} /> 套餐办理</span>
        </div>
      </section>

      <section className="login-content" aria-labelledby="sign-in-title">
        <div className="login-form-wrap">
          <div className="login-mobile-brand"><Brand /></div>
          <h2 id="sign-in-title">手机号登录</h2>
          <p className="login-description">登录后，可以查询和办理当前号码的业务。</p>
          <form className="login-form" onSubmit={signIn}>
            <label htmlFor="phone">手机号</label>
            <div className="input-field">
              <Smartphone size={18} aria-hidden="true" />
              <input id="phone" type="tel" autoComplete="username" inputMode="tel" required
                pattern={'\\+?[0-9]{6,15}'} title="请输入 6 至 15 位手机号，可带国际区号"
                placeholder="请输入手机号" value={phone} onChange={(event) => setPhone(event.target.value)} />
            </div>
            <label htmlFor="password">密码</label>
            <div className="input-field">
              <LockKeyhole size={18} aria-hidden="true" />
              <input id="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required
                maxLength={128} placeholder="请输入密码" value={password} onChange={(event) => setPassword(event.target.value)} />
              <button type="button" className="icon-button password-toggle" aria-label={showPassword ? '隐藏密码' : '显示密码'}
                onClick={() => setShowPassword(!showPassword)}>
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
            {(error || notice) && <p className="form-error" role="alert">{error ?? notice}</p>}
            <button type="submit" className="primary-button login-submit" disabled={waiting}>
              {waiting && <LoaderCircle className="spinner" size={18} />}{waiting ? '正在登录…' : '登录'}
            </button>
          </form>
        </div>
      </section>
    </main>
  )
}
