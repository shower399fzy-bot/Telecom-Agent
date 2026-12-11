import { AlertCircle, CircleHelp, Globe2, LoaderCircle, LogOut, Menu, MessageCircle, Package, Plus, Send, Wallet, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ApiError, api } from './api'
import type { AgentProgress, ChatResponse, FollowUpAction, Message, PendingAction } from './api'
import { AgentProgressLog } from './AgentProgressLog'
import { ConfirmationPanel } from './ConfirmationPanel'
import { Brand, Login } from './Login'
import { getSession, getWorkspace, removeSession, saveSession, saveWorkspace, syncConversations } from './storage'
import type { SavedAction, SavedConversation, Session } from './storage'

interface DisplayMessage extends Message {
  progress?: AgentProgress[]
}

const untitled = '新会话'
const suggestions = [
  { icon: Wallet, title: '查余额', question: '我的话费余额还有多少？' },
  { icon: Package, title: '查套餐', question: '我现在用的是什么套餐？' },
  { icon: MessageCircle, title: '选套餐', question: '现在有哪些套餐可以办理？' },
  { icon: Globe2, title: '查漫游', question: '我的国际漫游开通了吗？' },
]

function mergeActions(current: SavedAction[], response: ChatResponse): SavedAction[] {
  const next: PendingAction[] = []
  if (response.recharge_confirmation) next.push({ kind: 'recharge', ...response.recharge_confirmation })
  if (response.roaming_confirmation) next.push({ kind: 'roaming', ...response.roaming_confirmation })
  if (response.package_confirmation) next.push({ kind: 'package', ...response.package_confirmation })
  return [...current, ...next.filter((action) => !current.some(
    (entry) => entry.action.confirmation_id === action.confirmation_id,
  )).map((action) => ({ action }))]
}

function conversationTitle(question: string) {
  const text = Array.from(question.replace(/\s+/g, ' '))
  return text.length > 25 ? `${text.slice(0, 25).join('')}…` : text.join('')
}

