import { useEffect, useState } from 'react'
import Login from './pages/Login'
import BuyerHome from './pages/BuyerHome'
import MatchResult from './pages/MatchResult'
import SupplierHome from './pages/SupplierHome'
import Connections from './pages/Connections'
import Messages from './pages/Messages'
import Payment from './pages/Payment'
import { DEMAND_JIA } from './mock/data'
import { api } from './api/client'
import { threadKey } from './types'
import type { Connection, Demand, MatchResult as MatchResultData, Message, Supply, User } from './types'

type View = 'publish' | 'match' | 'connections' | 'home' | 'messages' | 'payment'

const STEPS = ['发布需求', '匹配推荐', '意向单']

export default function App() {
  const [currentUser, setCurrentUser] = useState<User | null>(null)
  const [view, setView] = useState<View>('publish')
  const [demands, setDemands] = useState<Demand[]>([])
  const [supplies, setSupplies] = useState<Supply[]>([])
  const [connections, setConnections] = useState<Connection[]>([])
  const [currentDemand, setCurrentDemand] = useState<Demand | null>(null)
  const [result, setResult] = useState<MatchResultData | null>(null)
  const [messages, setMessages] = useState<Record<string, Message[]>>({})
  const [activeThread, setActiveThread] = useState<string | null>(null)
  const [paidIds, setPaidIds] = useState<string[]>([])
  const [paymentId, setPaymentId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [actionError, setActionError] = useState('')

  const step = view === 'publish' ? 0 : view === 'match' ? 1 : view === 'connections' ? 2 : -1

  useEffect(() => {
    if (currentUser) void loadAll()
  }, [currentUser])

  async function loadAll() {
    setLoading(true)
    setActionError('')
    try {
      const [ds, ss, cs] = await Promise.all([api.listDemands(), api.listSupplies(), api.listConnections()])
      setDemands(ds)
      setSupplies(ss)
      setConnections(cs)
    } catch {
      setActionError('无法连接后端。请先启动：cd backend && python main.py（127.0.0.1:8000），然后点击重试。')
    } finally {
      setLoading(false)
    }
  }

  async function run(action: () => Promise<void>) {
    setActionError('')
    try {
      await action()
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '操作失败')
    }
  }

  function login(user: User) {
    setCurrentUser(user)
    setView(user.role === 'buyer' ? 'publish' : 'home')
    setActiveThread(null)
  }

  async function handlePublish(fields: Omit<Demand, 'id'>) {
    if (!currentUser) return
    await run(async () => {
      const demand = await api.createDemand({ ...fields, buyerId: currentUser.id })
      setDemands((prev) => [...prev, demand])
      setCurrentDemand(demand)
      setResult(await api.matchDemand(demand.id))
      setView('match')
    })
  }

  async function handleRematch() {
    if (!currentDemand) return
    await run(async () => {
      setResult(await api.matchDemand(currentDemand.id))
    })
  }

  async function handleConnect(supplyIds: string[], skippedCategories: string[]) {
    if (!currentDemand) return
    await run(async () => {
      const conn = await api.createConnection({ demandId: currentDemand.id, supplyIds })
      setConnections((prev) => [{ ...conn, skippedCategories }, ...prev])
      setView('connections')
    })
  }

  async function handleAddSupply(fields: Omit<Supply, 'id'>) {
    await run(async () => {
      const supply = await api.createSupply(fields)
      setSupplies((prev) => [...prev, supply])
    })
  }

  function openThread(connectionId: string, supplierId: string) {
    setActiveThread(threadKey({ connectionId, supplierId }))
    setView('messages')
  }

  function openPayment(connectionId: string) {
    setPaymentId(connectionId)
    setView('payment')
  }

  function handleSend(key: string, text: string) {
    if (!currentUser) return
    const msg: Message = {
      senderId: currentUser.id,
      text,
      at: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
    }
    setMessages((prev) => ({ ...prev, [key]: [...(prev[key] || []), msg] }))
  }

  if (!currentUser) {
    return <Login onLogin={login} />
  }

  const homeView = currentUser.role === 'buyer' ? 'publish' : 'home'

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-logo">Outsea</span>
          <div>
            <h1>客商对接智能系统</h1>
            <p>需求发布 · 供给上架 · AI 匹配撮合 · 私信沟通</p>
          </div>
        </div>
        <div className="topbar-right">
          <span className="mock-badge">真实后端 · 账号/私信为演示</span>
          <span className="user-chip">
            {currentUser.name} · {currentUser.role === 'buyer' ? '需求方' : '供给方'}
          </span>
          <button className="secondary-btn" onClick={() => setView('messages')}>
            私信
          </button>
          <button className="secondary-btn" onClick={() => setCurrentUser(null)}>
            切换账号
          </button>
        </div>
      </header>

      {currentUser.role === 'buyer' && ['publish', 'match', 'connections'].includes(view) && (
        <nav className="steps">
          {STEPS.map((label, i) => (
            <button
              key={label}
              className={`step ${i === step ? 'current' : ''} ${step > -1 && i < step ? 'done' : ''}`}
              disabled={i === 1 && !currentDemand}
              onClick={() => setView(i === 0 ? 'publish' : i === 1 ? 'match' : 'connections')}
            >
              <span className="step-no">{i + 1}</span>
              {label}
              {i === 2 && connections.length > 0 && <span className="step-count">{connections.length}</span>}
            </button>
          ))}
        </nav>
      )}

      <main className="content">
        {actionError && (
          <div className="error-bar">
            {actionError} <button className="secondary-btn" onClick={() => void loadAll()}>重新加载</button>
          </div>
        )}
        {loading ? (
          <div className="card empty-state">正在从后端加载数据…</div>
        ) : view === 'payment' && paymentId ? (
          <Payment
            connection={connections.find((c) => c.id === paymentId)!}
            demand={demands.find((d) => d.id === connections.find((c) => c.id === paymentId)?.demandId)}
            supplies={supplies}
            onSuccess={(id) => setPaidIds((prev) => [...prev, id])}
            onBack={() => setView('connections')}
          />
        ) : view === 'messages' ? (
          <Messages
            currentUser={currentUser}
            connections={connections}
            demands={demands}
            supplies={supplies}
            messages={messages}
            activeKey={activeThread}
            onOpen={setActiveThread}
            onSend={handleSend}
            onBack={() => setView(homeView)}
          />
        ) : currentUser.role === 'supplier' ? (
          <SupplierHome
            currentUser={currentUser}
            supplies={supplies}
            connections={connections}
            demands={demands}
            onAdd={handleAddSupply}
            onMessage={openThread}
          />
        ) : view === 'publish' ? (
          <BuyerHome initial={{ ...DEMAND_JIA, buyerId: currentUser.id }} onPublish={handlePublish} />
        ) : view === 'match' && currentDemand && result ? (
          <MatchResult
            demand={currentDemand}
            result={result}
            onBack={() => setView('publish')}
            onRematch={handleRematch}
            onConnect={handleConnect}
          />
        ) : (
          <Connections
            currentUser={currentUser}
            connections={connections}
            demands={demands}
            supplies={supplies}
            paidIds={paidIds}
            onMessage={openThread}
            onPay={openPayment}
          />
        )}
      </main>
    </div>
  )
}
