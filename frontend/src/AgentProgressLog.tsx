import { LoaderCircle } from 'lucide-react'
import type { AgentProgress } from './api'

const labels: Record<AgentProgress['kind'], string> = {
  model: '模型正在处理',
  tool_started: '调用工具',
  tool_completed: '工具已返回',
  tool_failed: '工具调用失败',
  tool_blocked: '工具调用受限',
}

export function AgentProgressLog({ events, running }: { events: AgentProgress[]; running?: string }) {
  if (!events.length && !running) return null
  return (
    <details className="agent-progress" open={running ? true : undefined}>
      <summary>
        {running && <LoaderCircle size={14} className="spinner" aria-hidden="true" />}
        {running ?? '处理过程'}
      </summary>
      {events.length > 0 && (
        <ol>
          {events.map((event) => (
            <li key={event.sequence}>
              {labels[event.kind]}{event.tool && <> <code>{event.tool}</code></>}
            </li>
          ))}
        </ol>
      )}
    </details>
  )
}
