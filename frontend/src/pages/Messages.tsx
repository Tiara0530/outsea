import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { findConversation, mergeMessages, peerLabel, previewText, totalUnread } from '../lib/conversation'
import { formatClock } from '../lib/format'
import type { Conversation, Message, ThreadRef, User } from '../types'

interface Props {
  currentUser: User
  focus: ThreadRef | null
  onBack: () => void
}

type Composer = { draft: string; sending: boolean; error: string }
const empty: Composer = { draft: '', sending: false, error: '' }

interface PanelProps {
  conversation: Conversation
  user: User
  composer: Composer
  changeDraft: (draft: string) => void
  send: () => Promise<Message | undefined>
}

function ThreadPanel({ conversation, user, composer, changeDraft, send }: PanelProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const bottom = useRef<HTMLDivElement>(null)
  const followNewest = useRef(true)

  useEffect(() => {
    let active = true
    let cursor = 0
    let readPending = false
    let timer: ReturnType<typeof setTimeout>
    async function pull() {
      try {
        let more: boolean
        do {
          const page = await api.listMessages(conversation.id, cursor, 50)
          if (!active) return
          more = page.messages.length === 50 && page.nextAfter > cursor
          if (page.messages.length) {
            setMessages(previous => mergeMessages(previous, page.messages))
            readPending = true
          }
          cursor = page.nextAfter
        } while (more)
        if (readPending) {
          await api.markRead(conversation.id, cursor)
          readPending = false
        }
        if (active) setError('')
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : '消息加载失败')
      } finally {
        if (active) {
          setLoading(false)
          timer = setTimeout(pull, 3000)
        }
      }
    }
    void pull()
    return () => { active = false; clearTimeout(timer) }
  }, [conversation.id])

  useEffect(() => {
    const list = bottom.current
    if (list && followNewest.current) list.scrollTop = list.scrollHeight
  }, [messages])

  async function submit() {
    const sent = await send()
    if (sent) {
      followNewest.current = true
      setMessages(previous => mergeMessages(previous, [sent]))
    }
  }

  return <section className="card chat-panel">
    <h2>与{peerLabel(user.role, conversation)}的会话 <span className="supply-id">{conversation.connectionId}</span></h2>
    {error && <p className="error-bar" role="status">{error}，正在重试。</p>}
    <div className="chat-messages" ref={bottom} role="log" aria-label="聊天记录"
      onScroll={e => { const el = e.currentTarget; followNewest.current = el.scrollHeight - el.scrollTop - el.clientHeight < 56 }}>
      {!messages.length && <p className="hint">{loading ? '正在加载消息…' : '还没有消息，打个招呼吧。'}</p>}
      {messages.map(m => <div key={m.id} className={m.senderId === user.id ? 'chat-bubble-row mine' : 'chat-bubble-row'}>
        <div className="chat-bubble"><span className="chat-sender">{m.senderId}</span>
          <p>{m.text}</p><time className="chat-time">{formatClock(m.at)}</time></div>
      </div>)}
    </div>
    {composer.error && <p className="error-bar" role="alert">{composer.error}</p>}
    <form className="chat-input-row" onSubmit={e => { e.preventDefault(); void submit() }}>
      <input aria-label="消息内容" placeholder="输入消息，回车发送" value={composer.draft} maxLength={2000}
        onKeyDown={e => { if (e.key === 'Enter' && e.nativeEvent.isComposing) e.preventDefault() }}
        onChange={e => changeDraft(e.target.value)} readOnly={composer.sending} />
      <button type="submit" className="primary-btn" disabled={composer.sending || !composer.draft.trim()}>{composer.sending ? '发送中…' : '发送'}</button>
    </form>
  </section>
}

export default function Messages({ currentUser, focus, onBack }: Props) {
  const [list, setList] = useState<Conversation[]>([])
  const [chosen, setChosen] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [composers, setComposers] = useState<Record<string, Composer>>({})
  const inFlight = useRef(new Set<string>())

  useEffect(() => {
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function refresh() {
      try {
        const data = await api.listConversations()
        if (!active) return
        setList(data)
        setChosen(previous => data.some(c => c.id === previous) ? previous : (findConversation(data, focus) || data[0])?.id ?? null)
        setError('')
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : '会话加载失败')
      } finally {
        if (active) {
          setLoading(false)
          timer = setTimeout(refresh, 5000)
        }
      }
    }
    void refresh()
    return () => { active = false; clearTimeout(timer) }
  }, [focus])

  function updateComposer(id: string, patch: Partial<Composer>) {
    setComposers(previous => ({ ...previous, [id]: { ...empty, ...previous[id], ...patch } }))
  }

  async function send(id: string) {
    const text = composers[id]?.draft.trim()
    if (!text || inFlight.current.has(id)) return
    inFlight.current.add(id)
    updateComposer(id, { sending: true, error: '' })
    try {
      const sent = await api.sendMessage(id, text)
      updateComposer(id, { draft: '', sending: false })
      return sent
    } catch (err) {
      updateComposer(id, { sending: false, error: err instanceof Error ? err.message : '发送失败，请重试' })
    } finally {
      inFlight.current.delete(id)
    }
  }

  const active = list.find(c => c.id === chosen)
  const unread = totalUnread(list)
  return <div className="page">
    <header className="match-summary card"><h2>私信沟通 {unread > 0 && <span className="badge recommend">未读 {unread}</span>}</h2>
      <button className="secondary-btn" onClick={onBack}>返回</button></header>
    {error && <p className="error-bar" role="status">{error}，正在重试。</p>}
    {!active ? <div className="card empty-state">{loading ? '正在加载会话…' : '建立意向单后，可在这里联系对方。'}</div> :
      <div className="chat-layout">
        <aside className="thread-list" aria-label="会话列表">{list.map(c =>
          <button type="button" key={c.id} aria-pressed={active.id === c.id} onClick={() => setChosen(c.id)}
            className={active.id === c.id ? 'thread-item active' : 'thread-item'}>
            <strong>{peerLabel(currentUser.role, c)} <small>{c.connectionId}</small></strong>
            {c.unreadCount > 0 && <span className="thread-unread">{c.unreadCount}</span>}
            <span className="thread-preview">{c.categories.join('、')} · {previewText(c)}</span>
          </button>)}</aside>
        <ThreadPanel key={active.id} conversation={active} user={currentUser} composer={composers[active.id] ?? empty}
          changeDraft={draft => updateComposer(active.id, { draft })} send={() => send(active.id)} />
      </div>}
  </div>
}
