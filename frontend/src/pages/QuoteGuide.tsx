import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ZhihuReference } from '../api/client'
import { comparisonLabel, curatedReference, mentionsBoth, referenceQuery } from '../lib/quoteReference'
import { formatMoney } from '../lib/format'
import type { Supply } from '../types'

function Source({ source, label }: { source: ZhihuReference; label: string }) {
  return <article className="reference-source">
    <small>{label}{source.author && ' · ' + source.author}</small>
    <a href={source.url} target="_blank" rel="noopener noreferrer">{source.title} ↗</a>
    {source.excerpt && <p>{source.excerpt}</p>}
  </article>
}

function ReferencePanel({ from, to, onClose }: { from: Supply; to: Supply; onClose: () => void }) {
  const [purpose, setPurpose] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.zhihuReferences>> | null>(null)
  const [error, setError] = useState('')
  const query = referenceQuery(from, to, submitted)
  const curated = curatedReference(from, to)
  useEffect(() => {
    let active = true
    setResult(null)
    setError('')
    api.zhihuReferences(query).then(data => { if (active) setResult(data) })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : '知乎检索暂不可用') })
    return () => { active = false }
  }, [query, attempt])
  return <div className="reference-panel">
    <h4>知乎选型参考</h4>
    <dl className="reference-offers">{[from, to].map((s, i) => <div key={s.id}>
      <dt>{i === 0 ? '当前报价' : '备选报价'} · {s.supplierId}</dt>
      <dd><strong>{s.specs}</strong><br />{formatMoney(s.price)} / 件 · {s.leadTime} 天交付</dd>
    </div>)}</dl>
    <form onSubmit={e => { e.preventDefault(); setSubmitted(purpose.trim()); setAttempt(n => n + 1) }}>
      <label>采购用途（选填）<input value={purpose} maxLength={80} placeholder="例如：4K 视频剪辑"
        onChange={e => setPurpose(e.target.value)} /></label>
      <button className="secondary-btn" disabled={!result && !error}>按用途查知乎</button>
    </form>
    <div aria-live="polite">
      {error ? <p>{error}</p> : !result ? <p>正在查找知乎资料…</p>
        : result.status === 'unconfigured' ? <p>站内实时检索尚未启用，可在知乎查看搜索结果。</p>
        : !result.sources.length ? <p>未找到匹配的知乎资料，可调整用途再试。</p>
        : <><small>{submitted ? '检索用途：' + submitted : '按报价规格检索'}</small>
          {!result.sources.some(s => mentionsBoth(s.title + ' ' + s.excerpt, from, to)) &&
            <p>这些结果的标题和摘要未能确认两份报价的具体型号，请结合原文核对。</p>}
          {result.sources.map(s => <Source key={s.url} source={s}
            label={mentionsBoth(s.title + ' ' + s.excerpt, from, to) ? '检索结果 · 提及报价型号' : '相关资料 · 型号待核对'} />)}</>}
    </div>
    {curated && !result?.sources.some(s => s.url.split('?')[0] === curated.url) &&
      <Source source={curated} label="预选原文 · 相近型号" />}
    <div className="reference-actions">
      <a href={'https://www.zhihu.com/search?type=content&q=' + encodeURIComponent(referenceQuery(from, to, purpose))}
        target="_blank" rel="noopener noreferrer">在知乎继续搜索 ↗</a>
      <button className="secondary-btn" onClick={onClose}>保留当前报价</button>
    </div>
  </div>
}

export default function QuoteGuide({ from, to }: { from: Supply; to: Supply }) {
  const [open, setOpen] = useState(false)
  return <div className="quote-guide">
    <span>{comparisonLabel(from, to)}</span>
    <button className="history-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? '收起选型参考' : '看看这两款怎么选'}
    </button>
    {open && <ReferencePanel from={from} to={to} onClose={() => setOpen(false)} />}
  </div>
}
