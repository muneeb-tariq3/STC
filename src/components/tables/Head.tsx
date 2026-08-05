import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface HeadProps extends HTMLAttributes<HTMLTableSectionElement> {
  readonly children: ReactNode
}

export function Head({ children, className, ...rest }: HeadProps) {
  return (
    <thead
      className={cn('border-b border-outline-variant/40 bg-surface-container/60', className)}
      {...rest}
    >
      <tr>{children}</tr>
    </thead>
  )
}
