import { create } from 'zustand'

interface DialogState {
  readonly open: boolean
  readonly title: string | null
  readonly content: string | null
  openDialog: (title: string, content: string) => void
  closeDialog: () => void
}

export const useDialogStore = create<DialogState>()((set) => ({
  open: false,
  title: null,
  content: null,
  openDialog: (title, content) => set({ open: true, title, content }),
  closeDialog: () => set({ open: false, title: null, content: null }),
}))
