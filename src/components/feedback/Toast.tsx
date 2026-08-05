import { useEffect, useRef } from 'react'

import { IconButton } from '@/components/buttons/IconButton'
import { useToastStore } from '@/stores/toastStore'
import type { ToastItem, ToastTone } from '@/stores/toastStore'
import { iconGlyph } from '@/constants/icons'
import { cn } from '@/utils/classNames'

const TOAST_TONES: Record<ToastTone, { icon: string; chip: string }> = {
  info: { icon: 'info', chip: 'bg-primary/10 text-primary' },
  success: { icon: 'check_circle', chip: 'bg-success/10 text-success-deep' },
  warning: { icon: 'warning', chip: 'bg-warning/15 text-warning-ink' },
  error: { icon: 'error', chip: 'bg-error/10 text-error' },
}

function ToastItemView({ toast }: { readonly toast: ToastItem }) {
  const dismiss = useToastStore((state) => state.dismiss)
  const tone = TOAST_TONES[toast.tone]
  const dismissRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    dismissRef.current?.focus()
    const timer = window.setTimeout(() => dismiss(toast.id), 5000)
    return () => window.clearTimeout(timer)
  }, [toast.id, dismiss])

  return (
    <div
      role="status"
      className="pointer-events-auto flex w-80 items-start gap-sm rounded-lg border border-card-border bg-surface-container-low p-md shadow-3"
    >
      <span
        className={cn('flex h-8 w-8 shrink-0 items-center justify-center rounded-lg', tone.chip)}
      >
        <span className="material-symbols-outlined text-lg" aria-hidden="true">
          {iconGlyph(tone.icon)}
        </span>
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-body-sm font-medium text-on-surface">{toast.title}</p>
        {toast.description !== undefined && (
          <p className="mt-[2px] text-caption text-on-surface-variant">{toast.description}</p>
        )}
      </div>
      <IconButton
        name="close"
        size="sm"
        label="Dismiss"
        ref={dismissRef}
        onClick={() => dismiss(toast.id)}
      />
    </div>
  )
}

export function ToastProvider({ className }: { readonly className?: string }) {
  const toasts = useToastStore((state) => state.toasts)

  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className={cn(
        'pointer-events-none fixed top-md right-md z-[100] flex flex-col gap-sm',
        className,
      )}
    >
      {toasts.map((toast) => (
        <ToastItemView key={toast.id} toast={toast} />
      ))}
    </div>
  )
}
