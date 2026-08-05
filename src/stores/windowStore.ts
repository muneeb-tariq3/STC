import { create } from 'zustand'

interface WindowState {
  readonly isMaximized: boolean
  readonly isFocused: boolean
  setMaximized: (maximized: boolean) => void
  setFocused: (focused: boolean) => void
}

export const useWindowStore = create<WindowState>()((set) => ({
  isMaximized: false,
  isFocused: true,
  setMaximized: (maximized) => set({ isMaximized: maximized }),
  setFocused: (focused) => set({ isFocused: focused }),
}))
