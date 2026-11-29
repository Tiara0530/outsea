import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { formatMoney } from '../lib/format'
import { changeOffer, changeSkip, reconcile, recommended } from '../lib/matchSelection'
import QuoteGuide from './QuoteGuide'
import PriceHistory from './PriceHistory'
import { allocate, changedQuotes, savingsOptions, splitIssues } from '../lib/quotes'
import type { Quantities } from '../lib/quotes'
import type { Selection } from '../lib/matchSelection'
import type { Demand, MatchItem, MatchResult as Result } from '../types'

interface Props {
  demand: Demand
  onBack: () => void
  onConnect: (ids: string[], skipped: string[], quantities: Quantities, unitPrices: Record<string, number>) => Promise<void>
}

const dimensions: Array<[keyof MatchItem['dimensions'], string]> = [
  ['cost', '成本'], ['profit', '利润空间'], ['efficiency', '效率'], ['compatibility', '兼容'],
]

interface Comparison {
  result: Result
  selection: Selection
  quantities: Quantities
  changes: string[] | null
  notice: string
}

function updateComparison(previous: Comparison | null, result: Result, quantity: number): Comparison {
  const selection = previous ? reconcile(previous.selection, result) : recommended(result)
  return {
    result, selection,
    quantities: allocate(result, selection.ids, quantity, selection.manual ? previous?.quantities : undefined),
    changes: previous ? changedQuotes(previous.result, result) : null,
    notice: previous ? (selection.manual ? '有效的手动选择和分配量已保留。' : '已采用最新推荐。') : '',
  }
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
      if (active) setComparison(previous => updateComparison(previous, result, demand.quantity))
    }).catch(err => {
      if (active) setError(err instanceof Error ? err.message : '匹配失败')
    }).finally(() => { if (active) setPending(false) })
    return () => { active = false }
  }, [demand.id, demand.quantity, version])

  function refresh() {
    setError('')
    setPending(true)
    setVersion(n => n + 1)
  }

  function choose(selection: Selection) {
    if (!comparison) return
    const quantities = allocate(comparison.result, selection.ids, demand.quantity,
      selection.manual ? comparison.quantities : undefined, true)
    setComparison({ ...comparison, selection, quantities, notice: '' })
  }

  function replaceOffer(from: string, to: string) {
    if (!comparison) return
    const quantities = { ...comparison.quantities }
    quantities[to] = (quantities[to] ?? 0) + quantities[from]
    delete quantities[from]
    const ids = [...new Set(comparison.selection.ids.map(id => id === from ? to : id))]
    setComparison({ ...comparison, quantities, selection: { ...comparison.selection, ids, manual: true },
      notice: `已将 ${from} 的采购量转给 ${to}。` })
  }

  async function connect() {
    if (!comparison) return
    setConnecting(true)
    const prices = Object.fromEntries(selected.map(({ supply }) => [supply.id, supply.price]))
    try { await onConnect(comparison.selection.ids, comparison.selection.skipped, comparison.quantities, prices) }
    finally { setConnecting(false) }
  }

  const selection = comparison?.selection
  const selected = Object.values(comparison?.result.matches_by_category ?? {}).flat()
    .filter(item => selection?.ids.includes(item.supply.id))
  const total = selected.reduce((sum, item) => sum + Math.round(item.supply.price * 100) * (comparison?.quantities[item.supply.id] ?? 0), 0) / 100
  const difference = Math.round((demand.budget - total) * 100) / 100
  const issues = comparison ? splitIssues(comparison.result, comparison.quantities, demand.quantity) : []
  const options = comparison ? savingsOptions(comparison.result, comparison.quantities) : []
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
        <p className="selection-note" role="status">{comparison.notice || '同品类可勾选多家。增减供应商时先均分，再按实际采购量调整。'}</p>
        {comparison.changes && <section className="card comparison-changes" aria-live="polite">
          <h3>与上次匹配相比</h3>
          {comparison.changes.length ? <ul>{comparison.changes.map(line => <li key={line}>{line}</li>)}</ul>
            : <p>可选报价、单价和交期均无变化。</p>}
        </section>}
        {Object.entries(comparison.result.matches_by_category).map(([category, all]) => {
          const offers = all.filter(item => !item.excluded)
          const assigned = offers.filter(({ supply }) => supply.id in comparison.quantities)
          const count = assigned.reduce((sum, { supply }) => sum + comparison.quantities[supply.id], 0)
          return <section key={category} className="quote-section">
            <header className="quote-heading">
              <div><h3>{category} <small>{demand.components[category]}</small></h3>
                <span>{offers.length} 条可选报价{all.length > offers.length && ` · 已排除 ${all.length - offers.length} 条不兼容供给`}</span>
                {assigned.length > 0 && <span> · 已分配 {count} / {demand.quantity} 件</span>}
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
                {checked && <label className="split-field">分配给 {supply.id}
                  <input type="number" min={Math.max(1, supply.moq)} max={supply.stock} step="1" disabled={busy}
                    value={comparison.quantities[supply.id] || ''}
                    onChange={e => setComparison({ ...comparison, notice: '', selection: { ...selection, manual: true },
                      quantities: { ...comparison.quantities, [supply.id]: Number(e.target.value) } })} /> 件
                </label>}
                {!checked && assigned.length > 0 && !options.some(o => o.to.id === supply.id) &&
                  <QuoteGuide key={assigned[0].supply.id} from={assigned[0].supply} to={supply} />}
                <PriceHistory key={version} id={supply.id} />
                <p className="quote-reason">{reasons.join(' · ')}</p>
                <details><summary>评分明细 · {score.toFixed(3)}</summary>
                  <dl className="score-details">{dimensions.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{values[key].toFixed(2)}</dd></div>)}</dl>
                </details>
              </article>
            })}</div>
          </section>
        })}
        {selected.length > 0 && <section className="card budget-options">
          <h3>省预算方案</h3>
          {options.length ? <ul>{options.map(({ from, to, qty, saving, delay }) => <li key={from.id + '/' + to.id}>
            <div><strong>{from.category} · {from.id} → {to.id}</strong>
              <p>{qty} 件可省 {formatMoney(saving)} · {delay === 0 ? '交期相同' : `交期${delay > 0 ? '延长' : '缩短'} ${Math.abs(delay)} 天`} · 替换后合计 {formatMoney(total - saving)}</p>
            </div>
            <QuoteGuide from={from} to={to} />
            <button className="secondary-btn" disabled={busy || !!error} onClick={() => replaceOffer(from.id, to.id)}>采用替换</button>
          </li>)}</ul> : <p>当前分配量下，暂无符合规格、起订量和库存的更低价报价。</p>}
        </section>}
        {issues.length > 0 && <ul className="error-bar" aria-live="polite">{issues.map(issue => <li key={issue}>{issue}</li>)}</ul>}
        <footer className="action-bar sticky purchase-total">
          <div aria-live="polite"><span>已选 {selected.length} 条报价</span><strong>{formatMoney(total)}</strong>
            <span className={difference < 0 ? 'over-budget' : ''}>{difference < 0 ? '超出预算' : '预算剩余'} {formatMoney(Math.abs(difference))}</span>
          </div>
          <button className="primary-btn" disabled={busy || !!error || !!issues.length || !selected.length} onClick={connect}>
            {connecting ? '正在生成…' : '生成意向单'}
          </button>
        </footer>
      </>}
    </div>
  )
}
