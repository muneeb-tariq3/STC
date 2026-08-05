import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface PageShellProps {
  readonly title: string
  readonly description?: string
  readonly children: ReactNode
  readonly className?: string
}

export function PageShell({ title, description, children, className }: PageShellProps) {
  return (
    <div className={cn('flex h-full flex-col gap-lg', className)}>
      <header className="rounded-2xl border border-outline-variant/70 bg-surface-container-lowest p-lg shadow-card">
        <h1 className="text-heading text-on-surface">{title}</h1>
        {description !== undefined && (
          <p className="mt-xs text-body text-on-surface-variant">{description}</p>
        )}
      </header>
      <div className="flex-1 overflow-y-auto pr-xs">{children}</div>
    </div>
  )
}
