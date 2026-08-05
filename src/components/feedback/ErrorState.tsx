import type { HTMLAttributes, ReactNode } from 'react'

import { Button } from '@/components/buttons/Button'
import { iconGlyph } from '@/constants/icons'
import { cn } from '@/utils/classNames'

interface ErrorStateProps extends HTMLAttributes<HTMLDivElement> {
  readonly onRetry?: () => void
  readonly message?: string
  readonly children?: ReactNode
}

export function ErrorState({
  onRetry,
  message = 'Something went wrong. Please try again.',
  children,
  className,
  ...rest
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        'flex h-full min-h-48 flex-col items-center justify-center gap-xs px-xl py-2xl text-center',
        className,
      )}
      {...rest}
    >
      <span className="flex h-14 w-14 items-center justify-center rounded-full bg-error/10 text-error">
        <span className="material-symbols-outlined text-3xl" aria-hidden="true">
          {iconGlyph('error')}
        </span>
      </span>
      <p className="mt-sm text-body font-medium text-on-surface">{message}</p>
      {children}
      {onRetry !== undefined && (
        <Button variant="secondary" size="sm" icon="refresh" className="mt-md" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  )
}
