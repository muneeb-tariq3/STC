const storageAvailable = (): boolean =>
  typeof window !== 'undefined' && typeof window.localStorage !== 'undefined'

export function storageGet<T>(key: string, fallback: T | null = null): T | null {
  if (!storageAvailable()) return fallback
  try {
    const raw = window.localStorage.getItem(key)
    if (raw === null) return fallback
    return JSON.parse(raw) as T
  } catch {
    return fallback
  }
}

export function storageSet<T>(key: string, value: T): void {
  if (!storageAvailable()) return
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    return
  }
}

export function storageRemove(key: string): void {
  if (!storageAvailable()) return
  try {
    window.localStorage.removeItem(key)
  } catch {
    return
  }
}

export function storageClear(): void {
  if (!storageAvailable()) return
  try {
    window.localStorage.clear()
  } catch {
    return
  }
}
