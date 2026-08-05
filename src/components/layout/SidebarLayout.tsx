import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface SidebarLayoutProps {
  readonly sidebar: ReactNode
  readonly children: ReactNode
  readonly sidebarWidth?: string
  readonly className?: string
}

export function SidebarLayout({
  sidebar,
  children,
  sidebarWidth = 'w-[280px]',
  className,
}: SidebarLayoutProps) {
  return (
    <div className={cn('flex h-full w-full overflow-hidden', className)}>
      <aside className={cn('h-full shrink-0', sidebarWidth)}>{sidebar}</aside>
      <main className="h-full min-w-0 flex-1 overflow-hidden">{children}</main>
    </div>
  )
}
