import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

export interface BreadcrumbItem {
  readonly label: string
  readonly to?: string
}

interface BreadcrumbProps {
  readonly items: BreadcrumbItem[]
  readonly separator?: ReactNode
  readonly className?: string
}

export function Breadcrumb({ items, separator, className }: BreadcrumbProps) {
  return (
    <nav aria-label="Breadcrumb" className={className}>
      <ol className="flex items-center gap-xs text-body-sm">
        {items.map((item, index) => {
          const isLast = index === items.length - 1

          return (
            <li key={`${item.label}-${index}`} className="flex items-center gap-xs">
              {index > 0 &&
                (separator ?? (
                  <Icon
                    name="chevron_right"
                    size="sm"
                    className="text-on-surface-variant/60"
                    aria-hidden="true"
                  />
                ))}
              {item.to !== undefined && !isLast ? (
                <Link
                  to={item.to}
                  className="rounded transition-colors duration-150 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
                >
                  {item.label}
                </Link>
              ) : (
                <span
                  aria-current={isLast ? 'page' : undefined}
                  className={cn(isLast && 'font-medium text-on-surface')}
                >
                  {item.label}
                </span>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
