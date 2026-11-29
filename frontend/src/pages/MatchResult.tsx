import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { formatMoney } from '../lib/format'
import { changeOffer, changeSkip, eligibleIds, reconcile, recommended } from '../lib/matchSelection'
import type { Selection } from '../lib/matchSelection'
import type { Demand, MatchItem, MatchResult as Result } from '../types'

interface Props {
  demand: Demand
  onBack: () => void
  onConnect: (ids: string[], skipped: string[]) => Promise<void>
}

const dimensions: Array<[keyof MatchItem['dimensions'], string]> = [
  ['cost', '成本'], ['profit', '利润空间'], ['efficiency', '效率'], ['compatibility', '兼容'],
]

interface Comparison {
  result: Result
  selection: Selection
  notice: string
}

function updateComparison(previous: Comparison | null, result: Result): Comparison {
  if (!previous) return { result, selection: recommended(result), notice: '' }
  const selection = reconcile(previous.selection, result)
  const old = eligibleIds(previous.result)
  const current = eligibleIds(result)
  const added = [...current].filter(id => !old.has(id))
  const removed = previous.selection.ids.filter(id => !current.has(id))
  const changes = ['报价已更新']
  if (added.length) changes.push(`新增可选供给 ${added.join('、')}`)
  if (removed.length) changes.push(`原选供给 ${removed.join('、')} 已失效`)
  changes.push(selection.manual ? '已保留有效的手动选择' : '已采用最新推荐')
  return { result, selection, notice: changes.join(' · ') }
}

export default function MatchResult({ demand, onBack, onConnect }: Props) {
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [version, setVersion] = useState(0)
  const [pending, setPending] = useState(true)
  const [error, setError] = useState('')
  const [connecting, setConnecting] = useState(false)

  useEffect(() => {
    let active = true
    api.matchDemand(demand.id).then(result => {
      if (active) setComparison(previous => updateComparison(previous, result))
    }).catch(err => {
      if (active) setError(err instanceof Error ? err.message : '匹配失败')
    }).finally(() => { if (active) setPending(false) })
    return () => { active = false }
  }, [demand.id, version])

  function refresh() {
    setError('')
    setPending(true)
    setVersion(n => n + 1)
  }

  function choose(selection: Selection) {
    if (comparison) setComparison({ ...comparison, selection, notice: '' })
  }

  async function connect() {
    if (!comparison) return
    setConnecting(true)
    try { await onConnect(comparison.selection.ids, comparison.selection.skipped) }
    finally { setConnecting(false) }
  }

  const selection = comparison?.selection
  const selected = Object.values(comparison?.result.matches_by_category ?? {}).flat()
    .filter(item => selection?.ids.includes(item.supply.id))
  const total = selected.reduce((sum, item) => sum + Math.round(item.supply.price * 100) * demand.quantity, 0) / 100
  const difference = Math.round((demand.budget - total) * 100) / 100
  const busy = pending || connecting

  return (
    <div className="page comparison">
      <header className="purchase-brief">
        <div><p className="brief-id">采购需求 {demand.id}</p><h2>{demand.product} · 供应匹配</h2></div>
        <div className="brief-actions">
          <button className="secondary-btn" disabled={busy} onClick={onBack}>返回修改需求</button>
          <button className="secondary-btn" disabled={busy} onClick={refresh}>{pending ? '匹配中…' : error ? '重试匹配' : '重新匹配'}</button>
        </div>
        <dl className="brief-facts">
          <div><dt>采购数量</dt><dd>{demand.quantity.toLocaleString()}</dd></div>
          <div><dt>采购预算</dt><dd>{formatMoney(demand.budget)}</dd></div>
          <div><dt>收货地</dt><dd>{demand.deliveryAddress || '未填写'}</dd></div>
          <div><dt>截止日期</dt><dd>{demand.deadline || '未填写'}</dd></div>
        </dl>
      </header>
      {error && <p className="error-bar" role="alert">{error}。请重试匹配。</p>}
      {comparison && selection && <>
        <div className="choice-toolbar">
          <h2>按品类比较</h2>
          <button className="secondary-btn" disabled={busy || !selection.manual}
            onClick={() => choose(recommended(comparison.result))}>采用最新推荐</button>
        </div>
        <p className="selection-note" role="status">{comparison.notice || '同品类可勾选多家，每条报价均按完整采购数量计价。'}</p>
        {Object.entries(comparison.result.matches_by_category).map(([category, all]) => {
          const offers = all.filter(item => !item.excluded)
          return <section key={category} className="quote-section">
            <header className="quote-heading">
              <div><h3>{category} <small>{demand.components[category]}</small></h3>
                <span>{offers.length} 条可选报价{all.length > offers.length && ` · 已排除 ${all.length - offers.length} 条不兼容供给`}</span>
              </div>
              <label className="skip-choice"><input type="checkbox" disabled={busy} checked={selection.skipped.includes(category)}
                onChange={() => choose(changeSkip(selection, category, all.map(item => item.supply.id)))} />暂不购入{category}</label>
            </header>
            {!offers.length && <p className="hint">{all.length ? '现有供给均不符合此项规格。' : '该品类暂无在架供给。'}</p>}
            <div className="quote-grid">{offers.map(({ supply, score, dimensions: values, reasons }) => {
              const checked = selection.ids.includes(supply.id)
              return <article key={supply.id} className={checked ? 'offer chosen' : 'offer'}>
                <label className="offer-choice"><input type="checkbox" checked={checked} disabled={busy}
                  onChange={() => choose(changeOffer(selection, category, supply.id))} />
                  <strong>供应商 {supply.supplierId}</strong><small>{supply.id}</small>
                  {comparison.result.recommendedGroup.includes(supply.id) && <span className="badge recommend">推荐</span>}
                </label>
                <p className="specs">{supply.specs}</p>
                <div className="quote-price"><strong>{formatMoney(supply.price)}</strong> / 件 <span>{supply.leadTime} 天交付</span></div>
                <p className="supply-meta">起订 {supply.moq} 件 · 库存 {supply.stock} 件 · {supply.origin || '发货地待定'}</p>
                <p className="quote-reason">{reasons.join(' · ')}</p>
                <details><summary>评分明细 · {score.toFixed(3)}</summary>
                  <dl className="score-details">{dimensions.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{values[key].toFixed(2)}</dd></div>)}</dl>
                </details>
              </article>
            })}</div>
          </section>
        })}
        <footer className="action-bar sticky purchase-total">
          <div aria-live="polite"><span>已选 {selected.length} 条报价</span><strong>{formatMoney(total)}</strong>
            <span className={difference < 0 ? 'over-budget' : ''}>{difference < 0 ? '超出预算' : '预算剩余'} {formatMoney(Math.abs(difference))}</span>
          </div>
          <button className="primary-btn" disabled={busy || !!error || !selected.length} onClick={connect}>
            {connecting ? '正在生成…' : '生成意向单'}
          </button>
        </footer>
      </>}
    </div>
  )
}
