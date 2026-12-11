import { ClipboardCheck, Globe2, LoaderCircle, Package, Wallet } from 'lucide-react'
import type { PendingAction, ConfirmationResult, FollowUpAction } from './api'
import type { SavedAction } from './storage'

const money = new Intl.NumberFormat('zh-CN')
const statuses: Record<ConfirmationResult['status'], string> = {
  awaiting_confirmation: '待确认', pending: '处理中', succeeded: '已办理', failed: '办理失败',
  unknown: '待核实', already_configured: '已生效', insufficient_balance: '余额不足',
}

function actionInfo(action: PendingAction) {
  switch (action.kind) {
    case 'recharge':
      return { icon: Wallet, title: '话费充值', amount: action.amount, detail: `充值号码尾号 ${action.phone_tail}` }
    case 'roaming':
      return { icon: Globe2, title: action.enabled ? '开通国际漫游' : '关闭国际漫游', amount: null, detail: `线路 ${action.line_id}` }
    case 'package':
      return { icon: Package, title: action.previous_package_id ? '更换套餐' : '办理套餐', amount: action.amount,
        detail: action.previous_package_id ? `${action.previous_package_id} 更换为 ${action.package_id}` : `套餐 ${action.package_id}` }
  }
}

interface PanelProps {
  actions: SavedAction[]
  confirming: string | null
  followingUp: string | null
  error: { id: string; message: string } | null
  followUpError: { id: string; message: string } | null
  disabled: boolean
  onConfirm: (action: PendingAction) => void
  onFollowUp: (action: FollowUpAction) => void
  onCompose: (message: string) => void
}

export function ConfirmationPanel({
  actions, confirming, followingUp, error, followUpError, disabled, onConfirm, onFollowUp, onCompose,
}: PanelProps) {
  const cards = actions.map((entry, index) => ({ entry, index })).reverse()
  const lastPackage = cards.find(({ entry }) => entry.action.kind === 'package')?.entry.action.confirmation_id
  return (
    <aside className="confirmation-panel" aria-labelledby="confirmation-title">
      <div className="panel-title"><ClipboardCheck size={20} /><h2 id="confirmation-title">业务办理</h2></div>
      {actions.length === 0 && (
        <div className="panel-empty"><span><ClipboardCheck size={23} /></span><p>暂无待确认业务</p></div>
      )}
      <div className="confirmation-list">
        {cards.map(({ entry: { action, result, followUpPending }, index }) => {
          const id = action.confirmation_id
          const info = actionInfo(action)
          const status = result?.status ?? 'awaiting_confirmation'
          if (action.kind === 'package' && status === 'insufficient_balance' && id !== lastPackage) return null
          const running = confirming === id
          const retryable = status === 'unknown' || status === 'pending'
          const showRecovery = action.kind === 'package' && status === 'insufficient_balance' && id === lastPackage
          const recharged = showRecovery && actions.slice(index + 1).some(
            (entry) => entry.action.kind === 'recharge' && entry.result?.status === 'succeeded',
          )
          return (
            <article className="confirmation-card" key={id} aria-label={info.title}>
              <div className="confirmation-heading">
                <span className="confirmation-icon"><info.icon size={18} /></span>
                <h3>{info.title}</h3>
              </div>
              <span className={`action-status status-${status}`}>{statuses[status]}</span>
              <p className="confirmation-detail">{info.detail}</p>
              {info.amount !== null && <p className="confirmation-amount">{money.format(info.amount)}<small> 元</small></p>}
              {result && <p className="confirmation-result" role="status">{result.message}</p>}
              {error?.id === id && <p role="alert" className="form-error">{error.message}</p>}
              {followUpError?.id === id && <p role="alert" className="form-error">{followUpError.message}</p>}
              {(status === 'awaiting_confirmation' || retryable) && (
                <button type="button" className="primary-button action-button" disabled={disabled || confirming !== null}
                  onClick={() => onConfirm(action)}>
                  {running && <LoaderCircle className="spinner" size={16} />}
                  {running ? '正在提交…' : retryable ? '重试确认' : `确认${info.title}`}
                </button>
              )}
              {(action.kind === 'recharge' || action.kind === 'package') && followUpPending && followingUp !== id && (
                <button type="button" className="secondary-button action-button" disabled={disabled || confirming !== null}
                  onClick={() => onFollowUp(action)}>重试跟进</button>
              )}
              {showRecovery && (
                <button type="button" className="secondary-button action-button" disabled={disabled || confirming !== null}
                  onClick={() => onCompose(recharged ? '继续办理刚才的套餐' : result?.shortfall
                    ? `为继续办理刚才的套餐，帮我给当前号码充值 ${result.shortfall} 元`
                    : '我想充值，以便继续办理刚才的套餐')}>
                  {recharged ? '继续办理套餐' : '去聊天充值'}
                </button>
              )}
            </article>
          )
        })}
      </div>
    </aside>
  )
}
