import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface IllustrationContainerProps extends HTMLAttributes<HTMLDivElement> {
  readonly children: ReactNode
}

export function IllustrationContainer({
  children,
  className,
  ...rest
}: IllustrationContainerProps) {
  return (
    <div
      className={cn('flex items-center justify-center p-lg', className)}
      aria-hidden="true"
      {...rest}
    >
      {children}
    </div>
  )
}
