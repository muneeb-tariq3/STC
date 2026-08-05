import { themeModes } from '@/types/theme'
import type { ThemeMode } from '@/types/theme'

export const THEME_MODES: readonly ThemeMode[] = themeModes

export const TRANSITION_DURATION_MS = 150

export const MOTION = {
  duration: TRANSITION_DURATION_MS,
  ease: 'easeInOut',
} as const
