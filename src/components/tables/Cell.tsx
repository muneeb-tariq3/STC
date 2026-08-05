import type { HTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

interface CellProps extends HTMLAttributes<HTMLTableCellElement> {
  readonly align?: 'left' | 'center' | 'right'
}

export function Cell({ align = 'left', className, children, ...rest }: CellProps) {
  return (
    <td
      className={cn(
        'px-md py-sm text-body-sm text-on-surface',
        align === 'center' && 'text-center',
        align === 'right' && 'text-right',
        className,
      )}
      {...rest}
    >
      {children}
    </td>
  )
}
