import { useCallback, useEffect, useState } from 'react'
import Login from './pages/Login'
import BuyerHome from './pages/BuyerHome'
import MatchResult from './pages/MatchResult'
import SupplierHome from './pages/SupplierHome'
import Connections from './pages/Connections'
import Messages from './pages/Messages'
import Payment from './pages/Payment'
import { SourcingWorkspace, SupplierInquiries } from './pages/Sourcing'
import { BLANK_DEMAND } from './mock/data'
import { api, ApiError, SESSION_EXPIRED } from './api/client'
import type { DemandInput, RegisterInput, SupplyInput } from './api/client'
import type { Connection, Demand, Supply, ThreadRef, User } from './types'

type View = 'publish' | 'match' | 'connections' | 'home' | 'messages' | 'payment'

const STEPS = ['采购工作台', '配件匹配', '意向单']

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
  async function register(payload: RegisterInput) {
    const authenticated = await api.register(payload)
    setError('')
    setUser(authenticated)
  }
  if (booting) return <div className="boot-screen">正在恢复会话…</div>
  if (!user) return <Login serverError={error} onLogin={login} onRegister={register} />
  return <Workspace key={user.id} currentUser={user} onLogout={() => setUser(null)} />
}

function Workspace({ currentUser, onLogout }: { currentUser: User; onLogout: () => void }) {
  const homeView = currentUser.role === 'buyer' ? 'publish' : 'home'
  const [view, setView] = useState<View>(homeView)
  const [demands, setDemands] = useState<Demand[]>([])
  const [supplies, setSupplies] = useState<Supply[]>([])
  const [connections, setConnections] = useState<Connection[]>([])
  const [currentDemand, setCurrentDemand] = useState<Demand | null>(null)
  const [thread, setThread] = useState<ThreadRef | null>(null)
  const [paymentId, setPaymentId] = useState<string | null>(null)
  const [matchMode, setMatchMode] = useState<'factory' | 'bom'>('factory')
  const [modePicked, setModePicked] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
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
      if (currentUser.role === 'buyer') {
        try {
          const id = sessionStorage.getItem('outsea:editor:' + currentUser.id)
          setCurrentDemand(demandList.find(d => d.id === id && d.buyerId === currentUser.id) ?? null)
        } catch { /* The new demand form remains available. */ }
      }
      setSupplies(supplyList)
      setConnections(connectionList)
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [currentUser.role, currentUser.id])
  useEffect(() => { void loadAll() }, [loadAll])
  useEffect(() => { if (currentDemand) { setMatchMode('bom'); setModePicked(true) } }, [currentDemand])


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
    setMatchMode('bom')
    setModePicked(true)
    setCurrentDemand(demand)
    try {
      const key = 'outsea:editor:' + currentUser.id
      if (demand) sessionStorage.setItem(key, demand.id)
      else sessionStorage.removeItem(key)
    } catch { /* The editor also works without session storage. */ }
    setView(target)
  }

  async function handlePublish(fields: DemandInput) {
    const demand = currentDemand
      ? await api.updateDemand(currentDemand.id, fields)
      : await api.createDemand(fields)
    setDemands((prev) => [demand, ...prev.filter(item => item.id !== demand.id)])
    openDemand(demand, 'match')
  }

  async function handleConnect(supplyIds: string[], skippedCategories: string[], quantities: Record<string, number>, unitPrices: Record<string, number>) {
    if (!currentDemand) return
    setActionError('')
    try {
      const connection = await api.createConnection({ demandId: currentDemand.id, supplyIds, skippedCategories, quantities, unitPrices })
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
            <h1>出海企业生产对接平台</h1>
            <p>生产备料 · 供给匹配 · 合作意向 · 厂商沟通</p>
          </div>
        </div>
        <div className="topbar-right">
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

      {currentUser.role === 'buyer' && modePicked && matchMode === 'bom' && ['publish', 'match', 'connections'].includes(view) && (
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
        {currentUser.role === 'buyer' && modePicked && ['match', 'connections'].includes(view) && (
          <button type="button" className="secondary-btn mode-back-bar" onClick={() => { setView('publish'); setModePicked(false) }}>
            ← 返回匹配方式
          </button>
        )}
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
          <>
          <SupplierInquiries />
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
          </>
        ) : view === 'publish' ? (
          !modePicked ? (
            <section className="card mode-chooser">
              <h2>选择匹配方式</h2>
              <p className="hint">两种方式对应不同的数据和后续流程；选定后可随时返回切换。</p>
              <div className="match-mode-picker" aria-label="选择匹配方式">
                <button
                  type="button"
                  className="mode-card"
                  onClick={() => { setActionError(''); setMatchMode('factory'); setModePicked(true) }}
                >
                  <strong>按工厂 / 能力匹配 <em>推荐</em></strong>
                  <span>整机代工、部件制造、定制服务商；发送生产询价，答复后生成生产意向单。</span>
                </button>
                <button
                  type="button"
                  className="mode-card"
                  onClick={() => { setActionError(''); setMatchMode('bom'); setModePicked(true) }}
                >
                  <strong>按 BOM 匹配部件</strong>
                  <span>按品类和规格匹配现有供应商报价，生成配件采购意向单。</span>
                </button>
              </div>
            </section>
          ) : (
            <>
              <div className="mode-current">
                <button type="button" className="back-link" onClick={() => setModePicked(false)}>← 返回匹配方式</button>
                <span>当前：{matchMode === 'factory' ? '按工厂 / 能力匹配' : '按 BOM 匹配部件'}</span>
              </div>

              {matchMode === 'factory' ? (
                <SourcingWorkspace userId={currentUser.id} />
              ) : (
                <section className="card legacy-bom">
                  <div className="legacy-bom-head">
                    <div>
                      <h2>配件采购需求</h2>
                      <p className="hint">
                        填写产品与各品类规格，按品类匹配现有供应商报价；发布后进入配件匹配与意向单。
                      </p>
                    </div>
                  </div>
                  <p>已有 {connections.length} 张配件采购意向单。 <button className="secondary-btn" onClick={() => setView('connections')}>查看采购记录</button></p>
                  <button className="secondary-btn" disabled={!currentDemand} onClick={() => openDemand(null, 'publish')}>新建需求</button>
                  {demands.map(demand => <div className="received-row" key={demand.id}>
                    <span>{demand.product} × {demand.quantity} · {demand.id}</span>
                    <button className="secondary-btn" onClick={() => openDemand(demand, 'publish')}>修改</button>
                    <button className="secondary-btn" onClick={() => openDemand(demand, 'match')}>查看匹配</button>
                  </div>)}
                  <BuyerHome key={currentDemand?.id ?? 'new'} editing={!!currentDemand}
                    initial={currentDemand ?? { ...BLANK_DEMAND, buyerId: currentUser.id }} onPublish={handlePublish} />
                </section>
              )}
            </>
          )
        ) : view === 'match' && currentDemand ? (
          <MatchResult key={currentDemand.id} demand={currentDemand}
            onBack={() => setView('publish')} onConnect={handleConnect} />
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
