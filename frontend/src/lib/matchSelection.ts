import type { MatchResult } from '../types'

export interface Selection {
  ids: string[]
  skipped: string[]
  manual: boolean
}

export function recommended(result: MatchResult): Selection {
  return { ids: [...result.recommendedGroup], skipped: [], manual: false }
}

export function eligibleIds(result: MatchResult): Set<string> {
  return new Set(Object.values(result.matches_by_category).flat()
    .filter(item => !item.excluded).map(item => item.supply.id))
}

export function reconcile(previous: Selection, result: MatchResult): Selection {
  if (!previous.manual) return recommended(result)
  const eligible = eligibleIds(result)
  return {
    ids: previous.ids.filter(id => eligible.has(id)),
    skipped: previous.skipped.filter(category => Object.prototype.hasOwnProperty.call(result.matches_by_category, category)),
    manual: true,
  }
}

export function changeOffer(selection: Selection, category: string, id: string): Selection {
  return {
    ids: selection.ids.includes(id) ? selection.ids.filter(item => item !== id) : [...selection.ids, id],
    skipped: selection.skipped.filter(item => item !== category),
    manual: true,
  }
}

export function changeSkip(selection: Selection, category: string, categoryIds: string[]): Selection {
  return {
    ids: selection.ids.filter(id => !categoryIds.includes(id)),
    skipped: selection.skipped.includes(category)
      ? selection.skipped.filter(item => item !== category) : [...selection.skipped, category],
    manual: true,
  }
}
