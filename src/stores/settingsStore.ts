import { create } from 'zustand'

interface SettingsState {
  readonly locale: string
  readonly reducedMotion: boolean
  setLocale: (locale: string) => void
  setReducedMotion: (reducedMotion: boolean) => void
}

export const useSettingsStore = create<SettingsState>()((set) => ({
  locale: 'en-US',
  reducedMotion: false,
  setLocale: (locale) => set({ locale }),
  setReducedMotion: (reducedMotion) => set({ reducedMotion }),
}))
