import { memo } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  readonly padding?: 'none' | 'sm' | 'md' | 'lg'
  readonly hoverable?: boolean
  readonly children: ReactNode
}

const CARD_PADDING = {
  none: '',
  sm: 'p-sm',
  md: 'p-md',
  lg: 'p-lg',
} as const

export const Card = memo(function Card({
  padding = 'md',
  hoverable = false,
  children,
  className,
  ...rest
}: CardProps) {
  return (
    <div
      className={cn(
        'rounded-lg border border-card-border bg-surface-container-low shadow-card',
        CARD_PADDING[padding],
        hoverable &&
          'transition-all duration-200 hover:-translate-y-0.5 hover:shadow-2 cursor-pointer',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  )
})
