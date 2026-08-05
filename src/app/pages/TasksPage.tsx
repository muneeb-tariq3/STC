import { Badge } from '@/components/feedback/Badge'
import { Card } from '@/components/cards/Card'
import { PageSection } from '@/components/layout/PageSection'
import { PageShell } from '@/components/layout/PageShell'

const tasks = [
  { title: 'Finalize handoff notes', priority: 'High', status: 'Ready' },
  { title: 'Prepare weekly brief', priority: 'Medium', status: 'In progress' },
  { title: 'Review vendor updates', priority: 'Low', status: 'Queued' },
]

export default function TasksPage() {
  return (
    <PageShell title="Tasks" description="A task-focused board for weekly execution and planning.">
      <PageSection title="Upcoming work" description="Operational tasks arranged for delivery.">
        <div className="flex flex-col gap-md">
          {tasks.map((task) => (
            <Card key={task.title} padding="md">
              <div className="flex items-center justify-between gap-md">
                <div>
                  <p className="text-body font-medium text-on-surface">{task.title}</p>
                  <p className="text-caption text-on-surface-variant">Status: {task.status}</p>
                </div>
                <Badge tone="secondary">{task.priority}</Badge>
              </div>
            </Card>
          ))}
        </div>
      </PageSection>
    </PageShell>
  )
}