function Workspace({ session, onLogout }: { session: Session; onLogout: (expired?: boolean) => void }) {
  const { token, user } = session
  const [data, setData] = useState(() => getWorkspace(user.phone_number))
  const initialWorkspace = useRef(data)
  const [messages, setMessages] = useState<DisplayMessage[]>([])
  const [liveProgress, setLiveProgress] = useState<AgentProgress[]>([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState<'history' | 'create' | 'chat' | null>('history')
  const [confirming, setConfirming] = useState<string | null>(null)
  const [followingUp, setFollowingUp] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<{ id: string; message: string } | null>(null)
  const [followUpError, setFollowUpError] = useState<{ id: string; message: string } | null>(null)
  const [menuOpen, setMenuOpen] = useState(false)
  const composer = useRef<HTMLTextAreaElement>(null)
  const latest = useRef<HTMLDivElement>(null)
  const active = data.conversations.find((item) => item.id === data.activeId)
  const locked = busy !== null || confirming !== null || followingUp !== null

  const reportError = useCallback((reason: unknown, confirmationId?: string) => {
    if (reason instanceof ApiError && reason.status === 401) {
      onLogout(true)
      return
    }
    const message = reason instanceof Error ? reason.message : '操作失败，请稍后重试。'
    if (confirmationId) setActionError({ id: confirmationId, message })
    else setError(message)
  }, [onLogout])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    async function loadConversations() {
      const summaries = await api.listConversations(token, signal)
      if (signal.aborted) return
      const workspace = syncConversations(initialWorkspace.current, summaries)
      setData(workspace)
      if (workspace.activeId !== null) {
        const history = await api.messages(token, workspace.activeId, signal)
        if (!signal.aborted) setMessages(history)
      }
    }
    loadConversations().catch((reason: unknown) => {
      if (!controller.signal.aborted) reportError(reason)
    }).finally(() => {
      if (!controller.signal.aborted) setBusy(null)
    })
    return () => controller.abort()
  }, [token, reportError])

  useEffect(() => saveWorkspace(user.phone_number, data), [user.phone_number, data])
  useEffect(() => {
    if (messages.length > 0) latest.current?.scrollIntoView({ block: 'end' })
  }, [messages, busy, followingUp, liveProgress.length])

  function startProgress() {
    const events: AgentProgress[] = []
    setLiveProgress([])
    return {
      events,
      record(event: AgentProgress) {
        events.push(event)
        setLiveProgress([...events])
      },
    }
  }

  function compose(text: string) {
    setDraft(text)
    requestAnimationFrame(() => composer.current?.focus())
  }

  async function openConversation() {
    const conversation = await api.createConversation(token)
    const saved: SavedConversation = { ...conversation, title: untitled, actions: [] }
    setData((previous) => ({ activeId: saved.id, conversations: [saved, ...previous.conversations] }))
    setMessages([])
    setLiveProgress([])
    return saved.id
  }

  async function newConversation() {
    if (locked) return
    setMenuOpen(false)
    setBusy('create')
    setError(null)
    setActionError(null)
    setFollowUpError(null)
    try {
      await openConversation()
      compose('')
    } catch (reason) {
      reportError(reason)
    } finally {
      setBusy(null)
    }
  }

  async function selectConversation(id: number) {
    if (locked) return
    setMenuOpen(false)
    setBusy('history')
    setError(null)
    setActionError(null)
    setFollowUpError(null)
    setDraft('')
    setMessages([])
    setLiveProgress([])
    setData((previous) => ({ ...previous, activeId: id }))
    try {
      setMessages(await api.messages(token, id))
    } catch (reason) {
      reportError(reason)
    } finally {
      setBusy(null)
    }
  }

  async function sendMessage() {
    const question = draft.trim()
    if (!question || locked) return
    setBusy('chat')
    setError(null)
    const progress = startProgress()
    try {
      const id = active?.id ?? await openConversation()
      setData((previous) => {
        const conversation = previous.conversations.find((item) => item.id === id)
        if (!conversation) return previous
        const title = conversation.title === untitled && !messages.some((message) => message.role === 'user')
          ? conversationTitle(question) : conversation.title
        return { ...previous, conversations: [{ ...conversation, title }, ...previous.conversations.filter((item) => item.id !== id)] }
      })
      const timestamp = new Date().toISOString()
      setMessages((previous) => [...previous, { id: `user-${timestamp}`, created_at: timestamp, role: 'user', content: question }])
      setDraft('')
      const response = await api.chat(token, id, question, progress.record)
      setMessages((previous) => [...previous, {
        id: response.run_id, created_at: new Date().toISOString(), role: 'assistant',
        content: response.answer, progress: progress.events,
      }])
      setLiveProgress([])
      setData((previous) => ({ ...previous, conversations: previous.conversations.map((item) => (
        item.id === id ? { ...item, actions: mergeActions(item.actions, response) } : item
      )) }))
    } catch (reason) {
      reportError(reason)
    } finally {
      setBusy(null)
      requestAnimationFrame(() => composer.current?.focus())
    }
  }

  function updateAction(conversationId: number, confirmationId: string, change: Pick<SavedAction, 'result' | 'followUpPending'>) {
    setData((previous) => ({ ...previous, conversations: previous.conversations.map((item) => (
      item.id !== conversationId ? item : { ...item, actions: item.actions.map((entry) => (
        entry.action.confirmation_id === confirmationId ? { ...entry, ...change } : entry
      )) }
    )) }))
  }

  async function followUpConfirmation(conversationId: number, action: FollowUpAction) {
    const id = action.confirmation_id
    setFollowingUp(id)
    setFollowUpError(null)
    const progress = startProgress()
    try {
      const { result, message } = await api.followUp(token, conversationId, action, progress.record)
      updateAction(conversationId, id, { result, followUpPending: false })
      setMessages((previous) => previous.some((item) => item.id === message.id)
        ? previous : [...previous, { ...message, progress: progress.events }])
      setLiveProgress([])
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) onLogout(true)
      else setFollowUpError({ id, message: '跟进回复暂未生成，可以单独重试。' })
    } finally {
      setFollowingUp(null)
    }
  }

  async function confirm(action: PendingAction) {
    if (!active || locked) return
    const id = action.confirmation_id
    setConfirming(id)
    setActionError(null)
    try {
      const result = await api.confirm(token, active.id, action)
      const followUpPending = action.kind === 'recharge' || action.kind === 'package'
      updateAction(active.id, id, { result, followUpPending })
      if (followUpPending) {
        setConfirming(null)
        await followUpConfirmation(active.id, action)
      }
    } catch (reason) {
      reportError(reason, id)
    } finally {
      setConfirming(null)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void sendMessage()
  }

  function composerKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void sendMessage()
    }
  }

  return (
    <div className="workspace">
      {menuOpen && <button type="button" className="sidebar-backdrop" aria-label="收起会话列表" onClick={() => setMenuOpen(false)} />}
      <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`} aria-label="客服会话导航">
        <div className="sidebar-brand"><Brand /><button type="button" className="icon-button sidebar-close" aria-label="收起会话列表" onClick={() => setMenuOpen(false)}><X size={19} /></button></div>
        <button type="button" className="new-conversation" onClick={() => void newConversation()} disabled={locked}>
          {busy === 'create' ? <LoaderCircle size={19} className="spinner" /> : <Plus size={20} />} 新建会话
        </button>
        <nav className="conversation-nav" aria-label="账号最近会话">
          <h2>最近会话</h2>
          {data.conversations.length === 0 && <p className="sidebar-empty">{busy === 'history' ? '正在读取会话…' : '暂无会话'}</p>}
          {data.conversations.map((item) => (
            <button key={item.id} className={`conversation-item ${active?.id === item.id ? 'selected' : ''}`}
              type="button" disabled={locked} aria-current={active?.id === item.id ? 'true' : undefined}
              onClick={() => void selectConversation(item.id)} title={item.title}>
              <MessageCircle size={17} /><span>{item.title}</span>
            </button>
          ))}
        </nav>
        <div className="account">
          <span className="account-avatar" aria-hidden="true">{user.name.slice(0, 1)}</span>
          <div className="account-label"><strong>{user.name}</strong><small>尾号 {user.phone_number.slice(-4)}</small></div>
          <button type="button" className="icon-button logout" aria-label="退出登录" title="退出登录"
            disabled={locked} onClick={() => onLogout()}><LogOut size={19} /></button>
        </div>
      </aside>

      <main className="chat-area">
        <header className="chat-header">
          <button type="button" className="icon-button menu-toggle" aria-label="打开会话列表" onClick={() => setMenuOpen(true)}><Menu size={22} /></button>
          <div><h1>客服助手</h1>{active && <span className="header-meta">会话 {active.id}</span>}</div>
          {(active?.actions.length ?? 0) > 0 && <a className="mobile-actions-link" href="#confirmation-title">业务办理</a>}
        </header>

        <div className="messages" role="log" aria-label="聊天消息" aria-live="polite">
          {busy === 'history' ? <p className="inline-loading"><LoaderCircle size={18} className="spinner" /> 正在读取会话…</p> : (
            messages.length === 0 && (
              <div className="welcome">
                <span className="welcome-mark"><MessageCircle size={30} strokeWidth={1.6} /></span>
                <h2>你好，{user.name}</h2>
                <p>想查询或办理什么业务？</p>
                <div className="suggestions">
                  {suggestions.map((item) => (
                    <button type="button" key={item.title} disabled={locked} onClick={() => compose(item.question)}>
                      <item.icon size={19} /><span>{item.title}</span>
                    </button>
                  ))}
                </div>
              </div>
            )
          )}
          {messages.map((message) => {
            if (message.role !== 'user' && message.role !== 'assistant') return null
            return (
              <article className={`message-row message-${message.role}`} key={message.id}>
                {message.role === 'assistant' && <span className="message-avatar" aria-hidden="true"><MessageCircle size={18} /></span>}
                <div className="message-body">
                  {message.role === 'assistant' && <div className="message-label">客服助手</div>}
                  {message.progress && <AgentProgressLog events={message.progress} />}
                  <div className="bubble">
                    {message.role === 'user' ? message.content : (
                      <Markdown skipHtml remarkPlugins={[remarkGfm]} components={{
                        table: ({ children }) => <div className="table-scroll"><table>{children}</table></div>,
                      }}>{message.content}</Markdown>
                    )}
                  </div>
                </div>
              </article>
            )
          })}
          {(busy === 'chat' || followingUp !== null || liveProgress.length > 0) && (
            <div className="live-progress">
              <AgentProgressLog events={liveProgress} running={
                followingUp !== null ? '客服助手正在跟进办理结果…' : busy === 'chat' ? '客服助手正在处理…' : undefined
              } />
            </div>
          )}
          <div ref={latest} />
        </div>

        <div className="composer-area">
          {error && <div className="chat-error" role="alert"><AlertCircle size={18} />{error}</div>}
          <form className="composer" onSubmit={submit}>
            <label htmlFor="chat-input" className="sr-only">输入消息</label>
            <textarea ref={composer} id="chat-input" rows={2} placeholder="输入你的问题…" value={draft}
              onChange={(event) => setDraft(event.target.value)} onKeyDown={composerKey} disabled={busy === 'history' || busy === 'create'} />
            <button type="submit" className="primary-button send-button" disabled={!draft.trim() || locked}><Send size={17} />发送</button>
          </form>
          <p className="composer-hint"><CircleHelp size={14} /> Enter 发送，Shift + Enter 换行</p>
        </div>
      </main>

      <ConfirmationPanel actions={active?.actions ?? []} confirming={confirming} followingUp={followingUp}
        error={actionError} followUpError={followUpError} disabled={busy !== null || followingUp !== null}
        onConfirm={(action) => void confirm(action)} onCompose={compose}
        onFollowUp={(action) => { if (active && !locked) void followUpConfirmation(active.id, action) }} />
    </div>
  )
}

export default function App() {
  const [session, setSession] = useState(getSession)
  const [checkingSession, setCheckingSession] = useState(session !== null)
  const [notice, setNotice] = useState<string | null>(null)
  const savedToken = useRef(session?.token)

  const logout = useCallback((expired = false) => {
    removeSession()
    setSession(null)
    setNotice(expired ? '登录已失效，请重新登录。' : null)
  }, [])

  useEffect(() => {
    const token = savedToken.current
    if (!token) return
    const controller = new AbortController()
    api.me(token, controller.signal).then((user) => {
      setSession((current) => current?.token === token ? { ...current, user } : current)
    }).catch((reason: unknown) => {
      if (!controller.signal.aborted && reason instanceof ApiError && reason.status === 401) logout(true)
    }).finally(() => {
      if (!controller.signal.aborted) setCheckingSession(false)
    })
    return () => controller.abort()
  }, [logout])

  function login(next: Session) {
    setNotice(null)
    saveSession(next)
    setSession(next)
  }

  if (checkingSession) return <main className="restore-screen"><Brand /><p className="inline-loading"><LoaderCircle size={18} className="spinner" /> 正在恢复登录…</p></main>
  if (!session) return <Login onLogin={login} notice={notice} />
  return <Workspace key={session.user.phone_number} session={session} onLogout={logout} />
}
