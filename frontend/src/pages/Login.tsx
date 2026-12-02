import { useState } from 'react'
import { ApiError } from '../api/client'
import { USERS } from '../mock/data'
import type { User } from '../types'

interface Props {
  onLogin: (account: string, password: string) => Promise<void>
  serverError?: string
}

export default function Login({ onLogin, serverError }: Props) {
  const [account, setAccount] = useState('jia')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function submit() {
    if (!account.trim() || !password) {
      setError('请输入账号和密码。演示账号密码统一为 123456。')
      return
    }
    setError('')
    setSubmitting(true)
    try {
      await onLogin(account.trim(), password)
    } catch (err) {
      if (err instanceof ApiError && err.code === 40101) {
        setError('账号或密码错误。演示账号密码统一为 123456，点击下方账号可自动填充。')
      } else {
        setError(err instanceof Error ? err.message : '登录失败，请稍后重试')
      }
    } finally {
      setSubmitting(false)
    }
  }

  function fill(user: User) {
    setAccount(user.id)
    setPassword('123456')
    setError('')
  }

  return (
    <div className="login-page">
      <div className="login-hero">
        <span className="brand-logo">Outsea</span>
        <h1>客商对接智能系统</h1>
        <p>需求发布 · 供给上架 · AI 匹配撮合 · 买卖双方私信</p>
        <p className="hint">
          演示环境：密码统一为 123456；登录后可随时在右上角切换账号，体验买卖双方双视角。
        </p>
      </div>

      <p className="demo-preview-entry"><a href="/demo/index.html">免登录体验 OUTSEA 决策工作台 →</a></p>

      <div className="login-layout">
        <section className="card login-form">
          <h2>账号登录</h2>
          <label className="field">
            <span>账号</span>
            <input
              value={account}
              onChange={(e) => setAccount(e.target.value)}
              placeholder="如：jia"
              autoComplete="username"
            />
          </label>
          <label className="field">
            <span>密码</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && void submit()}
              placeholder="演示密码：123456"
              autoComplete="current-password"
            />
          </label>
          {(error || serverError) && <div className="error-bar">{error || serverError}</div>}
          <button className="primary-btn login-btn" onClick={() => void submit()} disabled={submitting}>
            {submitting ? '登录中…' : '登 录'}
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
