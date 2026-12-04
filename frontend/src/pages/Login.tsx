import { useState } from 'react'
import { ApiError } from '../api/client'
import type { RegisterInput } from '../api/client'
import { USERS } from '../mock/data'
import type { User } from '../types'

interface Props {
  onLogin: (account: string, password: string) => Promise<void>
  onRegister: (payload: RegisterInput) => Promise<void>
  serverError?: string
}

type Mode = 'login' | 'register'

const ACCOUNT_PATTERN = /^[A-Za-z0-9_-]{2,32}$/

export default function Login({ onLogin, onRegister, serverError }: Props) {
  const [mode, setMode] = useState<Mode>('login')
  const [account, setAccount] = useState('jia')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState<'buyer' | 'supplier'>('buyer')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function switchMode(next: Mode) {
    setMode(next)
    setError('')
    setPassword('')
    setConfirm('')
    if (next === 'register') {
      setAccount('')
      setName('')
      setRole('buyer')
    } else {
      setAccount('jia')
    }
  }

  function validateRegister() {
    if (!ACCOUNT_PATTERN.test(account.trim())) {
      setError('账号需为 2–32 位字母、数字、下划线或短横线。')
      return false
    }
    if (password.length < 6) {
      setError('密码至少 6 位。')
      return false
    }
    if (password !== confirm) {
      setError('两次输入的密码不一致。')
      return false
    }
    return true
  }

  async function submit() {
    if (mode === 'login') {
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
      return
    }

    if (!validateRegister()) return
    setError('')
    setSubmitting(true)
    try {
      await onRegister({
        account: account.trim(),
        password,
        name: name.trim(),
        role,
      })
    } catch (err) {
      if (err instanceof ApiError && err.code === 40901) {
        setError('该账号已存在，换一个账号名试试。')
      } else if (err instanceof ApiError && err.code === 40001) {
        setError('注册信息不符合要求，请检查账号字符、长度和密码位数。')
      } else {
        setError(err instanceof Error ? err.message : '注册失败，请稍后重试')
      }
    } finally {
      setSubmitting(false)
    }
  }

  function fill(user: User) {
    setMode('login')
    setAccount(user.id)
    setPassword('123456')
    setConfirm('')
    setError('')
  }

  return (
    <div className="login-page">
      <div className="login-hero">
        <span className="brand-logo">Outsea</span>
        <h1>出海企业生产对接平台</h1>
        <p>为海外产品对接生产伙伴，比较部件报价，与供应商沟通合作。</p>
        <p className="hint">
          演示环境：密码统一为 123456；登录后可随时在右上角切换账号，体验买卖双方双视角。
        </p>
      </div>

      <p className="demo-preview-entry"><a href="/demo/selection.html">免登录体验 AI 找厂 →</a></p>

      <div className="login-layout">
        <section className="card login-form">
          <div className="auth-tabs">
            <button
              type="button"
              className={`auth-tab ${mode === 'login' ? 'active' : ''}`}
              onClick={() => switchMode('login')}
            >
              账号登录
            </button>
            <button
              type="button"
              className={`auth-tab ${mode === 'register' ? 'active' : ''}`}
              onClick={() => switchMode('register')}
            >
              注册账号
            </button>
          </div>

          {mode === 'login' ? (
            <>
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
            </>
          ) : (
            <>
              <h2>注册新账号</h2>
              <p className="hint auth-hint">新账号从空数据开始：先发布需求，再匹配厂商、建立意向单。</p>
              <label className="field">
                <span>账号</span>
                <input
                  value={account}
                  onChange={(e) => setAccount(e.target.value)}
                  placeholder="2–32 位字母、数字、_ 或 -"
                  autoComplete="username"
                />
              </label>
              <label className="field">
                <span>名称（可选）</span>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="如：深圳某某科技"
                  autoComplete="organization"
                />
              </label>
              <label className="field">
                <span>身份</span>
                <select value={role} onChange={(e) => setRole(e.target.value as 'buyer' | 'supplier')}>
                  <option value="buyer">需求方 · 找厂 / 采购</option>
                  <option value="supplier">供给方 · 工厂 / 供应商</option>
                </select>
              </label>
              <label className="field">
                <span>密码</span>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="至少 6 位"
                  autoComplete="new-password"
                />
              </label>
              <label className="field">
                <span>确认密码</span>
                <input
                  type="password"
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && void submit()}
                  placeholder="再输入一次密码"
                  autoComplete="new-password"
                />
              </label>
            </>
          )}

          {(error || serverError) && <div className="error-bar">{error || serverError}</div>}
          <button className="primary-btn login-btn" onClick={() => void submit()} disabled={submitting}>
            {submitting ? (mode === 'login' ? '登录中…' : '注册中…') : mode === 'login' ? '登 录' : '注册并进入'}
          </button>
          <p className="auth-switch">
            {mode === 'login' ? '还没有账号？' : '已有账号？'}
            <button type="button" className="link-btn" onClick={() => switchMode(mode === 'login' ? 'register' : 'login')}>
              {mode === 'login' ? '注册一个，从零体验' : '返回登录'}
            </button>
          </p>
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
