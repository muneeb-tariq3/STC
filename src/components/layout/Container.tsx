import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ContainerProps extends HTMLAttributes<HTMLDivElement> {
  readonly children: ReactNode
}

export function Container({ children, className, ...rest }: ContainerProps) {
  return (
    <div className={cn('mx-auto w-full max-w-[1440px] px-xl', className)} {...rest}>
      {children}
    </div>
  )
}
