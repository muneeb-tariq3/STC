import { useState } from 'react'

import { Modal } from '@/components/dialogs/Modal'
import { Button } from '@/components/buttons/Button'
import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

type DialogTone = 'danger' | 'warning' | 'primary'

interface ConfirmationDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: () => void | Promise<void>
  readonly title: string
  readonly message?: string
  readonly confirmLabel?: string
  readonly cancelLabel?: string
  readonly tone?: DialogTone
}

const DIALOG_ICONS: Record<DialogTone, { name: string; chip: string }> = {
  danger: { name: 'delete', chip: 'bg-error/10 text-error' },
  warning: { name: 'warning', chip: 'bg-warning/15 text-warning-ink' },
  primary: { name: 'help', chip: 'bg-primary/10 text-primary' },
}

export function ConfirmationDialog({
  open,
  onClose,
  onConfirm,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  tone = 'primary',
}: ConfirmationDialogProps) {
  const [pending, setPending] = useState(false)
  const meta = DIALOG_ICONS[tone]

  const handleConfirm = async () => {
    setPending(true)
    try {
      await onConfirm()
      onClose()
    } finally {
      setPending(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} size="sm" hideClose>
      <div className="flex items-start gap-sm">
        <span
          className={cn(
            'flex h-10 w-10 shrink-0 items-center justify-center rounded-full',
            meta.chip,
          )}
        >
          <Icon name={meta.name} size="md" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-body font-semibold text-on-surface">{title}</h2>
          {message !== undefined && (
            <p className="mt-xs text-body-sm text-on-surface-variant">{message}</p>
          )}
        </div>
      </div>
      <div className="mt-lg flex justify-end gap-sm">
        <Button variant="ghost" onClick={onClose} disabled={pending}>
          {cancelLabel}
        </Button>
        <Button
          variant={tone === 'danger' ? 'danger' : tone === 'warning' ? 'warning' : 'primary'}
          onClick={() => void handleConfirm()}
          loading={pending}
        >
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  )
}
