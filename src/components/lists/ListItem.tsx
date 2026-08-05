import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ListItemProps extends HTMLAttributes<HTMLLIElement> {
  readonly selected?: boolean
  readonly leading?: ReactNode
  readonly trailing?: ReactNode
  readonly children: ReactNode
}

export function ListItem({
  selected = false,
  leading,
  trailing,
  children,
  className,
  ...rest
}: ListItemProps) {
  return (
    <li
      role="option"
      aria-selected={selected}
      className={cn(
        'flex w-full cursor-pointer items-center gap-sm rounded-lg px-md py-sm transition-colors duration-150 select-none',
        selected
          ? 'bg-primary/10 text-on-surface'
          : 'text-on-surface hover:bg-surface-container-low',
        className,
      )}
      {...rest}
    >
      {leading !== undefined && <span className="flex shrink-0 items-center">{leading}</span>}
      <span className="min-w-0 flex-1">{children}</span>
      {trailing !== undefined && (
        <span className="flex shrink-0 items-center text-on-surface-variant">{trailing}</span>
      )}
    </li>
  )
}
