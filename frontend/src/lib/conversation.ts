import type { Conversation, Message, ThreadRef } from '../types'
import { partyName } from '../mock/data'

export function findConversation(
  conversations: Conversation[],
  ref: ThreadRef | null,
): Conversation | null {
  if (!ref) return null
  return (
    conversations.find(
      (item) =>
        item.connectionId === ref.connectionId && item.supplierId === ref.supplierId,
    ) || null
  )
}

export function peerLabel(role: string, conversation: Conversation): string {
  return role === 'buyer'
    ? `供应商 ${partyName(conversation.supplierId)}`
    : `需求方 ${partyName(conversation.buyerId)}`
}

export function totalUnread(conversations: Conversation[]): number {
  return conversations.reduce((sum, item) => sum + (item.unreadCount || 0), 0)
}

export function previewText(conversation: Conversation): string {
  return conversation.lastMessage?.text || '暂无消息，点击开始沟通'
}

export function mergeMessages(existing: Message[], incoming: Message[]): Message[] {
  const byId = new Map(existing.map(message => [message.id, message]))
  for (const message of incoming) byId.set(message.id, message)
  return [...byId.values()].sort((a, b) => a.seq - b.seq)
}
