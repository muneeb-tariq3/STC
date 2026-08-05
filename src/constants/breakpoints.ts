import type { ThemeMode } from '@/types/theme'

export type ViewportId = 'small' | 'medium' | 'large' | 'fullhd'

export interface Viewport {
  readonly id: ViewportId
  readonly width: number
  readonly height: number
}

export const DESKTOP_VIEWPORTS: readonly Viewport[] = [
  { id: 'small', width: 1366, height: 768 },
  { id: 'medium', width: 1600, height: 900 },
  { id: 'large', width: 1920, height: 1080 },
  { id: 'fullhd', width: 2560, height: 1440 },
]

export const MIN_WINDOW_WIDTH = 1024
export const MIN_WINDOW_HEIGHT = 700

export const TARGET_THEME_MODE: ThemeMode = 'light'
