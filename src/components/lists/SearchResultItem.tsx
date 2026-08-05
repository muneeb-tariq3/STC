import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface SearchResultItemProps extends HTMLAttributes<HTMLDivElement> {
  readonly icon?: string
  readonly category?: string
  readonly title: string
  readonly subtitle?: string
  readonly meta?: string
  readonly children?: ReactNode
}

export function SearchResultItem({
  icon,
  category,
  title,
  subtitle,
  meta,
  children,
  className,
  ...rest
}: SearchResultItemProps) {
  return (
    <div
      className={cn(
        'flex cursor-pointer items-start gap-sm rounded-lg px-md py-sm transition-colors duration-150 hover:bg-surface-container-low',
        className,
      )}
      {...rest}
    >
      {icon !== undefined && (
        <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-surface-container-high text-on-surface-variant">
          <Icon name={icon} size="md" aria-hidden="true" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-xs">
          {category !== undefined && (
            <span className="text-label font-medium uppercase text-primary">{category}</span>
          )}
          <p className="truncate text-body-sm font-medium text-on-surface">{title}</p>
        </div>
        {subtitle !== undefined && (
          <p className="mt-[2px] text-caption text-on-surface-variant">{subtitle}</p>
        )}
        {children}
      </div>
      {meta !== undefined && (
        <span className="shrink-0 text-caption text-on-surface-variant">{meta}</span>
      )}
    </div>
  )
}
