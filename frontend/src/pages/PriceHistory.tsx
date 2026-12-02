import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { formatMoney } from '../lib/format'

type Point = { at: string; price: number }
const date = (at: string) => new Date(at).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

function Trend({ points }: { points: Point[] }) {
  const [cursor, setCursor] = useState<number | null>(null)
  const chart = useRef<SVGSVGElement>(null)
  const first = points[0], last = points[points.length - 1]
  if (!first) return <p>暂无价格记录。</p>
  if (points.length === 1) return <p>首次记录 {date(first.at)} · {formatMoney(first.price)} / 件。下次改价后显示走势。</p>
  const prices = points.map(p => p.price)
  const low = prices.reduce((a, b) => Math.min(a, b)), high = prices.reduce((a, b) => Math.max(a, b))
  const start = Date.parse(first.at), span = Date.parse(last.at) - start
  const coords = points.map((p, i) => ({
    x: 6 + 288 * (span ? (Date.parse(p.at) - start) / span : i / (points.length - 1)),
    y: high === low ? 37 : 68 - (p.price - low) / (high - low) * 62,
  }))
  const index = Math.min(cursor ?? points.length - 1, points.length - 1)
  const selected = points[index]
  function inspect(clientX: number) {
    const bounds = chart.current?.getBoundingClientRect()
    if (!bounds?.width) return
    const x = (clientX - bounds.left) / bounds.width * 300
    const nearest = coords.reduce((best, p, i) => Math.abs(p.x - x) < Math.abs(coords[best].x - x) ? i : best, 0)
    setCursor(nearest)
  }
  const path = coords.map(({ x, y }, i) => i ? `H${x} V${y}` : `M${x} ${y}`).join(' ')
  return <>
    <p>最低 {formatMoney(low)} · 最高 {formatMoney(high)} · 最近 {formatMoney(last.price)}</p>
    <svg ref={chart} className="price-chart" viewBox="0 0 300 76" preserveAspectRatio="none" role="img"
      onPointerDown={e => inspect(e.clientX)} onPointerMove={e => inspect(e.clientX)} aria-label={`历史单价，从 ${formatMoney(first.price)} 到 ${formatMoney(last.price)}，共 ${points.length} 条记录`}>
      <path d="M6 68H294" stroke="currentColor" opacity=".18" />
      <path d={path} fill="none" stroke="currentColor" strokeWidth="2.5" />
      {coords.map(({ x, y }, i) => <circle key={i} cx={x} cy={y} r="3" fill="currentColor"><title>{date(points[i].at)} · {formatMoney(prices[i])}</title></circle>)}
      <path d={`M${coords[index].x} 5V70`} stroke="currentColor" opacity=".45" strokeDasharray="2 3" />
      <circle cx={coords[index].x} cy={coords[index].y} r="4" fill="white" stroke="currentColor" strokeWidth="2" />
    </svg>
    <div className="chart-dates"><time>{date(first.at)}</time><time>{date(last.at)}</time></div>
    <label className="history-cursor">
      <span>{new Date(selected.at).toLocaleString('zh-CN')} · {formatMoney(selected.price)} / 件</span>
      <input aria-label="选择历史报价记录" type="range" min={0} max={points.length - 1}
        value={index} aria-valuetext={`${date(selected.at)}，${formatMoney(selected.price)}`}
        onChange={e => setCursor(Number(e.target.value))} />
    </label>
    <details><summary>查看 {points.length} 条价格记录</summary>
      <ol>{points.map((p, i) => <li key={i}>{new Date(p.at).toLocaleString('zh-CN')} · {formatMoney(p.price)} / 件</li>)}</ol>
    </details>
  </>
}

export default function PriceHistory({ id }: { id: string }) {
  const [open, setOpen] = useState(false)
  const [version, setVersion] = useState(0)
  const [points, setPoints] = useState<Point[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!open) return
    let active = true
    setPoints(null)
    setError('')
    api.priceHistory(id).then(data => { if (active) setPoints(data) })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : '价格加载失败') })
    return () => { active = false }
  }, [open, id, version])
  return <div className="price-history">
    <button type="button" className="history-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? '收起' : '查看'}价格走势</button>
    {open && (error ? <p role="alert">{error} <button onClick={() => setVersion(v => v + 1)}>重试</button></p>
      : points ? <Trend points={points} /> : <p role="status">正在读取价格记录…</p>)}
  </div>
}
