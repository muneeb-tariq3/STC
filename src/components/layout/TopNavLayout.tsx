import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface TopNavLayoutProps {
  readonly header: ReactNode
  readonly children: ReactNode
  readonly className?: string
}

export function TopNavLayout({ header, children, className }: TopNavLayoutProps) {
  return (
    <div className={cn('flex h-full flex-col overflow-hidden', className)}>
      <header className="h-14 shrink-0">{header}</header>
      <div className="min-h-0 flex-1">{children}</div>
    </div>
  )
}
