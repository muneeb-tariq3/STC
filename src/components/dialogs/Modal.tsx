import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

import { Icon } from '@/components/icons/Icon'
import { DialogShell } from '@/components/dialogs/DialogShell'
import { cn } from '@/utils/classNames'

type ModalSize = 'sm' | 'md' | 'lg'

interface ModalProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly title?: string
  readonly description?: string
  readonly size?: ModalSize
  readonly hideClose?: boolean
  readonly children: ReactNode
  readonly footer?: ReactNode
  readonly className?: string
}

const MODAL_SIZES: Record<ModalSize, string> = {
  sm: 'max-w-md',
  md: 'max-w-lg',
  lg: 'max-w-2xl',
}

export function Modal({
  open,
  onClose,
  title,
  description,
  size = 'md',
  hideClose = false,
  children,
  footer,
  className,
}: ModalProps) {
  return (
    <DialogShell open={open} onClose={onClose} label={title}>
      <motion.div
        initial={{ opacity: 0, y: 16, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.16, ease: 'easeInOut' }}
        className={cn(MODAL_SIZES[size], className)}
        data-autofocus
      >
        <div className="flex items-start justify-between gap-sm border-b border-outline-variant/40 px-lg pt-lg pb-md">
          <div>
            {title !== undefined && (
              <h2 className="text-body font-semibold text-on-surface">{title}</h2>
            )}
            {description !== undefined && (
              <p className="mt-[2px] text-body-sm text-on-surface-variant">{description}</p>
            )}
          </div>
          {!hideClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              className="rounded-lg p-sm text-on-surface-variant transition-colors duration-150 hover:bg-surface-container-high hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              <Icon name="close" size="md" aria-hidden="true" />
            </button>
          )}
        </div>
        <div className="px-lg py-md">{children}</div>
        {footer !== undefined && (
          <div className="flex items-center justify-end gap-sm border-t border-outline-variant/40 px-lg py-md">
            {footer}
          </div>
        )}
      </motion.div>
    </DialogShell>
  )
}
