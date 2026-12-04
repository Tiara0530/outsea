import type { Demand } from '../types'
import { formatMoney } from '../lib/format'
import { compareLines, deliveryTransfers, isPlan, planAmount, purchaseKey, sameCategoryQuantities } from '../lib/purchasePlan'
import type { PlanLine, PurchasePlan } from '../lib/purchasePlan'
import { useLocalRecords } from '../lib/useLocalRecords'
import { supplierLabel } from '../mock/data'

function Line({ line }: { line?: PlanLine }) {
  return line ? <>{line.specs}<br />{line.qty} 件 × {formatMoney(line.price)} · {line.leadTime} 天</> : <>未选</>
}

export default function PlanComparison({ demand, current, valid }: {
  demand: Demand; current: PurchasePlan; valid: boolean
}) {
  const saved = useLocalRecords(purchaseKey(demand, 'plan'), isPlan)
  const a = saved.records.A
  const diff = a ? Math.round((planAmount(current) - planAmount(a)) * 100) / 100 : 0
  let summary = '两套方案总价相同'
  if (a && diff !== 0) {
    if (!sameCategoryQuantities(a, current)) summary = '采购范围或件数有变化，总额相差 ' + formatMoney(Math.abs(diff))
    else summary = (diff < 0 ? 'B 节省 ' : 'B 增加 ') + formatMoney(Math.abs(diff))
  }
  return <section className="card plan-comparison">
    <h3>采购方案对比</h3>
    <p className="hint">保存当前分配为方案 A，再调整匹配页中的报价或数量查看方案 B。方案 A 保存在此设备。</p>
    <button className="secondary-btn" disabled={!valid} onClick={() => saved.write('A', current)}>
      {a ? '用当前方案更新 A' : '保存为方案 A'}</button>
    {a && <><button className="secondary-btn" onClick={() => saved.write('A', null)}>清除方案 A</button>
      <p aria-live="polite"><strong>A {formatMoney(planAmount(a))} · B {formatMoney(planAmount(current))}</strong>
        {' · '}{!valid ? '当前方案待完成分配' : summary}</p>
      {a.target !== current.target && <p>每品类需求量已从 {a.target} 件变为 {current.target} 件。</p>}
      {(a.skipped.length > 0 || current.skipped.length > 0) && <p>跳过品类 · A：{a.skipped.join('、') || '无'}；B：{current.skipped.join('、') || '无'}</p>}
      {valid && deliveryTransfers(a, current).map(text => <p key={text}>{text}</p>)}
      <table className="table"><thead><tr><th>品类 / 供应商</th><th>方案 A · 保存时</th><th>方案 B · 当前</th></tr></thead>
        <tbody>{compareLines(a, current).map(row => {
          const item = (row.b ?? row.a)!
          return <tr key={row.id}><td data-label="品类 / 供应商">{item.category} · {supplierLabel(item.supplierId)} · {item.id}</td>
            <td data-label="方案 A"><Line line={row.a} /></td><td data-label="方案 B"><Line line={row.b} /></td></tr>
        })}</tbody></table>
    </>}
    {saved.error && <p role="alert">{saved.error}</p>}
  </section>
}
