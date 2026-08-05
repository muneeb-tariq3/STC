import type { HTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

type SkeletonProps = HTMLAttributes<HTMLDivElement>

export function Skeleton({ className, ...rest }: SkeletonProps) {
  return (
    <div
      className={cn('animate-pulse rounded-md bg-surface-container-high', className)}
      aria-hidden="true"
      {...rest}
    />
  )
}
