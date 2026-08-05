import { memo } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface StatisticCardProps extends HTMLAttributes<HTMLDivElement> {
  readonly label?: string
  readonly value: string | number
  readonly icon?: string
  readonly trend?: number
  readonly children?: ReactNode
}

export const StatisticCard = memo(function StatisticCard({
  label,
  value,
  icon,
  trend,
  children,
  className,
  ...rest
}: StatisticCardProps) {
  return (
    <div
      className={cn(
        'rounded-lg border border-card-border bg-surface-container-low p-lg shadow-card',
        className,
      )}
      {...rest}
    >
      <div className="flex items-start justify-between">
        {icon !== undefined && (
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-container/15 text-primary">
            <Icon name={icon} size="md" aria-hidden="true" />
          </span>
        )}
        {trend !== undefined && (
          <span
            className={cn(
              'flex items-center gap-[2px] rounded-full px-xs py-[2px] text-caption font-medium',
              trend >= 0 ? 'bg-success/10 text-success-deep' : 'bg-error/10 text-error',
            )}
          >
            <Icon
              name={trend >= 0 ? 'trending_up' : 'trending_down'}
              size="sm"
              aria-hidden="true"
            />
            {Math.abs(trend)}%
          </span>
        )}
      </div>
      <p className="mt-lg text-heading font-semibold text-on-surface">{value}</p>
      {label !== undefined && <p className="text-body-sm text-on-surface-variant">{label}</p>}
      {children}
    </div>
  )
})
