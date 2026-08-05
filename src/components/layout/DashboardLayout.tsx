import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface DashboardLayoutProps {
  readonly header?: ReactNode
  readonly children: ReactNode
  readonly className?: string
}

export function DashboardLayout({ header, children, className }: DashboardLayoutProps) {
  return (
    <div className={cn('flex h-full flex-col overflow-hidden', className)}>
      {header !== undefined && <header className="shrink-0 px-xl py-md">{header}</header>}
      <div className="flex-1 overflow-y-auto px-xl pb-lg">{children}</div>
    </div>
  )
}
