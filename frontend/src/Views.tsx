import { Create } from './workspace/Create'
import {
  Environments,
  Resources,
  Settings,
  Snapshots,
} from './workspace/Machines'
import { Assistant, Testing } from './workspace/Testing'
import { Websites } from './workspace/Websites'
import type { PageProps } from './workspace/shared'
import './views.css'

export default function Views(props: PageProps & { page: string }) {
  const pages = {
    environments: Environments,
    create: Create,
    testing: Testing,
    websites: Websites,
    assistant: Assistant,
    resources: Resources,
    snapshots: Snapshots,
    settings: Settings,
  }
  const Page = pages[props.page as keyof typeof pages]
  return Page ? (
    <div className="workspace-view">
      <Page {...props} />
    </div>
  ) : null
}
