import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ListProps extends HTMLAttributes<HTMLUListElement> {
  readonly divided?: boolean
  readonly children: ReactNode
}

export function List({ divided = false, children, className, ...rest }: ListProps) {
  return (
    <ul
      className={cn('flex flex-col', divided && 'divide-y divide-outline-variant/30', className)}
      {...rest}
    >
      {children}
    </ul>
  )
}
