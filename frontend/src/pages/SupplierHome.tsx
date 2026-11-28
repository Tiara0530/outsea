import { useState } from 'react'
import type { SupplyInput } from '../api/client'
import type { Connection, Demand, Supply, User } from '../types'

interface Props {
  currentUser: User
  supplies: Supply[]
  connections: Connection[]
  demands: Demand[]
  onAdd: (fields: SupplyInput) => Promise<void>
  onMessage: (connectionId: string, supplierId: string) => void
}

export default function SupplierHome({ currentUser, supplies, connections, demands, onAdd, onMessage }: Props) {
  const [category, setCategory] = useState('CPU')
  const [specs, setSpecs] = useState('i5-13600 LGA1700')
  const [origin, setOrigin] = useState('苏州')
  const [price, setPrice] = useState(200)
  const [moq, setMoq] = useState(10)
  const [stock, setStock] = useState(100)
  const [leadTime, setLeadTime] = useState(9)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const categories = [...new Set(supplies.map((s) => s.category))]

  const received = connections.filter((c) =>
    c.supplyIds.some((id) => supplies.find((s) => s.id === id)?.supplierId === currentUser.id),
  )

  async function submit() {
    if (!category.trim()) return setError('请填写品类（需与需求方品类名完全一致）')
    if (!specs.trim()) return setError('请填写规格描述')
    if (price <= 0) return setError('单价需大于 0')
    setError('')
    setSubmitting(true)
    try {
      await onAdd({ category: category.trim(), specs: specs.trim(), origin, price, moq, stock, leadTime })
      setNotice(`${currentUser.id} · ${category.trim()} 已上架。需求方「重新匹配」后即可看到该供给。`)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="page">
      <div className="demo-tip">
        当前账号：{currentUser.name}。上架的供给会进入匹配池；收到需求方的意向单后可在这里发起私信。预填示例：上架一颗更便宜的兼容 CPU（¥200）。
      </div>

      <section className="card">
        <h2>上架供给</h2>
        <div className="field-row">
          <label className="field">
            <span>供给方标识（当前账号）</span>
            <input value={currentUser.id} readOnly className="readonly" />
          </label>
          <label className="field">
            <span>品类 *</span>
            <input list="category-list" value={category} onChange={(e) => setCategory(e.target.value)} />
            <datalist id="category-list">
              {categories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </label>
          <label className="field">
            <span>发货地</span>
            <input value={origin} onChange={(e) => setOrigin(e.target.value)} />
          </label>
        </div>
        <label className="field">
          <span>规格描述 *（多个关键字用空格分隔）</span>
          <input value={specs} onChange={(e) => setSpecs(e.target.value)} placeholder="如：i5-13600 LGA1700" />
        </label>
        <div className="field-row four">
          <label className="field">
            <span>单价（元）*</span>
            <input type="number" value={price} onChange={(e) => setPrice(Number(e.target.value))} />
          </label>
          <label className="field">
            <span>MOQ</span>
            <input type="number" value={moq} onChange={(e) => setMoq(Number(e.target.value))} />
          </label>
          <label className="field">
            <span>库存</span>
            <input type="number" value={stock} onChange={(e) => setStock(Number(e.target.value))} />
          </label>
          <label className="field">
            <span>交期（天）</span>
            <input type="number" value={leadTime} onChange={(e) => setLeadTime(Number(e.target.value))} />
          </label>
        </div>
        {error && <div className="error-bar">{error}</div>}
        <button className="primary-btn" onClick={submit} disabled={submitting}>
          {submitting ? '上架中…' : '上架供给'}
        </button>
        {notice && <div className="success-bar">{notice}</div>}
      </section>

      <section className="card">
        <h2>收到的意向单（{received.length}）</h2>
        {received.length === 0 ? (
          <p className="hint">暂无需求方与你建立连接。</p>
        ) : (
          received.map((c) => {
            const demand = demands.find((d) => d.id === c.demandId)
            const mine = c.supplyIds
              .map((id) => supplies.find((s) => s.id === id))
              .filter((s): s is Supply => s !== undefined && s.supplierId === currentUser.id)
            return (
              <div className="received-row" key={c.id}>
                <span>
                  意向单 {c.id} · 需求方 {demand?.buyerId} · {demand?.product} × {demand?.quantity} · 我方供给：
                  {mine.map((s) => `${s.category}（¥${s.price}）`).join('、')}
                </span>
                <button className="secondary-btn" onClick={() => onMessage(c.id, currentUser.id)}>
                  私信需求方
                </button>
              </div>
            )
          })
        )}
      </section>

      <section className="card">
        <h2>已上架供给（{supplies.length}）</h2>
        <table className="table">
          <thead>
            <tr>
              <th>ID</th>
              <th>供应商</th>
              <th>品类</th>
              <th>规格</th>
              <th>单价</th>
              <th>MOQ</th>
              <th>库存</th>
              <th>交期</th>
              <th>发货地</th>
            </tr>
          </thead>
          <tbody>
            {supplies.map((s) => (
              <tr key={s.id} className={s.supplierId === currentUser.id ? 'my-row' : ''}>
                <td>{s.id}</td>
                <td>{s.supplierId}</td>
                <td>{s.category}</td>
                <td>{s.specs}</td>
                <td>¥{s.price}</td>
                <td>{s.moq}</td>
                <td>{s.stock}</td>
                <td>{s.leadTime} 天</td>
                <td>{s.origin}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
