import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface EmptyStateProps extends HTMLAttributes<HTMLDivElement> {
  readonly icon?: string
  readonly title: string
  readonly description?: string
  readonly action?: ReactNode
}

export function EmptyState({
  icon = 'inbox',
  title,
  description,
  action,
  className,
  ...rest
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center gap-xs px-xl py-2xl text-center',
        className,
      )}
      {...rest}
    >
      <span className="flex h-14 w-14 items-center justify-center rounded-full bg-surface-container-high text-on-surface-variant">
        <Icon name={icon} size="2xl" aria-hidden="true" />
      </span>
      <p className="mt-sm text-body font-medium text-on-surface">{title}</p>
      {description !== undefined && (
        <p className="max-w-sm text-body-sm text-on-surface-variant">{description}</p>
      )}
      {action !== undefined && <div className="mt-md">{action}</div>}
    </div>
  )
}
