import { assert, describe, it } from 'vitest'
import { changeOffer, changeSkip, reconcile, recommended } from './matchSelection'
import { allocate, changedQuotes, savingsOptions, splitIssues } from './quotes'
import { comparisonLabel, curatedReference, mentionsBoth, referenceQuery } from './quoteReference'
import { draftKey } from './demandDraft'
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

describe('拆单和比价', () => {
  const a = offer('A', 'CPU'), b = offer('B', 'CPU')
  a.supply.price = 320
  a.supply.leadTime = 12
  b.supply.price = 480
  b.supply.leadTime = 10
  const result = { matches_by_category: { CPU: [a, b] }, recommendedGroup: ['A'] }
  it('新增供应商均分数量，刷新时保留手动分配', () => {
    assert.deepEqual(allocate(result, ['A', 'B'], 101, { A: 101 }, true), { A: 51, B: 50 })
    assert.deepEqual(allocate(result, ['A', 'B'], 100, { A: 60, B: 40 }), { A: 60, B: 40 })
    assert.deepEqual(splitIssues(result, { A: 60, B: 40 }, 100), [])
    assert.ok(splitIssues(result, { A: 60, B: 39 }, 100).length)
    assert.ok(splitIssues(result, { A: 101 }, 101).length)
  })
  it('按转移件数计算价差、交期和合并后的可供数量', () => {
    const alt = savingsOptions(result, { B: 100 })[0]
    assert.deepEqual([alt.saving, alt.delay], [16000, 2])
    assert.equal(savingsOptions(result, { A: 60, B: 40 })[0].saving, 6400)
    assert.deepEqual(savingsOptions(result, { A: 61, B: 40 }), [])
    assert.deepEqual(savingsOptions(result, { A: 100 }), [])
  })
  it('按报价编号比较变价、交期、规格不符及新上架', () => {
    const after = { ...result, matches_by_category: { CPU: [
      { ...a, supply: { ...a.supply, price: 300, leadTime: 11 } }, { ...b, excluded: true }, offer('C', 'CPU'),
    ] } }
    const lines = changedQuotes(result, after).join('\n')
    for (const expected of ['320', '300', '12 → 11', 'B 已不符合规格', 'C 新增可选']) assert.ok(lines.includes(expected))
    assert.deepEqual(changedQuotes(result, result), [])
  })
  it('同账号不同需求及其他账号的草稿独立', () => {
    assert.equal(new Set([draftKey('jia', null), draftKey('jia', 'new'), draftKey('yi', null)]).size, 3)
  })
})

describe('知乎选型参考', () => {
  const a = { ...offer('A', 'CPU').supply, specs: 'i7-13700 LGA1700' }
  const b = { ...offer('B', 'CPU').supply, specs: 'i9-13900 LGA1700' }
  it('区分不同型号、相同型号和缺少型号的规格', () => {
    assert.equal(comparisonLabel(a, b), '不同型号替代')
    assert.equal(comparisonLabel(a, { ...a, specs: 'I7-13700  LGA1700' }), '同型号比价')
    assert.equal(comparisonLabel({ ...a, specs: 'DDR5 32G' }, { ...b, specs: 'DDR5 32G' }), '报价规格一致')
  })
  it('区分原型号与带 K 后缀的相关资料，按用途生成检索词', () => {
    assert.ok(mentionsBoth('i7-13700 和 i9-13900', a, b))
    assert.ok(!mentionsBoth('i7-13700K 和 i9-13900K', a, b))
    assert.ok(curatedReference(b, a))
    assert.equal(curatedReference(a, a), null)
    assert.equal(referenceQuery(a, b, '  视频剪辑 '), 'CPU i7-13700 LGA1700 i9-13900 LGA1700 视频剪辑')
  })
})
