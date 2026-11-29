import { useState } from 'react'
import type { DemandInput } from '../api/client'
import type { Demand } from '../types'

interface ComponentRow {
  category: string
  spec: string
}

interface Props {
  editing: boolean
  initial: Demand
  onPublish: (fields: DemandInput) => Promise<void>
}

export default function BuyerHome({ initial, editing, onPublish }: Props) {
  const [buyerId] = useState(initial.buyerId)
  const [product, setProduct] = useState(initial.product)
  const [quantity, setQuantity] = useState(initial.quantity)
  const [budget, setBudget] = useState(initial.budget)
  const [deadline, setDeadline] = useState(initial.deadline)
  const [deliveryAddress, setDeliveryAddress] = useState(initial.deliveryAddress)
  const [rows, setRows] = useState<ComponentRow[]>(
    Object.entries(initial.components).map(([category, spec]) => ({ category, spec })),
  )
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function updateRow(i: number, patch: Partial<ComponentRow>) {
    setRows((prev) => prev.map((r, idx) => (idx === i ? { ...r, ...patch } : r)))
  }

  async function submit() {
    const categories = new Set<string>()
    for (const [i, row] of rows.entries()) {
      const category = row.category.trim()
      if (!category || !row.spec.trim()) return setError(`请补全第 ${i + 1} 行的品类和规格`)
      if (categories.has(category)) return setError(`第 ${i + 1} 行的「${category}」重复了`)
      categories.add(category)
    }
    const components = Object.fromEntries(
      rows.filter((r) => r.category.trim() && r.spec.trim()).map((r) => [r.category.trim(), r.spec.trim()]),
    )
    if (!product.trim()) return setError('请填写产品名称')
    if (!Object.keys(components).length) return setError('请至少填写一个品类及对应规格')
    if (!Number.isInteger(quantity) || quantity < 1) return setError('采购数量须为正整数')
    if (budget <= 0) return setError('预算需大于 0')
    setError('')
    setSubmitting(true)
    try {
      await onPublish({ product, components, quantity, deliveryAddress, budget, deadline })
    } catch (err) {
      setError(err instanceof Error ? err.message : '需求保存失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="page">
      <div className="demo-tip">
        {editing ? `编辑需求 ${initial.id}` : '新建采购需求 · 已预填 100 台主机的演示样例'}
      </div>

      <div className="form-grid">
        <section className="card">
          <h2>需求信息</h2>
          <label className="field">
            <span>产品名称 *</span>
            <input value={product} onChange={(e) => setProduct(e.target.value)} placeholder="如：主机" />
          </label>
          <label className="field">
            <span>需求方标识（当前账号）</span>
            <input value={buyerId} readOnly className="readonly" />
          </label>
          <div className="field-row">
            <label className="field">
              <span>采购数量 *</span>
              <input type="number" value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} />
            </label>
            <label className="field">
              <span>总预算（元）*</span>
              <input type="number" value={budget} onChange={(e) => setBudget(Number(e.target.value))} />
            </label>
          </div>
          <div className="field-row">
            <label className="field">
              <span>交期截止日</span>
              <input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </label>
            <label className="field">
              <span>收货地</span>
              <input value={deliveryAddress} onChange={(e) => setDeliveryAddress(e.target.value)} placeholder="如：德国柏林" />
            </label>
          </div>
        </section>

        <section className="card">
          <h2>品类与规格要求 *</h2>
          <p className="hint">规格关键字用空格分隔，匹配时要求供给规格包含全部关键字（兼容性硬门槛）。</p>
          <div className="component-rows">
            {rows.map((r, i) => (
              <div className="component-row" key={i}>
                <input
                  className="cat-input"
                  value={r.category}
                  onChange={(e) => updateRow(i, { category: e.target.value })}
                  placeholder="品类，如 主板"
                />
                <input
                  value={r.spec}
                  onChange={(e) => updateRow(i, { spec: e.target.value })}
                  placeholder="规格关键字，如 ATX"
                />
                <button className="icon-btn" title="删除该品类" onClick={() => setRows((prev) => prev.filter((_, idx) => idx !== i))}>
                  ×
                </button>
              </div>
            ))}
          </div>
          <button className="secondary-btn" onClick={() => setRows((prev) => [...prev, { category: '', spec: '' }])}>
            + 添加品类
          </button>
        </section>
      </div>

      {error && <div className="error-bar">{error}</div>}

      <div className="action-bar">
        <span className="hint">发布后系统立即按成本 / 利润 / 效率 / 兼容性进行匹配</span>
        <button className="primary-btn" onClick={submit} disabled={submitting}>
          {submitting ? '保存中…' : editing ? '保存修改并匹配' : '发布需求并 AI 匹配 →'}
        </button>
      </div>
    </div>
  )
}
