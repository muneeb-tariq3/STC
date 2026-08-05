import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

const calendarItems = [
  { day: 'Mon', title: 'Operations review' },
  { day: 'Wed', title: 'Planning sync' },
  { day: 'Fri', title: 'Executive summary' },
]

export default function CalendarPage() {
  return (
    <PageShell title="Calendar" description="A calendar layout for planning and review cadence.">
      <PageSection title="This week" description="Upcoming desktop planning moments.">
        <div className="grid gap-md md:grid-cols-3">
          {calendarItems.map((item) => (
            <Card key={item.title} padding="lg">
              <p className="text-label text-on-surface-variant">{item.day}</p>
              <h3 className="mt-xs text-body font-semibold text-on-surface">{item.title}</h3>
            </Card>
          ))}
        </div>
      </PageSection>
    </PageShell>
  )
}
