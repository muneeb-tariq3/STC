import { memo } from 'react'
import type { HTMLAttributes, ReactNode } from 'react'

import { IconButton } from '@/components/buttons/IconButton'
import { cn } from '@/utils/classNames'

interface PaginationProps extends Omit<HTMLAttributes<HTMLDivElement>, 'onChange'> {
  readonly page: number
  readonly pageCount: number
  readonly onChange: (page: number) => void
  readonly totalItems?: number
  readonly pageSize?: number
  readonly children?: ReactNode
}

export const Pagination = memo(function Pagination({
  page,
  pageCount,
  onChange,
  totalItems,
  pageSize,
  className,
  ...rest
}: PaginationProps) {
  const safePage = Math.min(Math.max(page, 1), Math.max(pageCount, 1))
  const safeCount = Math.max(pageCount, 1)
  const canPrev = safePage > 1
  const canNext = safePage < safeCount

  const firstItem = totalItems === undefined ? undefined : (safePage - 1) * (pageSize ?? 1) + 1
  const lastItem =
    totalItems === undefined ? undefined : Math.min(safePage * (pageSize ?? 1), totalItems)

  return (
    <div
      className={cn('flex items-center justify-between gap-md', className)}
      aria-label="Pagination"
      {...rest}
    >
      {firstItem !== undefined && lastItem !== undefined ? (
        <p className="text-caption text-on-surface-variant">
          Showing {firstItem}-{lastItem} of {totalItems}
        </p>
      ) : (
        <span />
      )}
      <div className="flex items-center gap-xs">
        <IconButton
          name="chevron_left"
          size="sm"
          label="Previous page"
          disabled={!canPrev}
          onClick={() => onChange(safePage - 1)}
        />
        <span className="min-w-16 text-center text-caption text-on-surface-variant">
          {safePage} / {safeCount}
        </span>
        <IconButton
          name="chevron_right"
          size="sm"
          label="Next page"
          disabled={!canNext}
          onClick={() => onChange(safePage + 1)}
        />
      </div>
    </div>
  )
})
