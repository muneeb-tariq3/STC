import { useState } from 'react'
import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

type PopoverSide = 'bottom' | 'top' | 'left' | 'right'

interface PopoverProps {
  readonly trigger: ReactNode
  readonly children: ReactNode
  readonly side?: PopoverSide
  readonly align?: 'start' | 'center' | 'end'
  readonly open?: boolean
  readonly onOpenChange?: (open: boolean) => void
  readonly className?: string
}

const POPOVER_ANCHOR: Record<PopoverSide, Record<'start' | 'center' | 'end', string>> = {
  bottom: {
    start: 'left-0 top-full mt-sm',
    center: 'left-1/2 top-full mt-sm -translate-x-1/2',
    end: 'right-0 top-full mt-sm',
  },
  top: {
    start: 'left-0 bottom-full mb-sm',
    center: 'left-1/2 bottom-full mb-sm -translate-x-1/2',
    end: 'right-0 bottom-full mb-sm',
  },
  left: {
    start: 'right-full top-0 mr-sm',
    center: 'right-full top-1/2 mr-sm -translate-y-1/2',
    end: 'right-full bottom-0 mr-sm',
  },
  right: {
    start: 'left-full top-0 ml-sm',
    center: 'left-full top-1/2 ml-sm -translate-y-1/2',
    end: 'left-full bottom-0 ml-sm',
  },
}

export function Popover({
  trigger,
  children,
  side = 'bottom',
  align = 'start',
  open,
  onOpenChange,
  className,
}: PopoverProps) {
  const [internalOpen, setInternalOpen] = useState(false)
  const isControlled = open !== undefined
  const isOpen = isControlled ? open : internalOpen

  const setOpen = (next: boolean) => {
    if (!isControlled) setInternalOpen(next)
    onOpenChange?.(next)
  }

  return (
    <div className="relative inline-block">
      <div onClick={() => setOpen(!isOpen)} aria-haspopup="dialog" aria-expanded={isOpen}>
        {trigger}
      </div>
      {isOpen && (
        <>
          <div className="fixed inset-0 z-40" aria-hidden="true" onClick={() => setOpen(false)} />
          <div
            role="dialog"
            className={cn(
              'absolute z-50 min-w-40 rounded-lg border border-card-border bg-background p-md shadow-3',
              POPOVER_ANCHOR[side][align],
              className,
            )}
          >
            {children}
          </div>
        </>
      )}
    </div>
  )
}
