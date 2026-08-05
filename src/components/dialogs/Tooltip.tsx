import { useId } from 'react'
import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

type TooltipSide = 'top' | 'bottom' | 'left' | 'right'

interface TooltipProps {
  readonly label: string
  readonly children: ReactNode
  readonly side?: TooltipSide
  readonly className?: string
}

const TOOLTIP_ANCHOR: Record<TooltipSide, string> = {
  top: 'bottom-full left-1/2 mb-sm -translate-x-1/2',
  bottom: 'top-full left-1/2 mt-sm -translate-x-1/2',
  left: 'right-full top-1/2 mr-sm -translate-y-1/2',
  right: 'left-full top-1/2 ml-sm -translate-y-1/2',
}

export function Tooltip({ label, children, side = 'top', className }: TooltipProps) {
  const tooltipId = useId()

  return (
    <div className={cn('group relative inline-block', className)}>
      <div aria-describedby={tooltipId} tabIndex={0} className="inline-flex">
        {children}
      </div>
      <span
        id={tooltipId}
        role="tooltip"
        className={cn(
          'pointer-events-none absolute z-50 w-max max-w-56 rounded-md bg-inverse-surface px-sm py-xs text-caption text-inverse-on-surface opacity-0 shadow-3 transition-opacity duration-150 group-focus-within:opacity-100 group-hover:opacity-100',
          TOOLTIP_ANCHOR[side],
        )}
      >
        {label}
      </span>
    </div>
  )
}
