import { useState } from 'react'
import type { Connection, Demand, Supply } from '../types'

interface Props {
  connection: Connection
  demand?: Demand
  supplies: Supply[]
  onSuccess: (connectionId: string) => void
  onBack: () => void
}

const METHODS = ['支付宝', '微信支付', '对公转账']

export default function Payment({ connection, demand, supplies, onSuccess, onBack }: Props) {
  const [method, setMethod] = useState(METHODS[0])
  const [paying, setPaying] = useState(false)
  const [done, setDone] = useState(false)
  const [txnId, setTxnId] = useState('')

  const items = connection.supplyIds
    .map((id) => supplies.find((s) => s.id === id))
    .filter((s): s is Supply => Boolean(s))
  const total = items.reduce((sum, s) => sum + s.price * (demand?.quantity || 1), 0)

  function pay() {
    setPaying(true)
    setTimeout(() => {
      setTxnId(`PAY${Date.now().toString().slice(-8)}`)
      setPaying(false)
      setDone(true)
      onSuccess(connection.id)
    }, 800)
  }

  if (done) {
    return (
      <div className="page">
        <div className="card pay-success">
          <div className="pay-check">✓</div>
          <h2>支付成功（演示）</h2>
          <p>
            意向单 {connection.id} · {method} · <strong>¥{total.toLocaleString()}</strong>
          </p>
          <p className="hint">支付流水号：{txnId}（模拟生成，未发生真实交易）</p>
          <button className="primary-btn" onClick={onBack}>
            返回意向单
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      <div className="demo-tip">收银台为演示页面：选择支付方式后点击确认支付即可模拟完成，不产生真实交易。</div>
      <section className="card">
        <div className="connection-head">
          <h2>收银台</h2>
          <span className="hint">意向单 {connection.id}</span>
        </div>
        <p>
          {demand ? `${demand.product} × ${demand.quantity}` : '需求信息缺失'} · 供应商{' '}
          {items.map((s) => s.supplierId).join('、')}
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
            {items.map((s) => (
              <tr key={s.id}>
                <td>{s.supplierId}</td>
                <td>{s.category}</td>
                <td>¥{s.price}</td>
                <td>{demand?.quantity || 1}</td>
                <td>¥{(s.price * (demand?.quantity || 1)).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="connection-total">应付金额：¥{total.toLocaleString()}</p>
      </section>

      <section className="card">
        <h2>支付方式</h2>
        <div className="pay-methods">
          {METHODS.map((m) => (
            <div key={m} className={`pay-method ${method === m ? 'selected' : ''}`} role="button" tabIndex={0} onClick={() => setMethod(m)} onKeyDown={(e) => e.key === 'Enter' && setMethod(m)}>
              <input type="radio" name="pay-method" checked={method === m} readOnly />
              {m}
            </div>
          ))}
        </div>
        <div className="pay-actions">
          <button className="secondary-btn" onClick={onBack}>
            返回意向单
          </button>
          <button className="primary-btn" onClick={pay} disabled={paying}>
            {paying ? '支付处理中…' : `确认支付 ¥${total.toLocaleString()}`}
          </button>
        </div>
      </section>
    </div>
  )
}
