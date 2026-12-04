import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ZhihuReference } from '../api/client'
import type { Brief, Capability, FactoryAnalysis, FactoryInquiry, FactoryOrder, FactoryQuote, FactoryRole } from '../sourcing'

const roles: Record<FactoryRole, string> = {
  oem: '整机 / 成品代工', manufacturer: '来图 / 来样加工',
  manufacturing_service: '定制服务商', distributor: '现货供货',
}
const blank: Brief = { product: '', market: '', role: '', batchQty: null, unit: '',
  sampleQty: null, sampleDate: '', batchDate: '', requirements: '' }

function projectId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-')
}

function readDraft(key: string) {
  try {
    const saved = JSON.parse(localStorage.getItem(key) || 'null')
    if (saved?.id && saved?.brief && Array.isArray(saved.selected)) {
      return { id: saved.id as string, brief: { ...blank, ...saved.brief } as Brief, selected: saved.selected as string[] }
    }
  } catch { /* Start a new draft if storage is unavailable. */ }
  return { id: projectId(), brief: blank, selected: [] as string[] }
}

function message(error: unknown) {
  return error instanceof Error ? error.message : '操作失败，请重试'
}

function useInquiries() {
  const [rows, setRows] = useState<FactoryInquiry[]>([])
  const [error, setError] = useState('')
  const reload = useCallback(async () => {
    try { setRows(await api.factoryInquiries()); setError('') }
    catch (err) { setError(message(err)) }
  }, [])
  useEffect(() => { void reload() }, [reload])
  return { rows, setRows, error, reload }
}

function useOrders() {
  const [rows, setRows] = useState<FactoryOrder[]>([])
  const [error, setError] = useState('')
  const reload = useCallback(async () => {
    try { setRows(await api.factoryOrders()); setError('') }
    catch (err) { setError(message(err)) }
  }, [])
  useEffect(() => { void reload() }, [reload])
  return { rows, setRows, error, reload }
}

