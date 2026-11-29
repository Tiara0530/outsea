import { useCallback, useEffect, useState } from 'react'
import Login from './pages/Login'
import BuyerHome from './pages/BuyerHome'
import MatchResult from './pages/MatchResult'
import SupplierHome from './pages/SupplierHome'
import Connections from './pages/Connections'
import Messages from './pages/Messages'
import Payment from './pages/Payment'
import { DEMAND_JIA } from './mock/data'
import { api, ApiError, SESSION_EXPIRED } from './api/client'
import type { DemandInput, SupplyInput } from './api/client'
import type { Connection, Demand, MatchResult as MatchResultData, Supply, ThreadRef, User } from './types'

type View = 'publish' | 'match' | 'connections' | 'home' | 'messages' | 'payment'

const STEPS = ['发布需求', '匹配推荐', '意向单']

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [booting, setBooting] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    function expired() {
      setUser(null)
      setError('登录已过期，请重新登录。')
    }
    window.addEventListener(SESSION_EXPIRED, expired)
    api.me().then((account) => {
      if (active) setUser(account)
    }).catch((err) => {
      if (active && !(err instanceof ApiError && err.code === 40101)) {
        setError(err instanceof Error ? err.message : '无法连接服务')
      }
    }).finally(() => { if (active) setBooting(false) })
    return () => {
      active = false
      window.removeEventListener(SESSION_EXPIRED, expired)
    }
  }, [])

  async function login(account: string, password: string) {
    const authenticated = await api.login({ account, password })
    setError('')
    setUser(authenticated)
  }
  if (booting) return <div className="boot-screen">正在恢复会话…</div>
  if (!user) return <Login serverError={error} onLogin={login} />
  return <Workspace key={user.id} currentUser={user} onLogout={() => setUser(null)} />
}

