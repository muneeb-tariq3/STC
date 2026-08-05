import { Button } from '@/components/buttons/Button'
import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

export default function VoicePage() {
  return (
    <PageShell title="Voice control" description="Voice support is reserved for a future phase.">
      <PageSection
        title="Availability"
        description="This area is prepared for a future voice experience."
      >
        <Card padding="lg">
          <div className="flex flex-col gap-sm">
            <p className="text-body text-on-surface">
              Voice control is not yet active in this build.
            </p>
            <Button variant="primary">Enable voice readiness</Button>
          </div>
        </Card>
      </PageSection>
    </PageShell>
  )
}
