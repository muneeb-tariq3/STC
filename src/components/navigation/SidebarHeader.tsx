import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface SidebarHeaderProps {
  readonly collapsed?: boolean
  readonly className?: string
  readonly children: ReactNode
}

export function SidebarHeader({ collapsed = false, className, children }: SidebarHeaderProps) {
  return (
    <div
      className={cn(
        'flex h-16 shrink-0 items-center px-md',
        collapsed && 'justify-center px-0',
        className,
      )}
    >
      {children}
    </div>
  )
}
