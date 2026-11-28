import type { Connection, Demand, Supply, User } from '../types'

interface Props {
  currentUser: User
  connections: Connection[]
  demands: Demand[]
  supplies: Supply[]
  paidIds: string[]
  onMessage: (connectionId: string, supplierId: string) => void
  onPay: (connectionId: string) => void
}

export default function Connections({ currentUser, connections, demands, supplies, paidIds, onMessage, onPay }: Props) {
  const mine = connections.filter((c) => {
    const demand = demands.find((d) => d.id === c.demandId)
    return demand?.buyerId === currentUser.id
  })

  if (!mine.length) {
    return (
      <div className="page">
        <div className="card empty-state">
          <h2>暂无意向单</h2>
          <p className="hint">从「发布需求」开始：发布需求 → 查看 AI 匹配 → 勾选供应商 → 建立连接，即可在这里看到意向单并私信供应商。</p>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      <div className="demo-tip">意向单 = 撮合完成的落地凭证。点击供应商所在行的「私信」即可与对方沟通；切换到对应供应商账号可查看并回复。</div>
      {mine.map((c) => {
        const demand = demands.find((d) => d.id === c.demandId)
        const items = c.supplyIds
          .map((id) => supplies.find((s) => s.id === id))
          .filter((s): s is Supply => Boolean(s))
        const total = items.reduce((sum, s) => sum + s.price * (demand?.quantity || 1), 0)
        return (
          <section className="card connection-card" key={c.id}>
            <div className="connection-head">
              <h2>
                意向单 {c.id}
                <span className="badge success">{c.status}</span>
                {paidIds.includes(c.id) && <span className="badge success">已支付（演示）</span>}
              </h2>
              <span className="hint">需求 {c.demandId}</span>
            </div>
            <p>
              {demand ? `${demand.product} × ${demand.quantity} · 收货地 ${demand.deliveryAddress || '未填写'}` : '需求信息缺失'}
            </p>
            {c.skippedCategories && c.skippedCategories.length > 0 && (
              <p className="hint">暂不购入品类：{c.skippedCategories.join('、')}</p>
            )}
            <table className="table">
              <thead>
                <tr>
                  <th>供应商</th>
                  <th>品类</th>
                  <th>规格</th>
                  <th>单价</th>
                  <th>交期</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {items.map((s) => (
                  <tr key={s.id}>
                    <td>
                      {s.supplierId} <span className="supply-id">{s.id}</span>
                    </td>
                    <td>{s.category}</td>
                    <td>{s.specs}</td>
                    <td>¥{s.price}</td>
                    <td>{s.leadTime} 天</td>
                    <td>
                      <button className="secondary-btn" onClick={() => onMessage(c.id, s.supplierId)}>
                        私信
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="connection-footer">
              <p className="connection-total">预估货款合计：¥{total.toLocaleString()}</p>
              {paidIds.includes(c.id) ? (
                <button className="primary-btn" disabled>
                  已支付
                </button>
              ) : (
                <button className="primary-btn" onClick={() => onPay(c.id)}>
                  去支付 →
                </button>
              )}
            </div>
          </section>
        )
      })}
    </div>
  )
}
