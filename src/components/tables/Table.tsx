import { memo } from 'react'
import type { TableHTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface TableProps extends TableHTMLAttributes<HTMLTableElement> {
  readonly children: ReactNode
}

export const Table = memo(function Table({ children, className, ...rest }: TableProps) {
  return (
    <div className="overflow-x-auto">
      <table className={cn('w-full border-collapse text-left', className)} {...rest}>
        {children}
      </table>
    </div>
  )
})
