import {
  LEVEL_LABELS,
  PRIORITY_LABELS,
  SLA_LABELS,
  STATUS_LABELS,
  formatDateTime,
} from "../labels";
import type { OrderListItem } from "../types";

interface OrdersTableProps {
  orders: OrderListItem[];
  loading: boolean;
  error: string;
  onOpen: (order: OrderListItem) => void;
}

export default function OrdersTable({
  orders,
  loading,
  error,
  onOpen,
}: OrdersTableProps) {
  if (error) {
    return (
      <div className="state-box state-error" data-testid="error-state">
        {error}
      </div>
    );
  }
  if (loading && orders.length === 0) {
    return (
      <div className="state-box" data-testid="loading-state">
        正在加载工单…
      </div>
    );
  }
  if (orders.length === 0) {
    return (
      <div className="state-box" data-testid="empty-state">
        没有符合条件的工单
      </div>
    );
  }
  return (
    <div className="table-wrap">
      <table className="order-table">
        <thead>
          <tr>
            <th>工单</th>
            <th>客户</th>
            <th>状态</th>
            <th>优先级</th>
            <th>响应时限</th>
            <th>维修师傅</th>
            <th>创建时间</th>
          </tr>
        </thead>
        <tbody>
          {orders.map((order) => (
            <tr
              key={order.id}
              data-testid="order-row"
              className="order-row"
              onClick={() => onOpen(order)}
            >
              <td>
                <div className="order-main">
                  <span className="order-code" data-testid="order-code">
                    {order.code}
                  </span>
                  <span className="order-title">{order.title}</span>
                  <span className="order-appliance">{order.appliance}</span>
                </div>
              </td>
              <td>{order.customer.name}</td>
              <td>
                <span
                  className={`badge badge-status badge-${order.status}`}
                  data-testid="order-status"
                >
                  {STATUS_LABELS[order.status]}
                </span>
              </td>
              <td>
                <span
                  className={`badge badge-priority priority-${order.priority}`}
                  data-testid="order-priority"
                >
                  {PRIORITY_LABELS[order.priority]}
                </span>
              </td>
              <td>
                <div className="sla-cell">
                  <span
                    className={`badge badge-sla sla-${order.sla_state ?? "on_track"}`}
                    data-testid="order-sla"
                  >
                    {order.sla_state ? SLA_LABELS[order.sla_state] : "—"}
                  </span>
                  <span className="sla-due" data-testid="order-sla-due">
                    {order.sla_due_at ? formatDateTime(order.sla_due_at) : "—"}
                  </span>
                </div>
              </td>
              <td>
                {order.technician
                  ? `${order.technician.name} · ${LEVEL_LABELS[order.technician.level]}`
                  : "未指派"}
              </td>
              <td>{formatDateTime(order.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
