import { useState } from 'react'
import { threadKey } from '../types'
import type { Connection, Demand, Message, Supply, User } from '../types'

interface Props {
  currentUser: User
  connections: Connection[]
  demands: Demand[]
  supplies: Supply[]
  messages: Record<string, Message[]>
  activeKey: string | null
  onOpen: (key: string) => void
  onSend: (key: string, text: string) => void
  onBack: () => void
}

interface ThreadView {
  key: string
  peerId: string
  connectionId: string
  categories: string
  lastMessage: string
}

export default function Messages({ currentUser, connections, demands, supplies, messages, activeKey, onOpen, onSend, onBack }: Props) {
  const [draft, setDraft] = useState('')

  const threads: ThreadView[] = []
  for (const c of connections) {
    const demand = demands.find((d) => d.id === c.demandId)
    const connSupplies = c.supplyIds
      .map((id) => supplies.find((s) => s.id === id))
      .filter((s): s is Supply => Boolean(s))
    if (currentUser.role === 'buyer') {
      if (!demand || demand.buyerId !== currentUser.id) continue
      for (const s of connSupplies) {
        const key = threadKey({ connectionId: c.id, supplierId: s.supplierId })
        const msgs = messages[key] || []
        threads.push({
          key,
          peerId: s.supplierId,
          connectionId: c.id,
          categories: s.category,
          lastMessage: msgs.length ? msgs[msgs.length - 1].text : '暂无消息，点击开始沟通',
        })
      }
    } else {
      const mine = connSupplies.filter((s) => s.supplierId === currentUser.id)
      if (!mine.length || !demand) continue
      const key = threadKey({ connectionId: c.id, supplierId: currentUser.id })
      const msgs = messages[key] || []
      threads.push({
        key,
        peerId: demand.buyerId,
        connectionId: c.id,
        categories: mine.map((s) => s.category).join('、'),
        lastMessage: msgs.length ? msgs[msgs.length - 1].text : '暂无消息，点击开始沟通',
      })
    }
  }

  const active = threads.find((t) => t.key === activeKey) || null
  const activeMessages = active ? messages[active.key] || [] : []

  function send() {
    const text = draft.trim()
    if (!text || !active) return
    onSend(active.key, text)
    setDraft('')
  }

  return (
    <div className="page">
      <div className="match-summary card">
        <h2>私信沟通</h2>
        <button className="secondary-btn" onClick={onBack}>
          返回
        </button>
      </div>
      {threads.length === 0 ? (
        <div className="card empty-state">
          <p className="hint">暂无可沟通的会话。建立连接（生成意向单）后，买卖双方即可在这里私信。</p>
        </div>
      ) : (
        <div className="chat-layout">
          <aside className="thread-list">
            {threads.map((t) => (
              <div key={t.key} className={`thread-item ${active?.key === t.key ? 'active' : ''}`} onClick={() => onOpen(t.key)}>
                <strong>
                  {currentUser.role === 'buyer' ? `供应商 ${t.peerId}` : `需求方 ${t.peerId}`}
                  <span className="supply-id">{t.connectionId}</span>
                </strong>
                <p className="hint">{t.categories}</p>
                <p className="thread-preview">{t.lastMessage}</p>
              </div>
            ))}
          </aside>
          <section className="card chat-panel">
            {active ? (
              <>
                <h2>
                  与 {currentUser.role === 'buyer' ? `供应商 ${active.peerId}` : `需求方 ${active.peerId}`} 的会话
                  <span className="supply-id">意向单 {active.connectionId} · {active.categories}</span>
                </h2>
                <div className="chat-messages">
                  {activeMessages.length === 0 && <p className="hint">还没有消息，打个招呼吧。</p>}
                  {activeMessages.map((m, i) => (
                    <div key={i} className={`chat-bubble-row ${m.senderId === currentUser.id ? 'mine' : ''}`}>
                      <div className="chat-bubble">
                        <span className="chat-sender">{m.senderId}</span>
                        <p>{m.text}</p>
                        <span className="chat-time">{m.at}</span>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="chat-input-row">
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && send()}
                    placeholder="输入消息，回车发送"
                  />
                  <button className="primary-btn" onClick={send} disabled={!draft.trim()}>
                    发送
                  </button>
                </div>
              </>
            ) : (
              <p className="hint">从左侧选择一个会话开始沟通。</p>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
