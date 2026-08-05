import { useEffect } from 'react'

import { useSnackbarStore } from '@/stores/snackbarStore'
import type { SnackbarItem } from '@/stores/snackbarStore'
import { iconGlyph } from '@/constants/icons'
import { cn } from '@/utils/classNames'

function SnackbarItemView({ id, message, action, autoHideMs }: SnackbarItem) {
  const close = useSnackbarStore((state) => state.close)

  useEffect(() => {
    const timer = window.setTimeout(() => close(id), autoHideMs ?? 4000)
    return () => window.clearTimeout(timer)
  }, [id, autoHideMs, close])

  return (
    <div
      role="status"
      className="flex items-center gap-md rounded-lg bg-inverse-surface px-md py-sm text-body-sm text-inverse-on-surface shadow-3"
    >
      <span className="flex-1">{message}</span>
      {action !== undefined && (
        <button
          type="button"
          onClick={() => {
            action.onClick()
            close(id)
          }}
          className="text-label font-semibold text-inverse-primary hover:underline"
        >
          {action.label}
        </button>
      )}
      <button
        type="button"
        onClick={() => close(id)}
        aria-label="Dismiss"
        className="rounded p-1 text-inverse-on-surface/70 hover:bg-white/10 hover:text-inverse-on-surface"
      >
        <span className="material-symbols-outlined text-base" aria-hidden="true">
          {iconGlyph('close')}
        </span>
      </button>
    </div>
  )
}

export function SnackbarProvider({ className }: { readonly className?: string }) {
  const queue = useSnackbarStore((state) => state.queue)

  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className={cn(
        'pointer-events-none fixed bottom-md left-1/2 z-[100] flex w-120 max-w-[calc(100vw-32px)] -translate-x-1/2 flex-col gap-sm',
        className,
      )}
    >
      {queue.map((snackbar) => (
        <SnackbarItemView key={snackbar.id} {...snackbar} />
      ))}
    </div>
  )
}
