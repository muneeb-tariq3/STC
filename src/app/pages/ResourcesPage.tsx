import { FeatureCard } from '@/components/cards/FeatureCard'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

export default function ResourcesPage() {
  return (
    <PageShell
      title="Resources"
      description="A central library for operating materials and reference content."
    >
      <PageSection
        title="Reference library"
        description="Reusable materials aligned to the workspace."
      >
        <div className="grid gap-md md:grid-cols-2">
          <FeatureCard
            icon="inventory_2"
            title="Playbooks"
            description="Reference materials for recurring operations."
          />
          <FeatureCard
            icon="description"
            title="Templates"
            description="Standardized formats for planning and reporting."
          />
          <FeatureCard
            icon="folder_copy"
            title="Assets"
            description="Shared artifacts and workspace media."
          />
          <FeatureCard
            icon="link"
            title="Links"
            description="Useful references and related systems."
          />
        </div>
      </PageSection>
    </PageShell>
  )
}
