import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface ResponsiveLayoutProps {
  readonly children: ReactNode
  readonly className?: string
}

export function ResponsiveLayout({ children, className }: ResponsiveLayoutProps) {
  return <div className={cn('mx-auto w-full max-w-[1440px]', className)}>{children}</div>
}
