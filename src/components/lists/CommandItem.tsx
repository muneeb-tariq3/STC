import type { HTMLAttributes, ReactNode } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'

interface CommandItemProps extends HTMLAttributes<HTMLDivElement> {
  readonly icon?: string
  readonly title: string
  readonly shortcut?: string
  readonly description?: string
  readonly selected?: boolean
  readonly children?: ReactNode
}

export function CommandItem({
  icon = 'arrow_right',
  title,
  shortcut,
  description,
  selected = false,
  children,
  className,
  ...rest
}: CommandItemProps) {
  return (
    <div
      role="option"
      aria-selected={selected}
      className={cn(
        'flex cursor-pointer items-center gap-sm rounded-lg px-md py-sm transition-colors duration-100 select-none',
        selected
          ? 'bg-primary/10 text-on-surface'
          : 'text-on-surface hover:bg-surface-container-low',
        className,
      )}
      {...rest}
    >
      {icon !== undefined && (
        <Icon
          name={icon}
          size="md"
          className="shrink-0 text-on-surface-variant"
          aria-hidden="true"
        />
      )}
      <span className="min-w-0 flex-1">
        <span className="block text-body-sm font-medium">{title}</span>
        {description !== undefined && (
          <span className="block text-caption text-on-surface-variant">{description}</span>
        )}
        {children}
      </span>
      {shortcut !== undefined && (
        <kbd className="shrink-0 rounded border border-outline-variant bg-surface-container-high px-sm py-[2px] text-caption text-on-surface-variant">
          {shortcut}
        </kbd>
      )}
    </div>
  )
}
