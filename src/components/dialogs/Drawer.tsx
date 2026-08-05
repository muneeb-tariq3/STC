import type { ReactNode } from 'react'
import { motion } from 'framer-motion'

import { DialogShell } from '@/components/dialogs/DialogShell'
import { cn } from '@/utils/classNames'

type DrawerSide = 'left' | 'right'

interface DrawerProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly side?: DrawerSide
  readonly width?: string
  readonly title?: string
  readonly children: ReactNode
  readonly footer?: ReactNode
  readonly className?: string
}

const DRAWER_SLIDE: Record<DrawerSide, Record<'hidden' | 'shown' | 'align', string>> = {
  left: { hidden: '-translate-x-full', shown: 'translate-x-0', align: 'justify-start' },
  right: { hidden: 'translate-x-full', shown: 'translate-x-0', align: 'justify-end' },
}

export function Drawer({
  open,
  onClose,
  side = 'right',
  width = 'w-96',
  title,
  children,
  footer,
  className,
}: DrawerProps) {
  return (
    <DialogShell
      open={open}
      onClose={onClose}
      label={title}
      className={cn(DRAWER_SLIDE[side].align, 'p-0 backdrop-blur-sm')}
    >
      <motion.div
        initial={{ opacity: 0, x: side === 'right' ? 24 : -24 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.2, ease: 'easeInOut' }}
        className={cn('flex h-full flex-col bg-background shadow-3', width, className)}
        data-autofocus
      >
        {title !== undefined && (
          <div className="border-b border-outline-variant/40 px-lg py-md">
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
