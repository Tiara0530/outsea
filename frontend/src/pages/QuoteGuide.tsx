import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ZhihuReference } from '../api/client'
import { comparisonLabel, curatedReference, mentionsBoth, referenceQuery } from '../lib/quoteReference'
import { formatMoney } from '../lib/format'
import { supplierLabel } from '../mock/data'
import { quoteSnapshot } from '../lib/purchasePlan'
import type { Decision } from '../lib/purchasePlan'
import type { Supply } from '../types'

type SaveDecision = (decision: Decision) => boolean
type Citation = Decision['source']

function Source({ source, label, onSelect }: { source: ZhihuReference; label: string; onSelect: (source: Citation) => void }) {
  return <article className="reference-source">
    <small>{label}{source.author && ' · ' + source.author}</small>
    <a href={source.url} target="_blank" rel="noopener noreferrer">{source.title} ↗</a>
    {source.excerpt && <p>{source.excerpt}</p>}
    <button className="secondary-btn" onClick={() => onSelect({ title: source.title, author: source.author, url: source.url, label })}>用这条资料记决策</button>
  </article>
}

interface GuideProps { from: Supply; to: Supply; onSave: SaveDecision }

function ReferencePanel({ from, to, onClose, onSave }: GuideProps & { onClose: () => void }) {
  const [citation, setCitation] = useState<Citation | null>(null)
  const [chosen, setChosen] = useState(from.id)
  const [reason, setReason] = useState('')
  const [feedback, setFeedback] = useState('')
  const [purpose, setPurpose] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.zhihuReferences>> | null>(null)
  const [error, setError] = useState('')
  const query = referenceQuery(from, to, submitted)
  const curated = curatedReference(from, to)
  useEffect(() => {
    let active = true
    setCitation(null)
    setFeedback('')
    setResult(null)
    setError('')
    api.zhihuReferences(query).then(data => { if (active) setResult(data) })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : '知乎检索暂不可用') })
    return () => { active = false }
  }, [query, attempt])
  function selectSource(source: Citation) {
    setCitation(source)
    setFeedback('')
  }
  function save() {
    if (!citation || !reason.trim()) return
    const decision: Decision = {
      id: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2),
      from: quoteSnapshot(from), to: quoteSnapshot(to), chosen, purpose: purpose.trim(),
      source: citation, reason: reason.trim(),
    }
    if (onSave(decision)) {
      setCitation(null)
      setReason('')
      setFeedback('已保存到本需求的选型决策卡。')
    } else setFeedback('保存失败，请检查浏览器存储后重试。')
  }
  return <div className="reference-panel">
    <h4>知乎选型参考</h4>
    <dl className="reference-offers">{[from, to].map((s, i) => <div key={s.id}>
      <dt>{i === 0 ? '当前报价' : '备选报价'} · {supplierLabel(s.supplierId)}</dt>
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
          {result.sources.map(s => <Source key={s.url} source={s} onSelect={source => selectSource({ ...source, label: '实时知乎检索 · ' + source.label })}
            label={mentionsBoth(s.title + ' ' + s.excerpt, from, to) ? '检索结果 · 提及报价型号' : '相关资料 · 型号待核对'} />)}</>}
    </div>
    {curated && !result?.sources.some(s => s.url.split('?')[0] === curated.url) &&
      <Source source={curated} onSelect={selectSource} label="预选原文 · 相近型号" />}
    {citation && <form className="decision-editor" onSubmit={e => { e.preventDefault(); save() }}>
      <p>本次依据 · {citation.title}</p>
      <label>选型结论<select value={chosen} onChange={e => setChosen(e.target.value)}>
        {[from, to].map(s => <option key={s.id} value={s.id}>{s.specs} · {s.id}</option>)}</select></label>
      <label>选择理由<textarea required maxLength={500} value={reason} onChange={e => setReason(e.target.value)} /></label>
      <button className="secondary-btn" disabled={!reason.trim()}>保存决策卡</button>
    </form>}
    {feedback && <p role="status">{feedback}</p>}
    <div className="reference-actions">
      <a href={'https://www.zhihu.com/search?type=content&q=' + encodeURIComponent(referenceQuery(from, to, purpose))}
        target="_blank" rel="noopener noreferrer">在知乎继续搜索 ↗</a>
      <button className="secondary-btn" onClick={onClose}>保留当前报价</button>
    </div>
  </div>
}

export default function QuoteGuide({ from, to, onSave }: GuideProps) {
  const [open, setOpen] = useState(false)
  return <div className="quote-guide">
    <span>{comparisonLabel(from, to)}</span>
    <button className="history-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? '收起选型参考' : '看看这两款怎么选'}
    </button>
    {open && <ReferencePanel from={from} to={to} onSave={onSave} onClose={() => setOpen(false)} />}
  </div>
}
