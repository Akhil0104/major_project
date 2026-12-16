import { Construction } from 'lucide-react'
import { EmptyState, PageHeader, StatusBadge } from '../../components/ui'

export default function DevelopmentPage({
  title,
  description,
  section,
}: {
  title: string
  description: string
  section: string
}) {
  return (
    <section>
      <PageHeader
        description={description}
        eyebrow={section}
        title={title}
      />
      <div className="mb-4">
        <StatusBadge tone="info">Development placeholder</StatusBadge>
      </div>
      <EmptyState
        description="This route is ready for its feature implementation. No sample business data or actions are shown here."
        icon={Construction}
        title={`${title} is in development`}
      />
    </section>
  )
}
