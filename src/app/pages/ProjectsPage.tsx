import { Badge } from '@/components/feedback/Badge'
import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

const projects = [
  { name: 'Northwind rollout', status: 'On track', owner: 'Ops lead' },
  { name: 'Launch readiness', status: 'Review', owner: 'PM office' },
  { name: 'Infrastructure sync', status: 'Planned', owner: 'Engineering' },
]

export default function ProjectsPage() {
  return (
    <PageShell
      title="Projects"
      description="A structured project surface for the desktop experience."
    >
      <PageSection
        title="Portfolio"
        description="High-level project visibility and delivery posture."
      >
        <div className="grid gap-md lg:grid-cols-3">
          {projects.map((project) => (
            <Card key={project.name} padding="lg" hoverable>
              <div className="flex items-start justify-between gap-sm">
                <div>
                  <h3 className="text-body font-semibold text-on-surface">{project.name}</h3>
                  <p className="mt-xs text-caption text-on-surface-variant">
                    Owner: {project.owner}
                  </p>
                </div>
                <Badge tone="primary">{project.status}</Badge>
              </div>
            </Card>
          ))}
        </div>
      </PageSection>
    </PageShell>
  )
}
