import type { ConfirmationResult, ConversationSummary, LoginResponse, PendingAction, UserProfile } from './api'

export interface Session {
  token: string
  user: UserProfile
  expiresAt: number
}

export interface SavedAction {
  action: PendingAction
  result?: ConfirmationResult
  followUpPending?: boolean
}

export interface SavedConversation extends ConversationSummary {
  actions: SavedAction[]
}

export interface SavedWorkspace {
  activeId: number | null
  conversations: SavedConversation[]
}

const sessionKey = 'telecom.session.v1'
const workspaceKey = (phone: string) => `telecom.workspace.v1.${phone}`

function read<T>(key: string): T | null {
  try {
    const value = sessionStorage.getItem(key)
    return value ? JSON.parse(value) as T : null
  } catch {
    return null
  }
}

function write(key: string, value: object) {
  try {
    sessionStorage.setItem(key, JSON.stringify(value))
  } catch {
    // 浏览器禁用存储时，仍可在打开的页面中继续使用。
  }
}

export function getSession(): Session | null {
  const session = read<Session>(sessionKey)
  return session && session.token && session.user?.phone_number && session.expiresAt > Date.now() ? session : null
}

export function saveSession(session: Session): void {
  write(sessionKey, session)
}

export function createSession(response: LoginResponse): Session {
  return { token: response.access_token, user: response.user, expiresAt: Date.now() + response.expires_in * 1_000 }
}

export function removeSession(): void {
  try {
    sessionStorage.removeItem(sessionKey)
  } catch {
    // 页面内的登录状态由调用方清除。
  }
}

export function getWorkspace(phone: string): SavedWorkspace {
  const saved = read<SavedWorkspace>(workspaceKey(phone))
  return saved && Array.isArray(saved.conversations) ? saved : { activeId: null, conversations: [] }
}

export function saveWorkspace(phone: string, workspace: SavedWorkspace): void {
  write(workspaceKey(phone), workspace)
}

export function syncConversations(previous: SavedWorkspace, summaries: ConversationSummary[]): SavedWorkspace {
  const savedActions = new Map(previous.conversations.map(({ id, actions }) => [id, actions]))
  const activeId = summaries.some(({ id }) => id === previous.activeId)
    ? previous.activeId : (summaries[0]?.id ?? null)
  return {
    activeId,
    conversations: summaries.map((summary) => ({ ...summary, actions: savedActions.get(summary.id) ?? [] })),
  }
}
