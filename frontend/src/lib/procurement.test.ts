import { assert, describe, it } from 'vitest'
import { changeOffer, changeSkip, reconcile, recommended } from './matchSelection'
import { mergeMessages } from './conversation'
import type { MatchItem, MatchResult, Message } from '../types'

function offer(id: string, category: string, excluded = false): MatchItem {
  return {
    supply: { id, category, specs: '', supplierId: id, price: 150, origin: '', stock: 100, moq: 1, leadTime: 3 },
    excluded, score: 1, dimensions: { cost: 1, profit: 1, efficiency: 1, compatibility: 1 }, reasons: [],
  }
}

const initial: MatchResult = {
  matches_by_category: { CPU: [offer('A', 'CPU'), offer('B', 'CPU')], 内存: [offer('M', '内存')] },
  recommendedGroup: ['A', 'M'],
}
const refreshed: MatchResult = {
  matches_by_category: { CPU: [offer('C', 'CPU'), offer('B', 'CPU'), offer('A', 'CPU', true)], 内存: [offer('M', '内存')] },
  recommendedGroup: ['C', 'M'],
}

describe('采购选择', () => {
  it('无人改选时自动跟随新推荐', () => {
    assert.deepEqual(reconcile(recommended(initial), refreshed), recommended(refreshed))
  })
  it('保留有效的人工选择和跳过项，剔除失效供给', () => {
    const both = changeOffer(recommended(initial), 'CPU', 'B')
    const skipped = changeSkip(both, '内存', ['M'])
    assert.deepEqual(reconcile(skipped, refreshed), { ids: ['B'], skipped: ['内存'], manual: true })
  })
  it('跳过清除整类选择，重新选择恢复该类', () => {
    const skipped = changeSkip(changeOffer(recommended(initial), 'CPU', 'B'), 'CPU', ['A', 'B'])
    assert.deepEqual(skipped.ids, ['M'])
    assert.deepEqual(changeOffer(skipped, 'CPU', 'B'), { ids: ['M', 'B'], skipped: [], manual: true })
  })
  it('保留用户的空选；恢复推荐或进入新需求只使用当前候选', () => {
    assert.deepEqual(reconcile({ ids: [], skipped: ['旧品类'], manual: true }, refreshed).ids, [])
    assert.deepEqual(recommended(refreshed), { ids: ['C', 'M'], skipped: [], manual: false })
  })
})

function message(seq: number): Message {
  return { id: 'm' + seq, conversationId: 'c', seq, senderId: 'a', text: String(seq), at: null }
}

describe('消息同步', () => {
  it('发送回执先到时，轮询仍补齐较早的消息并按序展示', () => {
    assert.deepEqual(mergeMessages([message(3)], [message(1), message(2), message(3)]).map(m => m.seq), [1, 2, 3])
  })
  it('重复轮询和迟到的发送回执不会产生第二条气泡', () => {
    assert.deepEqual(mergeMessages([message(1), message(2)], [message(2)]), [message(1), message(2)])
  })
})
