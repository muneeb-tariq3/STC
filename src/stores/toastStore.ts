import { create } from 'zustand'

export type ToastTone = 'info' | 'success' | 'warning' | 'error'

export interface ToastItem {
  readonly id: number
  readonly title: string
  readonly description?: string
  readonly tone: ToastTone
}

interface ToastState {
  readonly toasts: ToastItem[]
  readonly push: (toast: Omit<ToastItem, 'id'>) => void
  readonly dismiss: (id: number) => void
}

let nextToastId = 1

export const useToastStore = create<ToastState>()((set) => ({
  toasts: [],
  push: (toast) =>
    set((state) => ({
      toasts: [...state.toasts, { ...toast, id: nextToastId++ }],
    })),
  dismiss: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((toast) => toast.id !== id),
    })),
}))

export function toastInfo(title: string, description?: string) {
  useToastStore.getState().push({ title, description, tone: 'info' })
}

export function toastSuccess(title: string, description?: string) {
  useToastStore.getState().push({ title, description, tone: 'success' })
}

export function toastWarning(title: string, description?: string) {
  useToastStore.getState().push({ title, description, tone: 'warning' })
}

export function toastError(title: string, description?: string) {
  useToastStore.getState().push({ title, description, tone: 'error' })
}
