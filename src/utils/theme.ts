import { getSystemTheme } from '@/utils/window'
import type { ThemeMode } from '@/types/theme'

const THEME_ATTRIBUTE = 'data-theme'

export function resolveTheme(mode: ThemeMode): 'light' | 'dark' {
  return mode === 'system' ? getSystemTheme() : mode
}

export function applyTheme(mode: ThemeMode): void {
  const root = document.documentElement
  const resolved = resolveTheme(mode)
  root.setAttribute(THEME_ATTRIBUTE, resolved)
  root.style.colorScheme = resolved
}
