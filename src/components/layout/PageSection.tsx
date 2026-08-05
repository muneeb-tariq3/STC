import type { ReactNode } from 'react'

import { cn } from '@/utils/classNames'

interface PageSectionProps {
  readonly title: string
  readonly description?: string
  readonly action?: ReactNode
  readonly children: ReactNode
  readonly className?: string
}

export function PageSection({ title, description, action, children, className }: PageSectionProps) {
  return (
    <section
      className={cn(
        'rounded-2xl border border-outline-variant/70 bg-surface-container-low p-lg shadow-card',
        className,
      )}
    >
      <div className="mb-md flex items-start justify-between gap-md">
        <div>
          <h2 className="text-subheading text-on-surface">{title}</h2>
          {description !== undefined && (
            <p className="mt-xs text-caption text-on-surface-variant">{description}</p>
          )}
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}
