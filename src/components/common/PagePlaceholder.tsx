import { ROUTE_META } from '@/constants/routes'
import { iconGlyph } from '@/constants/icons'
import type { RouteId } from '@/types/route'

interface PagePlaceholderProps {
  readonly routeId: RouteId
}

export function PagePlaceholder({ routeId }: PagePlaceholderProps) {
  const meta = ROUTE_META[routeId]

  return (
    <main className="flex h-full w-full flex-col items-center justify-center gap-sm bg-background p-lg text-on-surface">
      <span className="material-symbols-outlined text-3xl text-primary" aria-hidden="true">
        {iconGlyph(meta.icon)}
      </span>
      <h1 className="text-subheading">{meta.label}</h1>
      <p className="text-caption text-on-surface-variant">Screen arrives in a later phase.</p>
    </main>
  )
}
