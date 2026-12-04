import { describe, expect, it } from 'vitest'
import { findConversation, peerLabel, previewText, totalUnread } from './conversation'
import type { Conversation } from '../types'

function conversation(overrides: Partial<Conversation> = {}): Conversation {
  return {
    id: 'CV1',
    connectionId: 'C1',
    demandId: 'D001',
    buyerId: 'jia',
    supplierId: 'a',
    categories: ['主板'],
    unreadCount: 0,
    lastMessage: null,
    updatedAt: '2026-11-29T02:15:00Z',
    ...overrides,
  }
}

const list: Conversation[] = [
  conversation(),
  conversation({ id: 'CV2', connectionId: 'C1', supplierId: 'b', categories: ['显卡'], unreadCount: 2 }),
]

describe('findConversation', () => {
  it('matches connection and supplier', () => {
    expect(findConversation(list, { connectionId: 'C1', supplierId: 'b' })?.id).toBe('CV2')
  })

  it('returns null when nothing matches or no ref', () => {
    expect(findConversation(list, { connectionId: 'C1', supplierId: 'z' })).toBeNull()
    expect(findConversation(list, null)).toBeNull()
  })
})

describe('peerLabel', () => {
  it('labels the other side from each role', () => {
    expect(peerLabel('buyer', list[0])).toBe('供应商 深圳华芯源科技')
    expect(peerLabel('supplier', list[0])).toBe('需求方 远航智能科技')
  })
})

describe('totalUnread', () => {
  it('sums unread counts', () => {
    expect(totalUnread(list)).toBe(2)
    expect(totalUnread([])).toBe(0)
  })
})

describe('previewText', () => {
  it('uses the last message text when present', () => {
    const withMessage = conversation({
      lastMessage: {
        id: 'M1',
        conversationId: 'CV1',
        seq: 1,
        senderId: 'a',
        text: '可以提前到 8 天',
        at: '2026-11-29T02:15:00Z',
      },
    })
    expect(previewText(withMessage)).toBe('可以提前到 8 天')
  })

  it('falls back to a placeholder for empty threads', () => {
    expect(previewText(conversation())).toBe('暂无消息，点击开始沟通')
  })
})
