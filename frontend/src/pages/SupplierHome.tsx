import { useState } from 'react'
import type { SupplyInput } from '../api/client'
import type { Connection, ConnectionStatus, Demand, Supply, User } from '../types'
import { sumSubtotals } from '../lib/connection'
import { supplierOrders } from '../lib/orderTools'
import { formatMoney } from '../lib/format'
import { supplierLabel } from '../mock/data'

const EXAMPLE: SupplyInput = { category: 'CPU', specs: 'i5-13600 LGA1700', origin: '苏州', price: 200, moq: 10, stock: 100, leadTime: 9 }

interface Props {
  currentUser: User
  supplies: Supply[]
  connections: Connection[]
  demands: Demand[]
  onRemove: (id: string) => Promise<void>
  onRefresh: () => Promise<void>
  onSave: (fields: SupplyInput, id: string | null) => Promise<void>
  onMessage: (connectionId: string, supplierId: string) => void
}

export default function SupplierHome({ currentUser, supplies, connections, demands, onSave, onRemove, onRefresh, onMessage }: Props) {
  const [fields, setFields] = useState<SupplyInput>(EXAMPLE)
  const [editing, setEditing] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<ConnectionStatus | ''>('')
  const visible = supplierOrders(connections, currentUser.id, query, status)
  const { category, specs, origin, price, moq, stock, leadTime } = fields
  const categories = [...new Set(supplies.map(s => s.category))]

  function edit(s: Supply | null) {
    setEditing(s?.id ?? null)
    setFields(s ?? EXAMPLE)
    setError('')
    setNotice('')
  }

  async function remove(s: Supply) {
    if (!window.confirm(`下架「${s.category} · ${s.specs}」？原意向单会保留。`)) return
    setSubmitting(true)
    setError('')
    setNotice('')
    try {
      await onRemove(s.id)
      if (editing === s.id) edit(null)
      setNotice(`${s.id} 已下架`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '下架失败')
    } finally {
      setSubmitting(false)
    }
  }

  async function submit() {
    setNotice('')
    if (!category.trim()) return setError('请填写品类（需与需求方品类名完全一致）')
    if (!specs.trim()) return setError('请填写规格描述')
    if (price <= 0) return setError('单价需大于 0')
    if (![moq, stock, leadTime].every(n => Number.isInteger(n) && n >= 0)) return setError('MOQ、库存及交期须为非负整数')
    setError('')
    setSubmitting(true)
    try {
      await onSave({ category: category.trim(), specs: specs.trim(), origin, price, moq, stock, leadTime }, editing)
      const message = editing ? `${editing} 已保存` : `${category} 已上架`
      edit(null)
      setNotice(message)
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败')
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
        <h2>{editing ? `编辑供给 ${editing}` : '上架供给'}</h2>
        <div className="field-row">
          <label className="field">
            <span>供给方标识（当前账号）</span>
            <input value={currentUser.id} readOnly className="readonly" />
          </label>
          <label className="field">
            <span>品类 *</span>
            <input list="category-list" value={category} onChange={(e) => setFields({ ...fields, category: e.target.value })} />
            <datalist id="category-list">
              {categories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </label>
          <label className="field">
            <span>发货地</span>
            <input value={origin} onChange={(e) => setFields({ ...fields, origin: e.target.value })} />
          </label>
        </div>
        <label className="field">
          <span>规格描述 *（多个关键字用空格分隔）</span>
          <input value={specs} onChange={(e) => setFields({ ...fields, specs: e.target.value })} placeholder="如：i5-13600 LGA1700" />
        </label>
        <div className="field-row four">
          <label className="field">
            <span>单价（元）*</span>
            <input type="number" value={price} onChange={(e) => setFields({ ...fields, price: Number(e.target.value) })} />
          </label>
          <label className="field">
            <span>MOQ</span>
            <input type="number" value={moq} onChange={(e) => setFields({ ...fields, moq: Number(e.target.value) })} />
          </label>
          <label className="field">
            <span>库存</span>
            <input type="number" value={stock} onChange={(e) => setFields({ ...fields, stock: Number(e.target.value) })} />
          </label>
          <label className="field">
            <span>交期（天）</span>
            <input type="number" value={leadTime} onChange={(e) => setFields({ ...fields, leadTime: Number(e.target.value) })} />
          </label>
        </div>
        {error && <div className="error-bar">{error}</div>}
        <button className="primary-btn" onClick={submit} disabled={submitting}>
          {submitting ? '处理中…' : editing ? '保存修改' : '上架供给'}
        </button>
        {editing && <button disabled={submitting} onClick={() => edit(null)}>取消编辑</button>}
        {notice && <div className="success-bar">{notice}</div>}
      </section>

      <section className="card">
        <h2>收到的意向单（{visible.length}）</h2>
        <div className="order-filters">
          <label>搜索意向单<input type="search" value={query} placeholder="订单号或我方品类" onChange={e => setQuery(e.target.value)} /></label>
          <label>支付状态<select value={status} onChange={e => setStatus(e.target.value as ConnectionStatus | '')}>
            <option value="">全部状态</option><option value="connected">待支付</option>
            <option value="paid">已支付</option><option value="cancelled">已取消</option>
          </select></label>
          {(query || status) && <button className="secondary-btn" onClick={() => { setQuery(''); setStatus('') }}>清除筛选</button>}
        </div>
        <button className="secondary-btn" disabled={submitting} onClick={onRefresh}>刷新意向单</button>
        {visible.length === 0 ? (
          <p className="hint">{query || status ? '没有符合筛选条件的意向单。' : '暂无需求方与你建立连接。'}</p>
        ) : (
          visible.map(({ order: c, mine }) => {
            const demand = demands.find((d) => d.id === c.demandId)
            return (
              <div className="received-row" key={c.id}>
                <span>
                  意向单 {c.id} · 需求方 {c.buyerId} · {demand?.product} · {c.status === 'paid' ? '已支付' : c.status === 'cancelled' ? '已取消' : '待支付'} · 我方合计 {formatMoney(sumSubtotals(mine))} · 我方供给：
                  {mine.map((s) => `${s.category} ${formatMoney(s.unitPrice)} × ${s.quantity}，小计 ${formatMoney(s.subtotal)}`).join('、')}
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
        <h2>我的在架供给（{supplies.length}）</h2>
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
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {supplies.map((s) => (
              <tr key={s.id} className={s.supplierId === currentUser.id ? 'my-row' : ''}>
                <td data-label="编号">{s.id}</td>
                <td data-label="供应商">{supplierLabel(s.supplierId)}</td>
                <td data-label="品类">{s.category}</td>
                <td data-label="规格">{s.specs}</td>
                <td data-label="单价">¥{s.price}</td>
                <td data-label="起订量">{s.moq}</td>
                <td data-label="库存">{s.stock}</td>
                <td data-label="交期">{s.leadTime} 天</td>
                <td data-label="发货地">{s.origin}</td>
                <td data-label="操作">
                  <button className="secondary-btn" disabled={submitting} onClick={() => edit(s)}>编辑</button>
                  <button className="secondary-btn" disabled={submitting} onClick={() => void remove(s)}>下架</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
