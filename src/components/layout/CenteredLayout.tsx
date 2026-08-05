import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface CenteredLayoutProps {
  readonly children: ReactNode
  readonly className?: string
}

export function CenteredLayout({ children, className }: CenteredLayoutProps) {
  return (
    <div
      className={cn('flex min-h-full w-full flex-col items-center justify-center p-xl', className)}
    >
      {children}
    </div>
  )
}
