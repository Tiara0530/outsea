import { formatMoney, statusLabel } from '../lib/format'
import type { Connection, Demand, User } from '../types'
import { downloadOrder } from '../lib/orderTools'
import { connectionTotal } from '../lib/connection'
import { supplierLabel } from '../mock/data'

interface Props {
  currentUser: User
  connections: Connection[]
  demands: Demand[]
  onMessage: (connectionId: string, supplierId: string) => void
  onPay: (connectionId: string) => void
}

export default function Connections({ currentUser, connections, demands, onMessage, onPay }: Props) {
  const mine = connections.filter((connection) => {
    const demand = demands.find((item) => item.id === connection.demandId)
    return demand ? demand.buyerId === currentUser.id : connection.buyerId === currentUser.id
  })

  if (!mine.length) {
    return (
      <div className="page">
        <div className="card empty-state">
          <h2>暂无意向单</h2>
          <p className="hint">
            从「发布需求」开始：发布需求 → 查看 AI 匹配 → 勾选供应商 → 建立连接，即可在这里看到意向单并私信供应商。
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      <div className="demo-tip">
        意向单 = 撮合完成的落地凭证。金额为建单时的价格快照，供应商后续改价不影响历史单；点击供应商所在行的「私信」即可与对方沟通。
      </div>
      {mine.map((connection) => {
        const demand = demands.find((item) => item.id === connection.demandId)
        const items = connection.items || []
        const total = connectionTotal(connection)
        return (
          <section className="card connection-card" key={connection.id}>
            <div className="connection-head">
              <h2>
                意向单 {connection.id}
                <span className={`badge ${connection.status === 'paid' ? 'success' : 'recommend'}`}>
                  {statusLabel(connection.status)}
                </span>
              </h2>
              <span className="hint">需求 {connection.demandId}</span>
              <button className="secondary-btn" onClick={() => downloadOrder(connection)}>导出明细 CSV</button>
            </div>
            <p>
              {demand
                ? `${demand.product} · 收货地 ${demand.deliveryAddress || '未填写'}`
                : `需求 ${connection.demandId} · 共 ${items.length} 条供给`}
            </p>
            {connection.skippedCategories?.length > 0 && (
              <p className="hint">暂不购入品类：{connection.skippedCategories.join('、')}</p>
            )}
            <table className="table">
              <thead>
                <tr>
                  <th>供应商</th>
                  <th>品类</th>
                  <th>规格</th>
                  <th>单价</th>
                  <th>数量</th>
                  <th>小计</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.supplyId}>
                    <td data-label="供应商">
                      {supplierLabel(item.supplierId)} <span className="supply-id">{item.supplyId}</span>
                    </td>
                    <td data-label="品类">{item.category}</td>
                    <td data-label="规格">{item.specs}</td>
                    <td data-label="单价">{formatMoney(item.unitPrice)}</td>
                    <td data-label="数量">{item.quantity}</td>
                    <td data-label="小计">{formatMoney(item.subtotal)}</td>
                    <td data-label="联系">
                      <button
                        className="secondary-btn"
                        onClick={() => onMessage(connection.id, item.supplierId)}
                      >
                        私信
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="connection-footer">
              <p className="connection-total">预估货款合计：{formatMoney(total)}</p>
              {connection.status === 'paid' ? (
                <div className="paid-hint">
                  <span className="badge success">已支付</span>
                  <span className="hint">
                    {connection.paymentMethod || '模拟支付'} · 流水号 {connection.txnNo}
                  </span>
                </div>
              ) : connection.status === 'connected' ? (
                <button className="primary-btn" onClick={() => onPay(connection.id)}>
                  去支付 →
                </button>
              ) : null}
            </div>
          </section>
        )
      })}
    </div>
  )
}
