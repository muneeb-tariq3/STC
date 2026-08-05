import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface PageLayoutProps {
  readonly header?: ReactNode
  readonly children: ReactNode
  readonly className?: string
}

export function PageLayout({ header, children, className }: PageLayoutProps) {
  return (
    <div className={cn('flex h-full flex-col overflow-hidden', className)}>
      {header !== undefined && (
        <header className="shrink-0 border-b border-outline-variant/40 bg-background/95 px-xl py-md backdrop-blur">
          {header}
        </header>
      )}
      <div className="flex-1 overflow-y-auto px-xl py-lg">{children}</div>
    </div>
  )
}
