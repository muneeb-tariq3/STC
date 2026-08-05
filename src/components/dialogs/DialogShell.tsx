import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { cn } from '@/utils/classNames'

interface DialogShellProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly label?: string
  readonly className?: string
  readonly children: ReactNode
}

export function DialogShell({ open, onClose, label, className, children }: DialogShellProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  const lastFocusedRef = useRef<HTMLElement | null>(null)

  useEffect(() => {
    if (!open) return

    lastFocusedRef.current = document.activeElement as HTMLElement | null
    document.body.style.overflow = 'hidden'

    const panel = panelRef.current
    const previousFocusWithin = panel?.querySelector<HTMLElement>('[data-autofocus]')
    ;(previousFocusWithin ?? panel)?.focus()

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
      }
    }

    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = ''
      document.removeEventListener('keydown', onKeyDown)
      lastFocusedRef.current?.focus()
      lastFocusedRef.current = null
    }
  }, [open, onClose])

  if (!open) return null

  return createPortal(
    <div
      className={cn(
        'fixed inset-0 z-50 flex items-center justify-center bg-inverse-surface/40 p-md backdrop-blur-sm',
        className,
      )}
      role="presentation"
    >
      <div className="absolute inset-0" aria-hidden="true" onClick={onClose} />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={label}
        tabIndex={-1}
        className="relative max-h-[calc(100vh-32px)] w-full overflow-y-auto rounded-xl bg-background shadow-3 outline-none"
      >
        {children}
      </div>
    </div>,
    document.body,
  )
}
