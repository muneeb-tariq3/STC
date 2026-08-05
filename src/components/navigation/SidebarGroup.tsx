import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface SidebarGroupProps {
  readonly label?: string
  readonly collapsed?: boolean
  readonly children: ReactNode
}

export function SidebarGroup({ label, collapsed = false, children }: SidebarGroupProps) {
  return (
    <div className="flex flex-col gap-xs">
      {label !== undefined && !collapsed && (
        <p className="px-sm text-label font-medium text-on-surface-variant/70">
          {label.toUpperCase()}
        </p>
      )}
      <ul className={cn('flex flex-col gap-[2px]', collapsed && 'items-center gap-sm')}>
        {children}
      </ul>
    </div>
  )
}
