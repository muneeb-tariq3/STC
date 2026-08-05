import type { ReactNode } from 'react'

import { Modal } from '@/components/dialogs/Modal'
import { Button } from '@/components/buttons/Button'
import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface AlertDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly title: string
  readonly message?: string
  readonly icon?: string
  readonly confirmLabel?: string
  readonly children?: ReactNode
}

export function AlertDialog({
  open,
  onClose,
  title,
  message,
  icon = 'info',
  confirmLabel = 'OK',
  children,
}: AlertDialogProps) {
  return (
    <Modal open={open} onClose={onClose} size="sm" hideClose>
      <div className="flex items-start gap-sm">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
          <Icon name={icon} size="md" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-body font-semibold text-on-surface">{title}</h2>
          {message !== undefined && (
            <p className="mt-xs text-body-sm text-on-surface-variant">{message}</p>
          )}
          {children}
        </div>
      </div>
      <div className={cn('mt-lg flex justify-end')}>
        <Button onClick={onClose} autoFocus>
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  )
}
