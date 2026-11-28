import { useState } from 'react'
import { USERS } from '../mock/data'
import type { User } from '../types'

const DEMO_PASSWORD = '123456'

interface Props {
  onLogin: (user: User) => void
}

export default function Login({ onLogin }: Props) {
  const [account, setAccount] = useState('jia')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  function submit() {
    const user = USERS.find((u) => u.id === account.trim())
    if (!user || password !== DEMO_PASSWORD) {
      setError('账号或密码错误。请选择下方演示账号，密码统一为 123456。')
      return
    }
    setError('')
    onLogin(user)
  }

  function fill(user: User) {
    setAccount(user.id)
    setPassword(DEMO_PASSWORD)
    setError('')
  }

  return (
    <div className="login-page">
      <div className="login-hero">
        <span className="brand-logo">Outsea</span>
        <h1>客商对接智能系统</h1>
        <p>需求发布 · 供给上架 · AI 匹配撮合 · 买卖双方私信</p>
        <p className="hint">演示环境：账号密码仅为界面模拟，密码统一为 123456；登录后可随时在右上角切换账号，体验买卖双方双视角。</p>
      </div>

      <div className="login-layout">
        <section className="card login-form">
          <h2>账号登录</h2>
          <label className="field">
            <span>账号</span>
            <input value={account} onChange={(e) => setAccount(e.target.value)} placeholder="如：jia" autoComplete="username" />
          </label>
          <label className="field">
            <span>密码</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && submit()}
              placeholder="演示密码：123456"
              autoComplete="current-password"
            />
          </label>
          {error && <div className="error-bar">{error}</div>}
          <button className="primary-btn login-btn" onClick={submit}>
            登 录
          </button>
        </section>

        <section className="login-accounts">
          <h3 className="login-subtitle">演示账号（点击自动填充）</h3>
          {USERS.map((u) => (
            <div
              className={`card login-card ${account === u.id ? 'selected' : ''}`}
              key={u.id}
              role="button"
              tabIndex={0}
              onClick={() => fill(u)}
              onKeyDown={(e) => e.key === 'Enter' && fill(u)}
            >
              <strong>
                {u.name} <span className="supply-id">{u.id}</span>
              </strong>
              <span className="badge recommend">{u.role === 'buyer' ? '需求方' : '供给方'}</span>
              <p className="hint">{u.detail}</p>
            </div>
          ))}
        </section>
      </div>
    </div>
  )
}
