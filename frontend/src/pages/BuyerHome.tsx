import { useState } from 'react'
import type { DemandInput } from '../api/client'
import { blankForm, draftKey, initialForm, readDraft } from '../lib/demandDraft'
import type { DemandForm } from '../lib/demandDraft'
import { DEMAND_JIA } from '../mock/data'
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
  const key = draftKey(initial.buyerId, editing ? initial.id : null)
  const [restored] = useState(() => readDraft(key))
  const [form, setForm] = useState<DemandForm>(() => restored ?? (
    editing || initial.product || Object.keys(initial.components).length ? initialForm(initial) : blankForm()
  ))
  const [demoLoaded, setDemoLoaded] = useState(false)
  const [draftStatus, setDraftStatus] = useState(restored ? '已恢复此设备上的草稿' : '')
  const { product, deadline, deliveryAddress, rows } = form
  const quantity = Number(form.quantity), budget = Number(form.budget)
  function edit(patch: Partial<DemandForm>) {
    const next = { ...form, ...patch }
    setForm(next)
    try {
      localStorage.setItem(key, JSON.stringify(next))
      setDraftStatus('草稿已保存在此设备')
    } catch { setDraftStatus('浏览器未能保存草稿，请在离开前发布需求') }
  }
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function fillDemo() {
    const next = initialForm({ ...DEMAND_JIA, id: editing ? initial.id : '', buyerId: initial.buyerId })
    setForm(next)
    setDemoLoaded(true)
    setError('')
    try {
      localStorage.setItem(key, JSON.stringify(next))
      setDraftStatus('草稿已保存在此设备')
    } catch {
      setDraftStatus('浏览器未能保存草稿，请在离开前发布需求')
    }
  }

  function updateRow(i: number, patch: Partial<ComponentRow>) {
    edit({ rows: rows.map((r, idx) => idx === i ? { ...r, ...patch } : r) })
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
    if (!Number.isFinite(budget) || budget <= 0) return setError('预算需大于 0')
    setError('')
    setSubmitting(true)
    try {
      await onPublish({ product, components, quantity, deliveryAddress, budget, deadline })
      try { localStorage.removeItem(key) } catch { /* Storage may be unavailable. */ }
    } catch (err) {
      setError(err instanceof Error ? err.message : '需求保存失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="legacy-bom-form">
      <div className="demo-tip demo-tip-row">
        <span>
          {editing ? `编辑需求 ${initial.id}` : demoLoaded ? '已填入 100 台主机演示案例，可直接发布'
            : '新建配件采购需求 · 可手动填写，或一键填入演示案例'}
        </span>
        {!editing && <button type="button" className="secondary-btn" onClick={fillDemo}>展示演示案例</button>}
      </div>

      <p className="draft-status" role="status">{draftStatus}</p>
      <fieldset className="sourcing-fields legacy-fields" disabled={submitting}>
        <label className="field">
          <span>产品名称 *</span>
          <input value={product} onChange={(e) => edit({ product: e.target.value })} placeholder="如：主机" />
        </label>
        <label className="field">
          <span>采购数量 *</span>
          <input type="number" value={form.quantity} onChange={(e) => edit({ quantity: e.target.value })} />
        </label>
        <label className="field">
          <span>总预算（元）*</span>
          <input type="number" value={form.budget} onChange={(e) => edit({ budget: e.target.value })} />
        </label>
        <label className="field">
          <span>交期截止日</span>
          <input type="date" value={deadline} onChange={(e) => edit({ deadline: e.target.value })} />
        </label>
        <label className="field">
          <span>收货地</span>
          <input value={deliveryAddress} onChange={(e) => edit({ deliveryAddress: e.target.value })} placeholder="如：德国柏林" />
        </label>
        <label className="field">
          <span>需求方标识（当前账号）</span>
          <input value={initial.buyerId} readOnly className="readonly" />
        </label>
      </fieldset>

      <h3>品类与规格要求 *</h3>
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
            <button className="icon-btn" title="删除该品类" onClick={() => edit({ rows: rows.filter((_, idx) => idx !== i) })}>
              ×
            </button>
          </div>
        ))}
      </div>
      <button className="secondary-btn" onClick={() => edit({ rows: [...rows, { category: '', spec: '' }] })}>
        + 添加品类
      </button>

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
