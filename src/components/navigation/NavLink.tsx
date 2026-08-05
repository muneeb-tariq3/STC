import type { ReactNode } from 'react'
import { NavLink as RouterNavLink } from 'react-router-dom'
import type { NavLinkProps as RouterNavLinkProps } from 'react-router-dom'

import { Icon } from '@/components/icons/Icon'
import { BadgeCounter } from '@/components/feedback/BadgeCounter'
import { cn } from '@/utils/classNames'

interface NavLinkProps extends RouterNavLinkProps {
  readonly icon?: string
  readonly badge?: number
  readonly children: ReactNode
}

export function NavLink({ icon, badge, children, className, end = true, ...rest }: NavLinkProps) {
  return (
    <RouterNavLink
      end={end}
      className={(props) =>
        cn(
          'flex items-center gap-sm rounded-lg px-sm py-[10px] text-body-sm font-medium transition-colors duration-150',
          props.isActive
            ? 'bg-primary-container/15 text-primary'
            : 'text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface',
          typeof className === 'function' ? className(props) : className,
        )
      }
      {...rest}
    >
      {icon !== undefined && <Icon name={icon} size="md" className="shrink-0" aria-hidden="true" />}
      <span className="min-w-0 flex-1 truncate">{children}</span>
      {badge !== undefined && badge > 0 && <BadgeCounter count={badge} tone="default" />}
    </RouterNavLink>
  )
}
