import { create } from 'zustand'

export interface SnackbarItem {
  readonly id: number
  readonly message: string
  readonly action?: { label: string; onClick: () => void }
  readonly autoHideMs?: number
}

interface SnackbarState {
  readonly queue: SnackbarItem[]
  readonly open: (snackbar: Omit<SnackbarItem, 'id'>) => void
  readonly close: (id: number) => void
}

let nextSnackbarId = 1

export const useSnackbarStore = create<SnackbarState>()((set) => ({
  queue: [],
  open: (snackbar) =>
    set((state) => ({
      queue: [...state.queue, { ...snackbar, id: nextSnackbarId++ }],
    })),
  close: (id) =>
    set((state) => ({
      queue: state.queue.filter((snackbar) => snackbar.id !== id),
    })),
}))

export function showSnackbar(message: string, action?: SnackbarItem['action'], autoHideMs = 4000) {
  useSnackbarStore.getState().open({ message, action, autoHideMs })
}
