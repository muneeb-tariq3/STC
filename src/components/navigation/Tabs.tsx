import { useId } from 'react'

import { cn } from '@/utils/classNames'

type TabTone = 'default' | 'segmented' | 'underline'

interface TabsProps {
  readonly items: readonly { readonly id: string; readonly label: string }[]
  readonly activeId?: string
  readonly onSelect?: (id: string) => void
  readonly tone?: TabTone
  readonly className?: string
}

const TAB_TONE_STYLES: Record<TabTone, { group: string; item: (isActive: boolean) => string }> = {
  default: {
    group: 'w-full',
    item: (isActive) =>
      isActive
        ? 'bg-primary/10 text-primary'
        : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface',
  },
  segmented: {
    group: 'inline-flex rounded-lg bg-surface-container-high p-[2px]',
    item: (isActive) =>
      isActive
        ? 'bg-surface-container-lowest text-on-surface shadow-1'
        : 'text-on-surface-variant hover:text-on-surface',
  },
  underline: {
    group: 'w-full border-b border-outline-variant/40',
    item: (isActive) =>
      cn(
        'rounded-none border-b-2 pb-2 -mb-px',
        isActive
          ? 'border-primary text-primary'
          : 'border-transparent text-on-surface-variant hover:text-on-surface',
      ),
  },
}

export function Tabs({ items, activeId, onSelect, tone = 'default', className }: TabsProps) {
  const listId = useId()

  return (
    <div role="tablist" aria-label="Tabs" className={cn(TAB_TONE_STYLES[tone].group, className)}>
      {items.map((item) => {
        const isActive = item.id === activeId

        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`${listId}-tab-${item.id}`}
            aria-selected={isActive}
            aria-controls={`${listId}-panel-${item.id}`}
            onClick={() => onSelect?.(item.id)}
            className={cn(
              'rounded-md px-md py-sm text-body-sm font-medium transition-colors duration-150 whitespace-nowrap',
              TAB_TONE_STYLES[tone].item(isActive),
            )}
          >
            {item.label}
          </button>
        )
      })}
    </div>
  )
}
