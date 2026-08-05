import type { HTMLAttributes } from 'react'

import { iconGlyph } from '@/constants/icons'
import { cn } from '@/utils/classNames'

interface HeaderCellProps extends HTMLAttributes<HTMLTableCellElement> {
  readonly align?: 'left' | 'center' | 'right'
  readonly sortable?: boolean
  readonly sorted?: 'asc' | 'desc'
}

export function HeaderCell({
  align = 'left',
  sortable = false,
  sorted,
  className,
  children,
  ...rest
}: HeaderCellProps) {
  return (
    <th
      scope="col"
      aria-sort={
        sorted === 'asc'
          ? 'ascending'
          : sorted === 'desc'
            ? 'descending'
            : sortable
              ? 'none'
              : undefined
      }
      className={cn(
        'px-md py-sm text-label font-medium text-on-surface-variant whitespace-nowrap',
        align === 'center' && 'text-center',
        align === 'right' && 'text-right',
        sortable && 'cursor-pointer select-none hover:text-on-surface',
        className,
      )}
      {...rest}
    >
      {sortable ? (
        <span className="inline-flex items-center gap-xs">
          {children}
          <span
            className={cn(
              'material-symbols-outlined text-sm transition-colors',
              sorted === undefined ? 'text-on-surface-variant/40' : 'text-primary',
            )}
            aria-hidden="true"
          >
            {iconGlyph(
              sorted === 'asc'
                ? 'arrow_upward'
                : sorted === 'desc'
                  ? 'arrow_downward'
                  : 'unfold_more',
            )}
          </span>
        </span>
      ) : (
        children
      )}
    </th>
  )
}
