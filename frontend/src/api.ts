export interface UserProfile {
  phone_number: string
  name: string
  line_id: string | null
}

export interface LoginResponse {
  access_token: string
  expires_in: number
  user: UserProfile
}

export interface Conversation {
  id: number
  created_at: string
}

export interface ConversationSummary extends Conversation {
  title: string
}

export interface Message {
  id: number | string
  content: string
  role: string
  created_at: string
}

interface Confirmation {
  confirmation_id: string
}

export type PendingAction =
  | ({ kind: 'recharge'; amount: number; phone_tail: string } & Confirmation)
  | ({ kind: 'roaming'; enabled: boolean; line_id: string } & Confirmation)
  | ({ kind: 'package'; package_id: string; previous_package_id: string | null; amount: number } & Confirmation)

export type FollowUpAction = Extract<PendingAction, { kind: 'recharge' | 'package' }>

export interface ConfirmationResult {
  status: 'awaiting_confirmation' | 'pending' | 'succeeded' | 'failed' | 'unknown' | 'already_configured' | 'insufficient_balance'
  message: string
  amount?: number
  balance?: number | null
  shortfall?: number | null
}

export interface ConfirmationFollowUp {
  result: ConfirmationResult
  message: Message
}

export interface ChatResponse {
  conversation_id: number
  run_id: string
  answer: string
  recharge_confirmation: Omit<Extract<PendingAction, { kind: 'recharge' }>, 'kind'> | null
  roaming_confirmation: Omit<Extract<PendingAction, { kind: 'roaming' }>, 'kind'> | null
  package_confirmation: Omit<Extract<PendingAction, { kind: 'package' }>, 'kind'> | null
}

export interface AgentProgress {
  kind: 'model' | 'tool_started' | 'tool_completed' | 'tool_failed' | 'tool_blocked'
  sequence: number
  tool?: string
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

interface RequestOptions {
  token?: string
  method?: 'POST'
  body?: object
  signal?: AbortSignal
}

async function fetchResponse(path: string, options: RequestOptions, accept: string): Promise<Response> {
  const headers = new Headers({ Accept: accept })
  if (options.token) headers.set('Authorization', `Bearer ${options.token}`)
  if (options.body) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method: options.method ?? 'GET',
      headers,
      body: options.body && JSON.stringify(options.body),
      signal: options.signal,
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError('暂时无法连接客服服务，请稍后重试。', 0)
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(
      typeof data?.detail === 'string' ? data.detail : '客服服务暂时无法处理此请求，请稍后重试。',
      response.status,
    )
  }
  return response
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await fetchResponse(path, options, 'application/json')
  const data = await response.json().catch(() => null)
  if (data === null) throw new ApiError('客服服务返回了无法读取的数据。', response.status)
  return data as T
}

async function requestStream<T>(path: string, options: RequestOptions, onProgress: (event: AgentProgress) => void): Promise<T> {
  const response = await fetchResponse(path, options, 'text/event-stream')
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new ApiError('客服服务返回了无法读取的事件流。', response.status)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) throw new ApiError('事件流已中断，未收到客服回复。', 0)
      buffer += decoder.decode(value, { stream: true })

      // 一个网络分块可能只包含半条事件，也可能包含多条事件。
      let boundary = /\r?\n\r?\n/.exec(buffer)
      while (boundary) {
        const lines = buffer.slice(0, boundary.index).split(/\r?\n/)
        buffer = buffer.slice(boundary.index + boundary[0].length)
        const kind = lines.find((line) => line.startsWith('event:'))?.slice(6).trim()
        const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5)).join('\n')
        if (kind === 'progress') onProgress(JSON.parse(data) as AgentProgress)
        if (kind === 'result') return JSON.parse(data) as T
        if (kind === 'error') {
          const error = JSON.parse(data) as { status: number; detail: unknown }
          throw new ApiError(typeof error.detail === 'string' ? error.detail : '客服服务暂时无法处理此请求。', error.status)
        }
        boundary = /\r?\n\r?\n/.exec(buffer)
      }
    }
  } catch (error) {
    if (error instanceof ApiError || options.signal?.aborted) throw error
    throw new ApiError('事件流已中断，未收到客服回复。', 0)
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

const confirmationPaths = { recharge: 'recharges', roaming: 'roaming', package: 'packages' }

export const api = {
  login: (phone_number: string, password: string) => request<LoginResponse>('/auth/login', {
    method: 'POST', body: { phone_number, password },
  }),
  me: (token: string, signal?: AbortSignal) => request<UserProfile>('/auth/me', { token, signal }),
  createConversation: (token: string) => request<Conversation>('/conversations', { method: 'POST', token }),
  listConversations: (token: string, signal?: AbortSignal) => request<ConversationSummary[]>('/conversations', { token, signal }),
  messages: (token: string, id: number, signal?: AbortSignal) => request<Message[]>(
    `/conversations/${id}/messages`, { token, signal },
  ),
  chat: (token: string, id: number, content: string, onProgress: (event: AgentProgress) => void) => requestStream<ChatResponse>(
    `/conversations/${id}/chat/stream`, { method: 'POST', token, body: { content } }, onProgress,
  ),
  confirm: (token: string, id: number, action: PendingAction) => request<ConfirmationResult>(
    `/conversations/${id}/${confirmationPaths[action.kind]}/${encodeURIComponent(action.confirmation_id)}/confirm`,
    { method: 'POST', token },
  ),
  followUp: (token: string, id: number, action: FollowUpAction, onProgress: (event: AgentProgress) => void) => requestStream<ConfirmationFollowUp>(
    `/conversations/${id}/${confirmationPaths[action.kind]}/${encodeURIComponent(action.confirmation_id)}/follow-up/stream`,
    { method: 'POST', token }, onProgress,
  ),
}
