import { memo } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface FeatureCardProps extends HTMLAttributes<HTMLDivElement> {
  readonly icon?: string
  readonly title: string
  readonly description?: string
  readonly children?: ReactNode
}

export const FeatureCard = memo(function FeatureCard({
  icon,
  title,
  description,
  children,
  className,
  ...rest
}: FeatureCardProps) {
  return (
    <div
      className={cn(
        'group cursor-pointer rounded-lg border border-card-border bg-surface-container-low p-lg shadow-card transition-all duration-200 hover:-translate-y-0.5 hover:shadow-2',
        className,
      )}
      {...rest}
    >
      {icon !== undefined && (
        <div className="mb-md flex h-10 w-10 items-center justify-center rounded-lg bg-primary-container/15 text-primary">
          <Icon name={icon} size="md" aria-hidden="true" />
        </div>
      )}
      <div className="flex items-center justify-between">
        <h3 className="text-body font-semibold text-on-surface">{title}</h3>
        <Icon
          name="arrow_forward"
          size="sm"
          className="text-outline opacity-0 transition-all duration-200 group-hover:translate-x-1 group-hover:opacity-100"
          aria-hidden="true"
        />
      </div>
      {description !== undefined && (
        <p className="mt-xs text-body-sm text-on-surface-variant">{description}</p>
      )}
      {children}
    </div>
  )
})
