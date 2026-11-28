import { useCallback, useEffect, useState } from 'react'
import Login from './pages/Login'
import BuyerHome from './pages/BuyerHome'
import MatchResult from './pages/MatchResult'
import SupplierHome from './pages/SupplierHome'
import Connections from './pages/Connections'
import Messages from './pages/Messages'
import Payment from './pages/Payment'
import { DEMAND_JIA } from './mock/data'
import { api, ApiError } from './api/client'
import type { DemandInput, SupplyInput } from './api/client'
import type { Connection, Demand, MatchResult as MatchResultData, Supply, ThreadRef, User } from './types'

type View = 'publish' | 'match' | 'connections' | 'home' | 'messages' | 'payment'

const STEPS = ['发布需求', '匹配推荐', '意向单']

export default function App() {
  const [currentUser, setCurrentUser] = useState<User | null>(null)
  const [booting, setBooting] = useState(true)
  const [serverError, setServerError] = useState('')
  const [view, setView] = useState<View>('publish')
  const [demands, setDemands] = useState<Demand[]>([])
  const [supplies, setSupplies] = useState<Supply[]>([])
  const [connections, setConnections] = useState<Connection[]>([])
  const [currentDemand, setCurrentDemand] = useState<Demand | null>(null)
  const [result, setResult] = useState<MatchResultData | null>(null)
  const [thread, setThread] = useState<ThreadRef | null>(null)
  const [paymentId, setPaymentId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [actionError, setActionError] = useState('')

  const step = view === 'publish' ? 0 : view === 'match' ? 1 : view === 'connections' ? 2 : -1

  const loadAll = useCallback(async () => {
    setLoading(true)
    setActionError('')
    try {
      const [demandList, supplyList, connectionList] = await Promise.all([
        api.listDemands(),
        api.listSupplies(),
        api.listConnections(),
      ])
      setDemands(demandList)
      setSupplies(supplyList)
      setConnections(connectionList)
    } catch (err) {
      setActionError(
        err instanceof Error
          ? `${err.message}。请确认后端已启动：cd backend && python main.py（默认 8000 端口）。`
          : '无法连接后端',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let alive = true
    ;(async () => {
      try {
        const user = await api.me()
        if (!alive) return
        setCurrentUser(user)
        await loadAll()
      } catch (err) {
        if (alive && !(err instanceof ApiError && err.code === 40101)) {
          setServerError(
            err instanceof Error
              ? `${err.message}。请先启动后端：cd backend && python main.py`
              : '无法连接后端',
          )
        }
      } finally {
        if (alive) setBooting(false)
      }
    })()
    return () => {
      alive = false
    }
  }, [loadAll])

  async function run(action: () => Promise<void>) {
    setActionError('')
    try {
      await action()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : '操作失败')
    }
  }

  async function login(account: string, password: string) {
    const user = await api.login({ account, password })
    setServerError('')
    setCurrentUser(user)
    setView(user.role === 'buyer' ? 'publish' : 'home')
    setCurrentDemand(null)
    setResult(null)
    setThread(null)
    await loadAll()
  }

  async function logout() {
    try {
      await api.logout()
    } catch {
      // 忽略登出失败，前端状态照样清空
    }
    setCurrentUser(null)
    setDemands([])
    setSupplies([])
    setConnections([])
    setCurrentDemand(null)
    setResult(null)
    setThread(null)
    setPaymentId(null)
    setView('publish')
  }

  async function handlePublish(fields: DemandInput) {
    await run(async () => {
      const demand = await api.createDemand(fields)
      setDemands((prev) => [...prev, demand])
      setCurrentDemand(demand)
      setResult(await api.matchDemand(demand.id))
      setView('match')
    })
  }

  async function handleRematch() {
    if (!currentDemand) return
    await run(async () => {
      setSupplies(await api.listSupplies())
      setResult(await api.matchDemand(currentDemand.id))
    })
  }

  async function handleConnect(supplyIds: string[], skippedCategories: string[]) {
    if (!currentDemand) return
    await run(async () => {
      const connection = await api.createConnection({
        demandId: currentDemand.id,
        supplyIds,
        skippedCategories,
      })
      setConnections((prev) =>
        prev.some((item) => item.id === connection.id)
          ? prev.map((item) => (item.id === connection.id ? connection : item))
          : [connection, ...prev],
      )
      setView('connections')
    })
  }

  async function handleAddSupply(fields: SupplyInput) {
    await run(async () => {
      const supply = await api.createSupply(fields)
      setSupplies((prev) => [...prev, supply])
    })
  }

  function openThread(connectionId: string, supplierId: string) {
    setThread({ connectionId, supplierId })
    setView('messages')
  }

  function openPayment(connectionId: string) {
    setPaymentId(connectionId)
    setView('payment')
  }

  function handlePaid(updated: Connection) {
    setConnections((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
  }

  if (booting) {
    return (
      <div className="boot-screen">
        <span className="brand-logo">Outsea</span>
        <p>正在连接后端…</p>
      </div>
    )
  }

  if (!currentUser) {
    return <Login onLogin={login} serverError={serverError} />
  }

  const homeView = currentUser.role === 'buyer' ? 'publish' : 'home'
  const paymentConnection = paymentId ? connections.find((item) => item.id === paymentId) || null : null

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
          <button className="secondary-btn" onClick={() => setView('messages')}>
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
              onClick={() => setView(index === 0 ? 'publish' : index === 1 ? 'match' : 'connections')}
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
        {actionError && (
          <div className="error-bar">
            {actionError}{' '}
            <button className="secondary-btn" onClick={() => void loadAll()}>
              重新加载
            </button>
          </div>
        )}
        {loading ? (
          <div className="card empty-state">正在从后端加载数据…</div>
        ) : view === 'payment' && paymentConnection ? (
          <Payment
            connection={paymentConnection}
            onPaid={handlePaid}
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
            onAdd={handleAddSupply}
            onMessage={openThread}
          />
        ) : view === 'publish' ? (
          <BuyerHome
            initial={{ ...DEMAND_JIA, buyerId: currentUser.id }}
            onPublish={handlePublish}
          />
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
            onMessage={openThread}
            onPay={openPayment}
          />
        )}
      </main>
    </div>
  )
}
