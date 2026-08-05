import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface ChipProps extends HTMLAttributes<HTMLButtonElement> {
  readonly icon?: string
  readonly selected?: boolean
  readonly onRemove?: (event: React.MouseEvent<HTMLButtonElement>) => void
  readonly children: ReactNode
}

export function Chip({
  icon,
  selected = false,
  onRemove,
  children,
  className,
  ...rest
}: ChipProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-[4px] rounded-full border px-sm py-[2px] text-label transition-colors duration-150 select-none',
        selected
          ? 'border-primary bg-primary text-on-primary'
          : 'border-outline-variant bg-surface-container-low text-on-surface hover:bg-surface-container-high',
        className,
      )}
      {...rest}
    >
      {icon !== undefined && <Icon name={icon} size="sm" aria-hidden="true" />}
      {children}
      {onRemove !== undefined && (
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remove ${children as string}`}
          className="ml-[2px] flex h-4 w-4 items-center justify-center rounded-full hover:bg-white/20"
        >
          <Icon name="close" size="sm" aria-hidden="true" />
        </button>
      )}
    </span>
  )
}
