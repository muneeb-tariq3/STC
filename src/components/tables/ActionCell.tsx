import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ActionCellProps extends HTMLAttributes<HTMLTableCellElement> {
  readonly children: ReactNode
}

export function ActionCell({ children, className, ...rest }: ActionCellProps) {
  return (
    <td
      className={cn('px-md py-sm text-right', className)}
      onClick={(event) => event.stopPropagation()}
      {...rest}
    >
      <div className="inline-flex items-center gap-xs">{children}</div>
    </td>
  )
}
