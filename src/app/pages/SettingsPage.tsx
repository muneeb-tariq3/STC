import { Button } from '@/components/buttons/Button'
import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

export default function SettingsPage() {
  return (
    <PageShell
      title="Settings"
      description="A polished settings surface for workspace preferences."
    >
      <div className="grid gap-lg lg:grid-cols-2">
        <PageSection title="Appearance" description="Visual preferences for the desktop shell.">
          <div className="flex flex-col gap-sm">
            <Card padding="md">Light theme ready for the polished desktop experience.</Card>
            <Button variant="secondary">Preview theme</Button>
          </div>
        </PageSection>
        <PageSection title="Workspace" description="Operational defaults and display preferences.">
          <div className="flex flex-col gap-sm">
            <Card padding="md">Window layout and navigation defaults configured.</Card>
            <Button variant="ghost">Adjust defaults</Button>
          </div>
        </PageSection>
      </div>
    </PageShell>
  )
}
