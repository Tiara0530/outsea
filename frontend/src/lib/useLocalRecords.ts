import { useEffect, useState } from 'react'

// Each decision has its own storage entry so edits in separate tabs do not overwrite one another.
export function useLocalRecords<T>(scope: string, accepts: (value: unknown) => value is T) {
  const prefix = scope + ':'
  function read() {
    const records: Record<string, T> = {}
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (!key?.startsWith(prefix)) continue
        try {
          const value = JSON.parse(localStorage.getItem(key) ?? 'null')
          if (accepts(value)) records[key.slice(prefix.length)] = value
        } catch { /* Skip a damaged entry and keep the remaining records. */ }
      }
    } catch { /* The rest of the matching page also works without browser storage. */ }
    return records
  }
  const [records, setRecords] = useState(read)
  const [error, setError] = useState('')
  useEffect(() => {
    function sync(e: StorageEvent) {
      if (e.key === null || e.key.startsWith(prefix)) setRecords(read())
    }
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [prefix, accepts])
  function write(id: string, value: T | null) {
    try {
      if (value === null) localStorage.removeItem(prefix + id)
      else localStorage.setItem(prefix + id, JSON.stringify(value))
      setRecords(prev => {
        const next = { ...prev }
        if (value === null) delete next[id]
        else next[id] = value
        return next
      })
      setError('')
      return true
    } catch {
      setError('未能写入本机浏览器，请检查存储空间或权限后重试。')
      return false
    }
  }
  return { records, write, error }
}
