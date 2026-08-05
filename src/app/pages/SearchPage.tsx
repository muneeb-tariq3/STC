import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'
import { iconGlyph } from '@/constants/icons'

type SearchItem = {
  readonly title: string
  readonly subtitle: string
  readonly icon: string
  readonly accent: 'primary' | 'secondary' | 'tertiary' | 'surface'
  readonly shortcut?: string[]
}

const quickActions: SearchItem[] = [
  {
    title: 'Create new workspace',
    subtitle: 'Start a fresh project hub with a ready-made layout',
    icon: 'add_circle',
    accent: 'primary',
    shortcut: ['âŒ˜', 'N'],
  },
  {
    title: 'Review todayâ€™s tasks',
    subtitle: 'Open the active task queue and priorities',
    icon: 'check_circle',
    accent: 'secondary',
    shortcut: ['âŒ˜', 'T'],
  },
  {
    title: 'Open calendar plan',
    subtitle: 'Jump into the upcoming schedule and milestones',
    icon: 'calendar_month',
    accent: 'tertiary',
    shortcut: ['âŒ˜', 'L'],
  },
]

const recentItems: SearchItem[] = [
  {
    title: 'Project Apollo',
    subtitle: 'Active â€¢ Q3 deliverables',
    icon: 'folder_open',
    accent: 'secondary',
  },
  {
    title: 'Resource library',
    subtitle: 'Updated 2 hours ago',
    icon: 'inventory_2',
    accent: 'surface',
  },
  {
    title: 'Voice workspace',
    subtitle: 'Last command completed successfully',
    icon: 'mic',
    accent: 'primary',
  },
]

const accentClasses: Record<SearchItem['accent'], string> = {
  primary: 'text-primary',
  secondary: 'text-secondary',
  tertiary: 'text-tertiary',
  surface: 'text-on-surface-variant',
}

export default function SearchPage() {
  return (
    <PageShell
      title="Search"
      description="Find workspaces, projects, tasks, and quick actions from a single place."
    >
      <Card className="overflow-hidden border-outline-variant/70 bg-surface-container-lowest">
        <div className="flex items-center gap-sm border-b border-outline-variant/70 bg-surface-container-lowest px-lg py-md">
          <span className="material-symbols-outlined text-primary text-[24px]">
            {iconGlyph('search')}
          </span>
          <input
            type="text"
            placeholder="Search Titan Controls..."
            className="h-auto w-full border-none bg-transparent px-0 py-2 text-body text-on-surface placeholder:text-on-surface-variant focus:ring-0"
          />
          <kbd className="rounded border border-outline-variant bg-surface-container-high px-2 py-1 text-label text-on-surface-variant">
            âŒ˜ K
          </kbd>
        </div>

        <div className="flex flex-col gap-md p-lg">
          <PageSection
            title="Suggested actions"
            description="Fast entry points into common workflows."
          >
            <div className="flex flex-col gap-sm">
              {quickActions.map((item) => (
                <button
                  key={item.title}
                  type="button"
                  className="flex items-center justify-between rounded-xl border border-outline-variant/60 bg-surface-container-low p-md text-left transition-all duration-200 hover:border-primary/40 hover:bg-surface-container"
                >
                  <div className="flex items-center gap-md">
                    <span
                      className={`material-symbols-outlined text-[22px] ${accentClasses[item.accent]}`}
                    >
                      {iconGlyph(item.icon)}
                    </span>
                    <div>
                      <p className="text-body text-on-surface">{item.title}</p>
                      <p className="text-caption text-on-surface-variant">{item.subtitle}</p>
                    </div>
                  </div>
                  {item.shortcut !== undefined && (
                    <div className="flex items-center gap-xs">
                      {item.shortcut.map((key) => (
                        <kbd
                          key={key}
                          className="rounded border border-outline-variant bg-surface-container-highest px-1.5 py-0.5 text-label text-on-surface-variant"
                        >
                          {key}
                        </kbd>
                      ))}
                    </div>
                  )}
                </button>
              ))}
            </div>
          </PageSection>

          <PageSection title="Recent items" description="Jump back into your most recent work.">
            <div className="flex flex-col gap-sm">
              {recentItems.map((item) => (
                <div
                  key={item.title}
                  className="flex items-center justify-between rounded-xl border border-outline-variant/60 bg-surface-container-low p-md"
                >
                  <div className="flex items-center gap-md">
                    <span
                      className={`material-symbols-outlined text-[22px] ${accentClasses[item.accent]}`}
                    >
                      {iconGlyph(item.icon)}
                    </span>
                    <div>
                      <p className="text-body text-on-surface">{item.title}</p>
                      <p className="text-caption text-on-surface-variant">{item.subtitle}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </PageSection>
        </div>
      </Card>
    </PageShell>
  )
}
