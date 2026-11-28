import { useEffect, useState } from 'react'
import type { Demand, MatchItem, MatchResult as MatchResultData } from '../types'

interface Props {
  demand: Demand
  result: MatchResultData
  onBack: () => void
  onRematch: () => void
  onConnect: (supplyIds: string[], skippedCategories: string[]) => Promise<void>
}

const DIM_LABELS: Array<[keyof MatchItem['dimensions'], string]> = [
  ['cost', '成本'],
  ['profit', '利润'],
  ['efficiency', '效率'],
  ['compatibility', '兼容'],
]

export default function MatchResult({ demand, result, onBack, onRematch, onConnect }: Props) {
  const [selected, setSelected] = useState<string[]>(result.recommendedGroup)
  const [skipped, setSkipped] = useState<string[]>([])
  const [connecting, setConnecting] = useState(false)

  async function connect() {
    setConnecting(true)
    try {
      await onConnect(selected, skipped)
    } finally {
      setConnecting(false)
    }
  }

  useEffect(() => {
    setSelected(result.recommendedGroup)
    setSkipped([])
  }, [result])

  function toggle(item: MatchItem) {
    const id = item.supply.id
    setSkipped((prev) => prev.filter((c) => c !== item.supply.category))
    setSelected((prev) => (prev.includes(id) ? prev.filter((s) => s !== id) : [...prev, id]))
  }

  function skipCategory(cat: string) {
    const idsInCat = (result.matches_by_category[cat] || []).map((m) => m.supply.id)
    setSelected((prev) => prev.filter((id) => !idsInCat.includes(id)))
    setSkipped((prev) => (prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]))
  }

  const allItems = Object.values(result.matches_by_category).flat()
  const selectedItems = allItems.filter((m) => selected.includes(m.supply.id))
  const totalCost = selectedItems.reduce((sum, m) => sum + m.supply.price * demand.quantity, 0)

  return (
    <div className="page">
      <div className="match-summary card">
        <div>
          <h2>
            匹配结果：{demand.product} × {demand.quantity}
          </h2>
          <p className="hint">
            需求 {demand.id} · 预算 ¥{demand.budget.toLocaleString()} · 交期 {demand.deadline || '未填写'} · 收货地{' '}
            {demand.deliveryAddress || '未填写'}
          </p>
        </div>
        <div className="match-summary-actions">
          <button className="secondary-btn" onClick={onRematch}>
            重新匹配
          </button>
          <button className="secondary-btn" onClick={onBack}>
            返回修改需求
          </button>
        </div>
      </div>

      <div className="demo-tip">
        每个品类可同时勾选多家供应商（同一配件可向多方采购），已默认勾选 AI 推荐组合；规格不兼容的供给已被硬门槛排除、不再显示；对某品类都不满意时可选「暂不购入」。
      </div>

      {Object.entries(result.matches_by_category).map(([cat, all]) => {
        const items = all.filter((m) => !m.excluded)
        const excludedCount = all.length - items.length
        const isSkipped = skipped.includes(cat)
        return (
          <section key={cat} className="category-section">
            <h3>
              {cat}
              <span className="cat-spec">需求规格：{demand.components[cat]}</span>
              {excludedCount > 0 && <span className="cat-excluded">已排除 {excludedCount} 家不兼容供给</span>}
            </h3>
            <div className="supply-grid">
              {items.length === 0 && (
                <p className="hint empty-cat">该品类暂无已上架供给，可选择「暂不购入」，或等待供给方上架后重新匹配。</p>
              )}
              {items.map((m) => {
                const isSelected = selected.includes(m.supply.id)
                const isRecommended = result.recommendedGroup.includes(m.supply.id)
                return (
                  <div
                    key={m.supply.id}
                    className={`supply-card ${isSelected ? 'selected' : ''}`}
                    onClick={() => toggle(m)}
                  >
                    <div className="supply-head">
                      <strong>
                        供应商 {m.supply.supplierId}
                        <span className="supply-id">{m.supply.id}</span>
                      </strong>
                      <input type="checkbox" checked={isSelected} readOnly onClick={(e) => e.stopPropagation()} onChange={() => toggle(m)} />
                    </div>
                    <p className="specs">{m.supply.specs}</p>
                    {isRecommended && <span className="badge recommend">AI 推荐 · 品类最优</span>}
                    <div className="supply-meta">
                      <span>单价 ¥{m.supply.price}</span>
                      <span>MOQ {m.supply.moq}</span>
                      <span>交期 {m.supply.leadTime} 天</span>
                      <span>库存 {m.supply.stock}</span>
                      <span>{m.supply.origin}</span>
                    </div>
                    <div className="dims">
                      {DIM_LABELS.map(([key, label]) => (
                        <div className="dim" key={key}>
                          <span className="dim-label">{label}</span>
                          <div className="dim-track">
                            <div className="dim-fill" style={{ width: `${m.dimensions[key] * 100}%` }} />
                          </div>
                          <span className="dim-value">{m.dimensions[key].toFixed(2)}</span>
                        </div>
                      ))}
                    </div>
                    <div className="reasons">
                      {m.reasons.map((r) => (
                        <span key={r} className="reason-tag">
                          {r}
                        </span>
                      ))}
                    </div>
                    <div className="score-line">综合得分 {m.score.toFixed(3)}</div>
                  </div>
                )
              })}
              <div className={`supply-card skip-card ${isSkipped ? 'selected' : ''}`} onClick={() => skipCategory(cat)}>
                <div className="supply-head">
                  <strong>暂不购入</strong>
                  <input type="checkbox" checked={isSkipped} readOnly onClick={(e) => e.stopPropagation()} onChange={() => skipCategory(cat)} />
                </div>
                <p className="hint">对该品类的供给都不满意？本次先不采购{cat}，不影响其他品类建立连接。</p>
              </div>
            </div>
          </section>
        )
      })}

      <div className="action-bar sticky">
        <span>
          已选 <strong>{selected.length}</strong> 家供应商
          {skipped.length > 0 && <span className="hint"> · 暂不购入：{skipped.join('、')}</span>}
          {' · '}预估货款合计 <strong>¥{totalCost.toLocaleString()}</strong>
          <span className={totalCost > demand.budget ? 'over-budget' : 'hint'}> / 预算 ¥{demand.budget.toLocaleString()}</span>
        </span>
        <button className="primary-btn" disabled={!selected.length || connecting} onClick={connect}>
          {connecting ? '建立连接中…' : '建立连接，生成意向单 →'}
        </button>
      </div>
    </div>
  )
}
