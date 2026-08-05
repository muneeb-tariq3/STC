import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface RowProps extends HTMLAttributes<HTMLTableRowElement> {
  readonly children: ReactNode
  readonly hoverable?: boolean
}

export function Row({ children, hoverable = false, className, ...rest }: RowProps) {
  return (
    <tr
      className={cn(
        'border-b border-outline-variant/30',
        hoverable && 'transition-colors duration-150 hover:bg-surface-container-low',
        className,
      )}
      {...rest}
    >
      {children}
    </tr>
  )
}
