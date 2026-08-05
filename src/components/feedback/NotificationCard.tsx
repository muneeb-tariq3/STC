import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface NotificationCardProps extends HTMLAttributes<HTMLDivElement> {
  readonly icon?: string
  readonly title: string
  readonly description?: string
  readonly time?: string
  readonly unread?: boolean
  readonly children?: ReactNode
}

export function NotificationCard({
  icon = 'notifications',
  title,
  description,
  time,
  unread = false,
  children,
  className,
  ...rest
}: NotificationCardProps) {
  return (
    <div
      className={cn(
        'flex items-start gap-sm rounded-lg border border-card-border bg-surface-container-low p-md shadow-card transition-colors duration-150 hover:bg-surface-container',
        unread && 'border-primary/30 bg-primary/5',
        className,
      )}
      {...rest}
    >
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary-container/15 text-primary">
        <Icon name={icon} size="md" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-body-sm font-medium text-on-surface">{title}</p>
        {description !== undefined && (
          <p className="mt-[2px] text-caption text-on-surface-variant">{description}</p>
        )}
        {children}
      </div>
      {time !== undefined && (
        <span className="shrink-0 text-caption text-on-surface-variant">{time}</span>
      )}
    </div>
  )
}
