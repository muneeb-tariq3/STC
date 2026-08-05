import { Button } from '@/components/buttons/Button'
import { FeatureCard } from '@/components/cards/FeatureCard'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

export default function DashboardPage() {
  return (
    <PageShell
      title="Dashboard"
      description="A structured workspace overview for desktop operations."
    >
      <div className="grid gap-lg xl:grid-cols-[1.4fr_0.8fr]">
        <PageSection title="Workspace highlights" description="Key areas to monitor and act on.">
          <div className="grid gap-md md:grid-cols-2">
            <FeatureCard
              icon="dashboard"
              title="Operations center"
              description="Central view of priorities and active workstreams."
            />
            <FeatureCard
              icon="check_circle"
              title="Execution tracker"
              description="Track task progress without leaving the desktop experience."
            />
            <FeatureCard
              icon="folder_open"
              title="Project visibility"
              description="Review project health and upcoming dependencies."
            />
            <FeatureCard
              icon="calendar_month"
              title="Planning cadence"
              description="Keep schedules aligned across teams and workflows."
            />
          </div>
        </PageSection>

        <PageSection title="Quick actions" description="Launch common workflows from the shell.">
          <div className="flex flex-col gap-sm">
            <Button variant="primary">Open workspace</Button>
            <Button variant="secondary">Review tasks</Button>
            <Button variant="ghost">Plan calendar</Button>
          </div>
        </PageSection>
      </div>
    </PageShell>
  )
}
