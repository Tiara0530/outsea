import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { findConversation, peerLabel, previewText } from '../lib/conversation'
import { formatClock } from '../lib/format'
import type { Conversation, Message, ThreadRef, User } from '../types'

interface Props {
  currentUser: User
  focus: ThreadRef | null
  onBack: () => void
}

export default function Messages({ currentUser, focus, onBack }: Props) {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const lastSeqRef = useRef(0)
  const pollingRef = useRef(false)

  const active = conversations.find((item) => item.id === activeId) || null

  const refreshConversations = useCallback(async () => {
    try {
      const list = await api.listConversations()
      setConversations(list)
      setError('')
      return list
    } catch (err) {
      setError(err instanceof Error ? err.message : '会话加载失败')
      return []
    }
  }, [])

  const openConversation = useCallback(
    async (conversation: Conversation) => {
      setActiveId(conversation.id)
      setMessages([])
      lastSeqRef.current = 0
      try {
        const page = await api.listMessages(conversation.id, 0)
        setMessages(page.messages)
        lastSeqRef.current = page.nextAfter
        if (page.messages.length) {
          await api.markRead(conversation.id)
          void refreshConversations()
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : '消息加载失败')
      }
    },
    [refreshConversations],
  )

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      const list = await refreshConversations()
      if (cancelled) return
      setLoading(false)
      const target = findConversation(list, focus) || list[0] || null
      if (target) await openConversation(target)
    })()
    return () => {
      cancelled = true
    }
    // 仅首次进入时决定默认会话
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const timer = setInterval(() => {
      void refreshConversations()
    }, 5000)
    return () => clearInterval(timer)
  }, [refreshConversations])

  useEffect(() => {
    if (!activeId) return
    const timer = setInterval(async () => {
      if (pollingRef.current) return
      pollingRef.current = true
      try {
        const page = await api.listMessages(activeId, lastSeqRef.current)
        if (page.messages.length) {
          setMessages((prev) => [...prev, ...page.messages])
          lastSeqRef.current = page.nextAfter
          await api.markRead(activeId)
          void refreshConversations()
        }
      } catch {
        // 轮询失败不打断输入，下一轮再试
      } finally {
        pollingRef.current = false
      }
    }, 3000)
    return () => clearInterval(timer)
  }, [activeId, refreshConversations])

  async function send() {
    const text = draft.trim()
    if (!text || !active) return
    setDraft('')
    setError('')
    try {
      const message = await api.sendMessage(active.id, text)
      setMessages((prev) => (prev.some((item) => item.id === message.id) ? prev : [...prev, message]))
      lastSeqRef.current = Math.max(lastSeqRef.current, message.seq)
      await refreshConversations()
    } catch (err) {
      setDraft(text)
      setError(err instanceof Error ? err.message : '发送失败')
    }
  }

  const unreadTotal = conversations.reduce((sum, item) => sum + (item.unreadCount || 0), 0)

  return (
    <div className="page">
      <div className="match-summary card">
        <h2>
          私信沟通
          {unreadTotal > 0 && <span className="badge recommend">未读 {unreadTotal}</span>}
        </h2>
        <button className="secondary-btn" onClick={onBack}>
          返回
        </button>
      </div>

      {error && <div className="error-bar">{error}</div>}

      {loading ? (
        <div className="card empty-state">正在加载会话…</div>
      ) : conversations.length === 0 ? (
        <div className="card empty-state">
          <p className="hint">
            暂无可沟通的会话。建立连接（生成意向单）后，买卖双方即可在这里私信。
          </p>
        </div>
      ) : (
        <div className="chat-layout">
          <aside className="thread-list">
            {conversations.map((conversation) => (
              <div
                key={conversation.id}
                className={`thread-item ${active?.id === conversation.id ? 'active' : ''}`}
                onClick={() => void openConversation(conversation)}
              >
                <strong>
                  {peerLabel(currentUser.role, conversation)}
                  <span className="supply-id">{conversation.connectionId}</span>
                  {conversation.unreadCount > 0 && (
                    <span className="thread-unread">{conversation.unreadCount}</span>
                  )}
                </strong>
                <p className="hint">{conversation.categories.join('、')}</p>
                <p className="thread-preview">{previewText(conversation)}</p>
              </div>
            ))}
          </aside>
          <section className="card chat-panel">
            {active ? (
              <>
                <h2>
                  与 {peerLabel(currentUser.role, active)} 的会话
                  <span className="supply-id">
                    意向单 {active.connectionId} · {active.categories.join('、')}
                  </span>
                </h2>
                <div className="chat-messages">
                  {messages.length === 0 && <p className="hint">还没有消息，打个招呼吧。</p>}
                  {messages.map((message) => (
                    <div
                      key={message.id}
                      className={`chat-bubble-row ${message.senderId === currentUser.id ? 'mine' : ''}`}
                    >
                      <div className="chat-bubble">
                        <span className="chat-sender">{message.senderId}</span>
                        <p>{message.text}</p>
                        <span className="chat-time">{formatClock(message.at)}</span>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="chat-input-row">
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && void send()}
                    placeholder="输入消息，回车发送"
                  />
                  <button className="primary-btn" onClick={() => void send()} disabled={!draft.trim()}>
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
