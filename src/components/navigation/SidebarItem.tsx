import type { ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { BadgeCounter } from '@/components/feedback/BadgeCounter'
import { cn } from '@/utils/classNames'

interface SidebarItemProps {
  readonly icon?: string
  readonly label: string
  readonly active?: boolean
  readonly collapsed?: boolean
  readonly badge?: number
  readonly onClick?: () => void
  readonly children?: ReactNode
}

export function SidebarItem({
  icon,
  label,
  active = false,
  collapsed = false,
  badge,
  onClick,
  children,
}: SidebarItemProps) {
  return (
    <li>
      <a
        href="#"
        onClick={(event) => {
          event.preventDefault()
          onClick?.()
        }}
        aria-current={active ? 'page' : undefined}
        title={collapsed ? label : undefined}
        className={cn(
          'group flex items-center gap-sm rounded-lg px-sm py-[10px] text-body-sm font-medium transition-colors duration-150',
          active
            ? 'bg-primary-container/15 text-primary'
            : 'text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface',
          collapsed && 'justify-center px-0',
        )}
      >
        {icon !== undefined && (
          <span className="flex h-5 w-5 shrink-0 items-center justify-center">
            <Icon name={icon} size="md" aria-hidden="true" />
          </span>
        )}
        {!collapsed && <span className="min-w-0 flex-1 truncate">{label}</span>}
        {!collapsed && badge !== undefined && badge > 0 && <BadgeCounter count={badge} />}
        {children}
      </a>
    </li>
  )
}
