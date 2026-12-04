import { useState } from 'react'
import { api, ApiError } from '../api/client'
import { connectionTotal } from '../lib/connection'
import { formatMoney } from '../lib/format'
import { supplierLabel } from '../mock/data'
import type { Connection } from '../types'

interface Props {
  connection: Connection
  onPaid: (connection: Connection) => void
  onBack: () => void
}

const METHODS = ['支付宝', '微信支付', '对公转账']

export default function Payment({ connection, onPaid, onBack }: Props) {
  const [method, setMethod] = useState(METHODS[0])
  const [paying, setPaying] = useState(false)
  const [error, setError] = useState('')
  const [needsCheck, setNeedsCheck] = useState(false)
  const paid = connection.status === 'paid' ? connection : null

  const items = connection.items || []
  const total = connectionTotal(connection)

  async function checkStatus() {
    try {
      const updated = await api.getConnection(connection.id)
      onPaid(updated)
      setNeedsCheck(false)
      setError(updated.status === 'connected' ? '意向单仍待支付，请确认后重试。' : '')
    } catch {
      setNeedsCheck(true)
      setError('暂时无法核对支付结果，请恢复网络后查询。')
    }
  }

  async function pay() {
    setPaying(true)
    setError('')
    try {
      if (needsCheck) await checkStatus()
      else onPaid(await api.payConnection(connection.id, method))
    } catch (err) {
      if (err instanceof ApiError && [40902, 50001].includes(err.code)) await checkStatus()
      else setError(err instanceof Error ? err.message : '支付失败，请稍后重试')
    } finally {
      setPaying(false)
    }
  }

  if (connection.status === 'cancelled') return <section className="card"><h2>意向单已取消</h2><button onClick={onBack}>返回意向单</button></section>

  if (paid) {
    return (
      <div className="page">
        <div className="card pay-success">
          <div className="pay-check">✓</div>
          <h2>支付成功（演示）</h2>
          <p>
            意向单 {paid.id} · {paid.paymentMethod} · <strong>{formatMoney(paid.totalAmount)}</strong>
          </p>
          <p className="hint">支付流水号：{paid.txnNo}（服务端模拟生成，未发生真实交易）</p>
          <button className="primary-btn" onClick={onBack}>
            返回意向单
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      <div className="demo-tip">
        收银台为演示页面：选择支付方式后点击确认支付即可模拟完成，支付状态会写入意向单，刷新不丢失。
      </div>
      <section className="card">
        <div className="connection-head">
          <h2>收银台</h2>
          <span className="hint">意向单 {connection.id}</span>
        </div>
        <p>
          共 {items.length} 条供给 · 供应商 {[...new Set(items.map((item) => item.supplierId))].map(supplierLabel).join('、')}
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>供应商</th>
              <th>品类</th>
              <th>单价</th>
              <th>数量</th>
              <th>小计</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.supplyId}>
                <td data-label="供应商">{supplierLabel(item.supplierId)}</td>
                <td data-label="品类">{item.category}</td>
                <td data-label="单价">{formatMoney(item.unitPrice)}</td>
                <td data-label="数量">{item.quantity}</td>
                <td data-label="小计">{formatMoney(item.subtotal)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="connection-total">应付金额：{formatMoney(total)}</p>
      </section>

      <section className="card">
        <h2>支付方式</h2>
        <div className="pay-methods">
          {METHODS.map((item) => (
            <div
              key={item}
              className={`pay-method ${method === item ? 'selected' : ''}`}
              role="button"
              tabIndex={0}
              onClick={() => setMethod(item)}
              onKeyDown={(e) => e.key === 'Enter' && setMethod(item)}
            >
              <input type="radio" name="pay-method" checked={method === item} readOnly />
              {item}
            </div>
          ))}
        </div>
        {error && <div className="error-bar">{error}</div>}
        <div className="pay-actions">
          <button className="secondary-btn" onClick={onBack}>
            返回意向单
          </button>
          <button className="primary-btn" onClick={() => void pay()} disabled={paying}>
            {paying ? '处理中…' : needsCheck ? '查询支付结果' : `确认支付 ${formatMoney(total)}`}
          </button>
        </div>
      </section>
    </div>
  )
}
