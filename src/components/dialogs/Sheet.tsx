import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

import { DialogShell } from '@/components/dialogs/DialogShell'
import { cn } from '@/utils/classNames'

interface SheetProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly title?: string
  readonly children: ReactNode
  readonly footer?: ReactNode
  readonly maxWidth?: string
  readonly className?: string
}

export function Sheet({
  open,
  onClose,
  title,
  children,
  footer,
  maxWidth = 'max-w-lg',
  className,
}: SheetProps) {
  return (
    <DialogShell open={open} onClose={onClose} label={title} className="items-end p-0">
      <motion.div
        initial={{ opacity: 0, y: 48 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.22, ease: 'easeInOut' }}
        className={cn(
          'flex max-h-[85vh] w-full flex-col rounded-t-xl bg-background shadow-3',
          maxWidth,
          className,
        )}
        data-autofocus
      >
        <div className="flex shrink-0 justify-center pt-sm">
          <span className="h-1 w-10 rounded-full bg-outline-variant" aria-hidden="true" />
        </div>
        {title !== undefined && (
          <div className="px-lg pt-sm pb-md">
            <h2 className="text-body font-semibold text-on-surface">{title}</h2>
          </div>
        )}
        <div className="flex-1 overflow-y-auto px-lg py-md">{children}</div>
        {footer !== undefined && (
          <div className="flex items-center justify-end gap-sm border-t border-outline-variant/40 px-lg py-md">
            {footer}
          </div>
        )}
      </motion.div>
    </DialogShell>
  )
}