function Workspace({ currentUser, onLogout }: { currentUser: User; onLogout: () => void }) {
  const homeView = currentUser.role === 'buyer' ? 'publish' : 'home'
  const [view, setView] = useState<View>(homeView)
  const [demands, setDemands] = useState<Demand[]>([])
  const [supplies, setSupplies] = useState<Supply[]>([])
  const [connections, setConnections] = useState<Connection[]>([])
  const [currentDemand, setCurrentDemand] = useState<Demand | null>(null)
  const [result, setResult] = useState<MatchResultData | null>(null)
  const [thread, setThread] = useState<ThreadRef | null>(null)
  const [paymentId, setPaymentId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [matchError, setMatchError] = useState('')
  const [matchVersion, setMatchVersion] = useState(0)
  const [matching, setMatching] = useState(false)
  const step = view === 'publish' ? 0 : view === 'match' ? 1 : view === 'connections' ? 2 : -1

  const loadAll = useCallback(async () => {
    setLoading(true)
    setLoadError('')
    try {
      const [demandList, supplyList, connectionList] = await Promise.all([
        api.listDemands(),
        currentUser.role === 'supplier' ? api.listSupplies(true) : [],
        api.listConnections(),
      ])
      setDemands(demandList)
      setSupplies(supplyList)
      setConnections(connectionList)
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [currentUser.role])
  useEffect(() => { void loadAll() }, [loadAll])

  useEffect(() => {
    if (view !== 'match' || !currentDemand) return
    let active = true
    setMatching(true)
    setMatchError('')
    api.matchDemand(currentDemand.id).then((data) => {
      if (active) setResult(data)
    }).catch((err) => {
      if (active) setMatchError(err instanceof Error ? err.message : '匹配失败')
    }).finally(() => { if (active) setMatching(false) })
    return () => { active = false }
  }, [view, currentDemand, matchVersion])

  async function refreshOrders() {
    setLoadError('')
    try {
      const [demandList, connectionList] = await Promise.all([api.listDemands(), api.listConnections()])
      setDemands(demandList)
      setConnections(connectionList)
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : '意向单刷新失败')
    }
  }

  function openDemand(demand: Demand | null, target: 'publish' | 'match') {
    setActionError('')
    setMatchError('')
    setResult(null)
    setCurrentDemand(demand)
    setView(target)
  }

  async function handlePublish(fields: DemandInput) {
    const demand = currentDemand
      ? await api.updateDemand(currentDemand.id, fields)
      : await api.createDemand(fields)
    setDemands((prev) => [demand, ...prev.filter(item => item.id !== demand.id)])
    openDemand(demand, 'match')
  }

  async function handleConnect(supplyIds: string[], skippedCategories: string[]) {
    if (!currentDemand) return
    setActionError('')
    try {
      const connection = await api.createConnection({ demandId: currentDemand.id, supplyIds, skippedCategories })
      setConnections((prev) => [connection, ...prev.filter(item => item.id !== connection.id)])
      setView('connections')
    } catch (err) {
      setActionError(err instanceof Error ? err.message : '建单失败')
    }
  }

  async function saveSupply(fields: SupplyInput, id: string | null) {
    const supply = id ? await api.updateSupply(id, fields) : await api.createSupply(fields)
    setSupplies(prev => [supply, ...prev.filter(item => item.id !== supply.id)])
  }

  async function removeSupply(id: string) {
    await api.deleteSupply(id)
    setSupplies(prev => prev.filter(item => item.id !== id))
  }

  function openThread(connectionId: string, supplierId: string) {
    setThread({ connectionId, supplierId })
    setView('messages')
  }

  async function logout() {
    try {
      await api.logout()
      onLogout()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : '退出失败，请重试')
    }
  }

  function openPayment(id: string) {
    setPaymentId(id)
    setView('payment')
  }

  const paymentConnection = connections.find(item => item.id === paymentId)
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
          <span className="mock-badge">真实后端 · 数据已持久化</span>
          <span className="user-chip">
            {currentUser.name} · {currentUser.role === 'buyer' ? '需求方' : '供给方'}
          </span>
          <button className="secondary-btn" onClick={() => { setThread(null); setView('messages') }}>
            私信
          </button>
          <button className="secondary-btn" onClick={() => void logout()}>
            退出登录
          </button>
        </div>
      </header>

      {currentUser.role === 'buyer' && ['publish', 'match', 'connections'].includes(view) && (
        <nav className="steps">
          {STEPS.map((label, index) => (
            <button
              key={label}
              className={`step ${index === step ? 'current' : ''} ${step > -1 && index < step ? 'done' : ''}`}
              disabled={index === 1 && !currentDemand}
              onClick={() => { setActionError(''); setView(index === 0 ? 'publish' : index === 1 ? 'match' : 'connections') }}
            >
              <span className="step-no">{index + 1}</span>
              {label}
              {index === 2 && connections.length > 0 && (
                <span className="step-count">{connections.length}</span>
              )}
            </button>
          ))}
        </nav>
      )}

      <main className="content">
        {actionError && <div role="alert" className="error-bar">{actionError}</div>}
        {loadError && <div role="alert" className="error-bar">{loadError} <button onClick={loadAll}>重新加载</button></div>}
        {loading ? (
          <div className="card empty-state">正在从后端加载数据…</div>
        ) : view === 'payment' && paymentConnection ? (
          <Payment
            connection={paymentConnection}
            onPaid={updated => setConnections(prev => prev.map(c => c.id === updated.id ? updated : c))}
            onBack={() => setView('connections')}
          />
        ) : view === 'messages' ? (
          <Messages
            currentUser={currentUser}
            focus={thread}
            onBack={() => {
              setThread(null)
              setView(homeView)
            }}
          />
        ) : currentUser.role === 'supplier' ? (
          <SupplierHome
            currentUser={currentUser}
            supplies={supplies}
            connections={connections}
            demands={demands}
            onSave={saveSupply}
            onRemove={removeSupply}
            onRefresh={refreshOrders}
            onMessage={openThread}
          />
        ) : view === 'publish' ? (
          <>
            <section className="card">
              <h2>我的需求</h2>
              <button className="secondary-btn" disabled={!currentDemand} onClick={() => openDemand(null, 'publish')}>新建需求</button>
              {demands.map(demand => <div className="received-row" key={demand.id}>
                <span>{demand.product} × {demand.quantity} · {demand.id}</span>
                <button className="secondary-btn" onClick={() => openDemand(demand, 'publish')}>修改</button>
                <button className="secondary-btn" onClick={() => openDemand(demand, 'match')}>查看匹配</button>
              </div>)}
            </section>
            <BuyerHome key={currentDemand?.id ?? 'new'} editing={!!currentDemand}
              initial={currentDemand ?? { ...DEMAND_JIA, buyerId: currentUser.id }} onPublish={handlePublish} />
          </>
        ) : view === 'match' && currentDemand ? (matching || matchError || !result ? (
          <section className="card" aria-live="polite">
            <h2>需求 {currentDemand.id}</h2>
            {matchError ? <><p>{matchError}</p><button onClick={() => setMatchVersion(v => v + 1)}>重试匹配</button></> : '正在匹配…'}
          </section>
        ) : (
          <MatchResult
            demand={currentDemand}
            result={result}
            onBack={() => setView('publish')}
            onRematch={() => setMatchVersion(v => v + 1)}
            onConnect={handleConnect}
          />
        )) : (
          <Connections
            currentUser={currentUser}
            connections={connections}
            demands={demands}
            onMessage={openThread}
            onPay={openPayment}
          />
        )}
      </main>
    </div>
  )
}
