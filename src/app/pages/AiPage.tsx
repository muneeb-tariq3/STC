import { Button } from '@/components/buttons/Button'
import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

export default function AiPage() {
  return (
    <PageShell title="AI" description="An intelligent future surface for Titan Controls.">
      <PageSection
        title="Roadmap"
        description="Automation and copilots are prepared for later phases."
      >
        <Card padding="lg">
          <div className="flex flex-col gap-sm">
            <p className="text-body text-on-surface">
              This workspace is prepared for AI-assisted operations in a later milestone.
            </p>
            <Button variant="secondary">Review roadmap</Button>
          </div>
        </Card>
      </PageSection>
    </PageShell>
  )
}