export function SourcingWorkspace({ userId }: { userId: string }) {
  const key = 'outsea:factory-brief:' + userId
  const [draft, setDraft] = useState(() => readDraft(key))
  const { brief, selected } = draft
  const [catalog, setCatalog] = useState<Capability[]>([])
  const [catalogStatus, setCatalogStatus] = useState('正在载入厂商目录…')
  const [query, setQuery] = useState('')
  const [industry, setIndustry] = useState('')
  const [roleFilter, setRoleFilter] = useState<FactoryRole | ''>('')
  const [demoOnly, setDemoOnly] = useState(false)
  const [analysis, setAnalysis] = useState<FactoryAnalysis | null>(null)
  const [prompt, setPrompt] = useState('')
  const [busy, setBusy] = useState('')
  const [status, setStatus] = useState('')
  const [storageError, setStorageError] = useState(false)
  const [sources, setSources] = useState<ZhihuReference[]>([])
  const inquiries = useInquiries()
  const orders = useOrders()

  const loadCatalog = useCallback(async () => {
    try {
      const result = await api.factories()
      setCatalog(result.capabilities)
      setCatalogStatus(result.capabilities.length ? '' : '暂无厂商目录，可先填写生产需求。')
    } catch (err) { setCatalogStatus(message(err)) }
  }, [])

  useEffect(() => { void loadCatalog() }, [loadCatalog])
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(draft)) }
    catch { setStorageError(true) }
  }, [key, draft])

  function edit<K extends keyof Brief>(name: K, value: Brief[K]) {
    setDraft(prev => ({ ...prev, brief: { ...prev.brief, [name]: value } }))
    setAnalysis(null)
  }

  function toggle(factory: Capability) {
    setDraft(prev => ({ ...prev, selected: prev.selected.includes(factory.id)
      ? prev.selected.filter(id => id !== factory.id) : [...prev.selected, factory.id] }))
  }

  async function run(action: string, fn: () => Promise<void>) {
    setBusy(action)
    setStatus('')
    try { await fn() } catch (err) { setStatus(message(err)) } finally { setBusy('') }
  }

  async function parseBrief() {
    const result = await api.suggestBrief(prompt.trim())
    if (!result.brief) {
      setStatus(result.status === 'unconfigured' ? 'DeepSeek 尚未配置，仍可手动填写。' : 'DeepSeek 暂不可用，仍可手动填写。')
      return
    }
    const suggestion = result.brief
    setAnalysis(null)
    setDraft(prev => {
      const next = { ...prev.brief }
      for (const field of Object.keys(next) as Array<keyof Brief>) {
        const value = suggestion[field]
        if (value !== '' && value != null) Object.assign(next, { [field]: value })
      }
      return { ...prev, brief: next }
    })
    if (suggestion.role) setRoleFilter(suggestion.role)
    setStatus('已整理到需求表，请核对产品、数量和日期。')
  }

  async function findReferences() {
    setSources([])
    const term = query.trim() || brief.product.trim()
    const result = await api.zhihuReferences(term)
    setSources(result.sources)
    if (result.status === 'unconfigured') setStatus('知乎实时搜索尚未配置。')
    else if (!result.sources.length) setStatus('这一关键词暂无知乎资料，可换成具体工艺或材料。')
  }

  async function send() {
    const updated = await api.sendFactoryInquiries({
      projectKey: draft.id, capabilityIds: selected,
      brief: requestBrief(),
    })
    inquiries.setRows(prev => [...updated, ...prev.filter(item => !updated.some(row => row.id === item.id))])
    setStatus(updated.length + ' 份询价已送达对应账户，可在下方查看。')
  }

  function requestBrief(): FactoryInquiry['brief'] {
    return { ...brief, role: brief.role as FactoryRole, sampleDate: brief.sampleDate || null, batchDate: brief.batchDate || null }
  }

  async function analyzeFactories() {
    const result = await api.analyzeFactories({ brief: requestBrief(), industry, demo: demoOnly, useAI: true })
    setAnalysis(result)
  }

  async function placeOrder(row: FactoryInquiry) {
    await run('order', async () => {
      const order = await api.createFactoryOrder(row.id)
      orders.setRows(prev => [order, ...prev.filter(item => item.id !== order.id)])
      setStatus('已生成生产意向单 ' + order.id + '，请在下方核对金额并模拟支付。')
    })
  }

  async function payOrder(order: FactoryOrder) {
    await run('pay', async () => {
      const paid = await api.payFactoryOrder(order.id, '对公转账')
      orders.setRows(prev => prev.map(item => item.id === paid.id ? paid : item))
      setStatus('意向单 ' + paid.id + ' 已支付，流水号 ' + (paid.txnNo || '待返回') + '。')
    })
  }

  function downloadBrief() {
    const lines = comparisonsForDownload()
    const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'OUTSEA-生产询价草稿.txt'
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  function comparisonsForDownload() {
    return comparison.flatMap(item => [
      '询价对象：' + item.name + (item.demo ? '（演示）' : ''), item.sourceUrl || item.source,
      '产品：' + brief.product, '目标市场：' + (brief.market || '待定'),
      '首批：' + (brief.batchQty ?? '待定') + (brief.unit ? ' ' + brief.unit : ''),
      '样机：' + (brief.sampleQty ?? '待定') + '；样机日期：' + (brief.sampleDate || '待定'),
      '量产日期：' + (brief.batchDate || '待定'), '需求：' + brief.requirements,
      '请分别核对起订量、样机成本、批量单价、模具费、排期与交付条款。', '',
    ])
  }

  const industries = [...new Set(catalog.map(item => item.industry))]
  const term = query.trim().toLowerCase()
  const results = catalog.filter(item => item.demo === demoOnly && (!industry || item.industry === industry) && (!roleFilter || item.role === roleFilter)
    && [item.name, item.industry, ...item.products, ...item.processes].some(label => label.toLowerCase().includes(term)))
  const comparison = catalog.filter(item => selected.includes(item.id))
  const sent = inquiries.rows.some(item => item.projectKey === draft.id)
  const ready = brief.product.trim() && brief.role && brief.batchQty && brief.unit.trim()
    && selected.length > 0 && selected.length <= 12 && comparison.length === selected.length
    && comparison.every(item => item.canInquire && item.role === brief.role && item.unit === brief.unit.trim())

  return (
    <section className="card sourcing-workspace">
      <h2>找厂与生产询价</h2>
      <p><a href="/demo/selection.html#basket">查看本浏览器保存的选厂清单与厂商报价</a></p>
      <label className="sourcing-pick"><input type="checkbox" checked={demoOnly} onChange={e => {
        setDemoOnly(e.target.checked); setAnalysis(null); setIndustry(''); setQuery(''); setRoleFilter('')
      }} /> 使用联调样例厂商（可站内演示询价）</label>
      <div className="sourcing-fields">
        <label className="field">搜索产品或工艺<input placeholder="例如 台式机、CNC、礼盒" value={query} onChange={e => setQuery(e.target.value)} /></label>
        <label className="field">行业<select value={industry} onChange={e => { setIndustry(e.target.value); setAnalysis(null) }}>
          <option value="">全部行业</option>{industries.map(item => <option key={item}>{item}</option>)}
        </select></label>
        <label className="field">合作方式<select value={roleFilter} onChange={e => setRoleFilter(e.target.value as FactoryRole | '')}>
          <option value="">全部方式</option>{Object.entries(roles).map(([id, label]) => <option value={id} key={id}>{label}</option>)}
        </select></label>
      </div>
      {catalogStatus && <p className="hint">{catalogStatus} <button type="button" className="secondary-btn" onClick={() => void loadCatalog()}>刷新目录</button></p>}
      {catalog.length > 0 && results.length === 0 && <p>暂无符合条件的厂商，可清除筛选或先保存需求。</p>}
      <div className="sourcing-catalog">
        {results.map(item => <article className="card" key={item.id}>
          <h3>{item.name}{item.demo ? '（演示）' : ''}</h3>
          <p>{roles[item.role]} · {item.products.join('、')}</p>
          <p>{item.processes.join('、')}</p>
          <p>起订量 {item.moq ? item.moq + item.unit : '待询'} · 样品周期 {item.sampleDays ? item.sampleDays + ' 天' : '待询'}</p>
          <p>排产与产能：{item.capacity || '待厂商答复'}</p>
          <small>{item.sourceUrl ? <a href={item.sourceUrl} target="_blank" rel="noreferrer">{item.source}</a> : item.source}{item.sourceDate ? ' · ' + item.sourceDate : ''}</small>
          <label className="sourcing-pick"><input type="checkbox" checked={selected.includes(item.id)} onChange={() => toggle(item)} /> 加入询价名单</label>
        </article>)}
      </div>
      {selected.length > 0 && <div className="sourcing-table">
        <table>
          <caption>已选厂商条件对照</caption>
          <thead><tr><th>厂商</th><th>合作方式</th><th>本批与起订量</th><th>样品周期</th><th>批量价</th><th>操作</th></tr></thead>
          <tbody>{selected.map(id => {
            const item = comparison.find(factory => factory.id === id)
            return <tr key={id}>
              <td>{item?.name ?? '目录中已找不到的厂商'}</td><td>{item ? roles[item.role] : '待确认'}</td>
              <td>{item?.moq ? item.moq + item.unit + (brief.batchQty && brief.unit === item.unit && brief.batchQty < item.moq ? ' · 本批需协商' : '') : '待询'}</td>
              <td>{item?.sampleDays ? item.sampleDays + ' 天' : '待询'}</td><td>待正式报价</td>
              <td><button type="button" className="secondary-btn" onClick={() => setDraft(prev => ({ ...prev, selected: prev.selected.filter(value => value !== id) }))}>移除</button></td>
            </tr>
          })}</tbody>
        </table>
      </div>}
      <h3>生产需求</h3>
      {storageError && <p role="status">浏览器无法保存草稿，请保留本页。</p>}
      {sent && <p>本项目已发送。修改后请先另存一份生产需求。 <button type="button" className="secondary-btn" onClick={() => setDraft(prev => ({ ...prev, id: projectId() }))}>另存为新项目</button></p>}
      <label className="field">把需求整理成草稿<textarea maxLength={2400} value={prompt} onChange={e => setPrompt(e.target.value)}
        placeholder="例如 为德国市场订 100 台贴牌台式机，先打样 2 台" /></label>
      <p className="hint">点击整理会把上面这段文字发送给 DeepSeek。请先去掉个人联系方式和保密信息。</p>
      <button type="button" className="secondary-btn" disabled={!!busy || !prompt.trim()} onClick={() => void run('deepseek', parseBrief)}>{busy === 'deepseek' ? '整理中…' : '用 DeepSeek 整理'}</button>
      <div className="sourcing-fields">
        <label className="field">产品<input maxLength={120} value={brief.product} onChange={e => edit('product', e.target.value)} /></label>
        <label className="field">目标市场<input maxLength={120} value={brief.market} onChange={e => edit('market', e.target.value)} /></label>
        <label className="field">合作方式<select value={brief.role} onChange={e => { edit('role', e.target.value as Brief['role']); setRoleFilter(e.target.value as Brief['role']) }}>
          <option value="">请选择</option>{Object.entries(roles).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select></label>
        <label className="field">首批数量<input type="number" min="1" max="10000000" step="1" value={brief.batchQty ?? ''} onChange={e => edit('batchQty', e.target.valueAsNumber || null)} /></label>
        <label className="field">单位<input maxLength={120} placeholder="台 / 件 / 套" value={brief.unit} onChange={e => edit('unit', e.target.value)} /></label>
        <label className="field">样机数量<input type="number" min="1" max="10000000" step="1" value={brief.sampleQty ?? ''} onChange={e => edit('sampleQty', e.target.valueAsNumber || null)} /></label>
        <label className="field">样机目标日期<input type="date" value={brief.sampleDate} onChange={e => edit('sampleDate', e.target.value)} /></label>
        <label className="field">批量交付日期<input type="date" value={brief.batchDate} onChange={e => edit('batchDate', e.target.value)} /></label>
      </div>
      <label className="field">规格、包装、贴牌及待确认事项<textarea maxLength={2400} value={brief.requirements} onChange={e => edit('requirements', e.target.value)} /></label>
      {!ready && selected.length > 0 && <p className="hint">站内发送需要已接入的供应商，并核对合作方式、数量和单位。公开资料里的候选可下载询价草稿，再通过资料来源联系。</p>}
      {!brief.product.trim() && <p className="hint">填写产品后才能分析候选。</p>}
      {brief.product.trim() && !brief.role && (
        <p className="hint" role="status">
          请先选择合作方式（整机/成品代工、来图/来样加工、定制服务商或现货供货），再点「分析并比较候选」。
        </p>
      )}
      <div className="sourcing-actions">
        <button type="button" className="primary-btn" disabled={!!busy || !brief.product.trim() || !brief.role} onClick={() => void run('analysis', analyzeFactories)}>
          {busy === 'analysis' ? '正在分析…' : '分析并比较候选'}
        </button>
        <button type="button" className="primary-btn" disabled={!ready || !!busy} onClick={() => void run('send', send)}>{busy === 'send' ? '发送中…' : '逐厂发送询价'}</button>
        <button type="button" className="secondary-btn" disabled={!comparison.length || !brief.product.trim()} onClick={downloadBrief}>下载逐厂询价草稿</button>
        <button type="button" className="secondary-btn" disabled={!!busy || !(query.trim() || brief.product.trim())} onClick={() => void run('zhihu', findReferences)}>{busy === 'zhihu' ? '搜索中…' : '查知乎工艺参考'}</button>
      </div>
      {analysis && <section>
        <h3>{analysis.mode === 'deepseek' ? 'DeepSeek 推荐顺序' : '按目录条件筛选'}</h3>
        {!analysis.candidates.length && <p>暂未找到适配候选。试试目录中的产品关键词，或更换合作方式。</p>}
        <ol>{analysis.candidates.map(row => <li key={row.id}>
          <strong>{row.name}</strong> · 匹配 {row.matchedProducts.join('、')}{row.matchedProcesses.length ? ' · ' + row.matchedProcesses.join('、') : ''}
          <p>{row.gaps.join('，')}</p>
          <button type="button" className="secondary-btn" onClick={() => {
            const factory = catalog.find(item => item.id === row.id)
            if (factory) toggle(factory)
          }}>{selected.includes(row.id) ? '移出名单' : '加入名单'}</button>
        </li>)}</ol>
      </section>}
      {status && <p role="status">{status}</p>}
      {sources.length > 0 && <ul>{sources.map(item => <li key={item.url}>
        <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a> · {item.author || '作者未提供'}
      </li>)}</ul>}
      <h3>我的生产询价</h3>
      <button type="button" className="secondary-btn" onClick={() => void inquiries.reload()}>刷新厂商答复</button>
      {inquiries.error && <p role="alert">{inquiries.error}</p>}
      {!inquiries.rows.length && <p>暂无已发送的询价。</p>}
      <InquiryRows rows={inquiries.rows} orders={orders.rows} onOrder={placeOrder} busy={busy} />

      <h3>我的生产意向单</h3>
      <button type="button" className="secondary-btn" onClick={() => void orders.reload()}>刷新意向单</button>
      {orders.error && <p role="alert">{orders.error}</p>}
      {!orders.rows.length && <p>暂无生产意向单。厂商答复报价后，可在上方按报价版本生成。</p>}
      {orders.rows.length > 0 && <div className="sourcing-table">
        <table>
          <caption>报价快照与支付进度</caption>
          <thead><tr><th>意向单与厂商</th><th>报价与金额</th><th>进度</th><th>操作</th></tr></thead>
          <tbody>{orders.rows.map(order => <tr key={order.id}>
            <td>
              <strong>{order.id}</strong><br />
              {order.factory.name}<br />
              {order.brief.product} × {order.brief.batchQty} {order.brief.unit}
            </td>
            <td>
              <div>第 {order.quote.revision} 版报价 · {order.currency}</div>
              <div>批量单价 {order.unitPrice ?? '待询'} × {order.batchQty} = {order.subtotal?.toLocaleString() ?? '待询'}</div>
              <div>
                样机费 {order.quote.sampleFee == null ? '未计' : order.currency + ' ' + order.quote.sampleFee.toLocaleString()}
                {' · '}模具费 {order.quote.toolingFee == null ? '未计' : order.currency + ' ' + order.quote.toolingFee.toLocaleString()}
              </div>
              <p>合计 {order.currency} {order.total?.toLocaleString() ?? '待询'}</p>
            </td>
            <td>
              <div>{order.status === 'paid' ? '已支付' : '待支付'}</div>
              <small>生成 {new Date(order.createdAt).toLocaleString()}</small>
              {order.paidAt && <><br /><small>支付 {new Date(order.paidAt).toLocaleString()} · {order.paymentMethod}</small></>}
              {order.txnNo && <><br /><small>流水 {order.txnNo}</small></>}
            </td>
            <td>
              {order.status === 'created'
                ? <button type="button" className="primary-btn" disabled={!!busy} onClick={() => void payOrder(order)}>
                    {busy === 'pay' ? '支付中…' : '模拟支付'}
                  </button>
                : <span className="badge recommend">已支付</span>}
            </td>
          </tr>)}</tbody>
        </table>
      </div>}
    </section>
  )
}

function InquiryRows({ rows, onReply, orders = [], onOrder, busy }: {
  rows: FactoryInquiry[]
  onReply?: (row: FactoryInquiry) => void
  orders?: FactoryOrder[]
  onOrder?: (row: FactoryInquiry) => void
  busy?: string
}) {
  if (!rows.length) return null
  return <div className="sourcing-table">
    <table>
      <thead><tr><th>询价与产品</th><th>生产要求</th><th>进度与报价</th></tr></thead>
      <tbody>{rows.map(row => {
        const latest = row.quotes[row.quotes.length - 1]
        const order = onOrder ? orders.find(item => item.inquiryId === row.id) : undefined
        return <tr key={row.id}>
          <td>{row.factory.name}{row.factory.demo ? '（演示）' : ''}<br />{row.brief.product} · {row.id}</td>
          <td>
            {row.brief.market && <div>目标市场 {row.brief.market}</div>}
            <div>首批 {row.brief.batchQty} {row.brief.unit}{row.brief.batchDate ? ' · ' + row.brief.batchDate : ''}</div>
            {row.brief.sampleQty != null && <div>样机 {row.brief.sampleQty} {row.brief.unit}{row.brief.sampleDate ? ' · ' + row.brief.sampleDate : ''}</div>}
            <p className="sourcing-text">{row.brief.requirements}</p>
          </td>
          <td>{row.status === 'replied' ? '已答复' : '已发送 · 待答复'}
            {row.quotes.length > 0 && <details><summary>报价与费用口径（{row.quotes.length} 版）</summary>{[...row.quotes].reverse().map(quote => <div key={quote.revision}>
              <p>第 {quote.revision} 版 · {quote.currency} · {new Date(quote.at).toLocaleString()}</p>
              <p>批量单价 {quote.unitPrice ?? '待询'} / {row.brief.unit} · 样机费用 {quote.sampleFee ?? '待询'} · 模具费 {quote.toolingFee ?? '待询'} · 交期 {quote.leadDays != null ? quote.leadDays + ' 天' : '待询'}</p>
                {quote.unitPrice != null && row.brief.batchQty != null && <p>首批货款 {quote.currency} {(quote.unitPrice * row.brief.batchQty).toLocaleString(undefined, {maximumFractionDigits: 2})}
                  {quote.sampleFee != null && quote.toolingFee != null && <> · 含本次样机费和模具费 {quote.currency} {(quote.unitPrice * row.brief.batchQty + quote.sampleFee + quote.toolingFee).toLocaleString(undefined, {maximumFractionDigits: 2})}</>}
                  。运费与税费按报价条款确认。</p>}
              <p className="sourcing-text">{quote.terms}</p>
            </div>)}</details>}
            {onOrder && (order
              ? <p>已生成生产意向单 <strong>{order.id}</strong> · {order.status === 'paid' ? '已支付' : '待支付'}</p>
              : latest ? (latest.unitPrice != null
                ? <button type="button" className="secondary-btn" disabled={!!busy} onClick={() => onOrder(row)}>
                    {busy === 'order' ? '生成中…' : `按第 ${latest.revision} 版报价生成意向单`}
                  </button>
                : <p className="hint">最新报价缺少批量单价，暂不能生成意向单。</p>)
              : null)}
            {onReply && <QuoteForm key={row.revision} row={row} onReply={onReply} />}
          </td>
        </tr>
      })}</tbody>
    </table>
  </div>
}

function QuoteForm({ row, onReply }: { row: FactoryInquiry; onReply: (row: FactoryInquiry) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const last = row.quotes[row.quotes.length - 1]
  return <details><summary>{last ? '补充一版报价' : '填写厂商答复'}</summary>
    <form onSubmit={async event => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      const amount = (key: string) => form.get(key) === '' ? null : Number(form.get(key))
      const quote: FactoryQuote = { revision: row.revision, currency: String(form.get('currency')).trim().toUpperCase(),
        unitPrice: amount('unitPrice'), sampleFee: amount('sampleFee'), toolingFee: amount('toolingFee'),
        leadDays: amount('leadDays'), terms: String(form.get('terms')) }
      setBusy(true)
      setError('')
      try { onReply(await api.replyToFactoryInquiry(row.id, quote)) } catch (err) { setError(message(err)) }
      finally { setBusy(false) }
    }}>
      <label className="field">币种<input name="currency" required pattern="[A-Za-z]{3}" defaultValue={last?.currency || 'CNY'} /></label>
      <label className="field">批量单价<input name="unitPrice" type="number" min="0" step="0.01" defaultValue={last?.unitPrice ?? ''} /></label>
      <label className="field">样机总费用<input name="sampleFee" type="number" min="0" step="0.01" defaultValue={last?.sampleFee ?? ''} /></label>
      <label className="field">模具费<input name="toolingFee" type="number" min="0" step="0.01" defaultValue={last?.toolingFee ?? ''} /></label>
      <label className="field">交期（天）<input name="leadDays" type="number" min="1" step="1" defaultValue={last?.leadDays ?? ''} /></label>
      <label className="field">数量、费用范围和交货条件<textarea name="terms" required maxLength={2400} defaultValue={last?.terms || ''} /></label>
      <button className="primary-btn" disabled={busy}>{busy ? '发送中…' : '提交答复'}</button>
      {error && <p role="alert">{error}</p>}
    </form>
  </details>
}

export function SupplierInquiries() {
  const inquiries = useInquiries()
  return <section className="card">
    <h2>收到的生产询价</h2>
    <button type="button" className="secondary-btn" onClick={() => void inquiries.reload()}>刷新询价</button>
    {inquiries.error && <p role="alert">{inquiries.error}</p>}
    {!inquiries.rows.length && <p>暂无生产询价。</p>}
    <InquiryRows rows={inquiries.rows} onReply={row => inquiries.setRows(prev => prev.map(item => item.id === row.id ? row : item))} />
  </section>
}
