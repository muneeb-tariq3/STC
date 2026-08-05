const isBrowser = (): boolean =>
  typeof window !== 'undefined' && typeof window.document !== 'undefined'

export function isDesktop(): boolean {
  return isBrowser() && (window.matchMedia('(pointer: fine)').matches || window.innerWidth >= 1024)
}

export function isTauri(): boolean {
  return isBrowser() && '__TAURI_INTERNALS__' in window
}

export function getWindowSize(): { width: number; height: number } {
  return isBrowser()
    ? { width: window.innerWidth, height: window.innerHeight }
    : { width: 0, height: 0 }
}

export function prefersReducedMotion(): boolean {
  return isBrowser() && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

export function getSystemTheme(): 'light' | 'dark' {
  if (!isBrowser()) return 'light'
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}
