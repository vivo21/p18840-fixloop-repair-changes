import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  addOrderPart,
  fetchOrder,
  fetchParts,
  fetchQuote,
  fetchTechnicians,
  updateOrder,
} from "../api";
import {
  LEVEL_LABELS,
  MEMBER_LABELS,
  PRIORITY_LABELS,
  SLA_LABELS,
  STATUS_LABELS,
  errorMessage,
  formatCents,
  formatDateTime,
} from "../labels";
import type { OrderDetail, Part, Quote, Technician } from "../types";

interface OrderDrawerProps {
  orderId: number | null;
  onClose: () => void;
  onUpdated: (message: string) => void;
}

interface PartIntent {
  orderId: number;
  partId: number;
  qty: number;
  key: string;
}

let keyCounter = 0;

function newIdempotencyKey(): string {
  const cryptoObj = globalThis.crypto as Crypto | undefined;
  if (cryptoObj && typeof cryptoObj.randomUUID === "function") {
    return cryptoObj.randomUUID();
  }
  keyCounter += 1;
  return `fixloop-${Date.now()}-${keyCounter}`;
}

export default function OrderDrawer({
  orderId,
  onClose,
  onUpdated,
}: OrderDrawerProps) {
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [parts, setParts] = useState<Part[]>([]);
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  const [loading, setLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [drawerError, setDrawerError] = useState("");
  const [partsError, setPartsError] = useState("");
  const [selectedPartId, setSelectedPartId] = useState("");
  const [qty, setQty] = useState("1");
  const [assignTechId, setAssignTechId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [statusBusy, setStatusBusy] = useState(false);
  const inFlightRef = useRef(false);
  const statusBusyRef = useRef(false);
  const intentRef = useRef<PartIntent | null>(null);

  useEffect(() => {
    if (orderId === null) {
      return;
    }
    let cancelled = false;
    intentRef.current = null;
    inFlightRef.current = false;
    statusBusyRef.current = false;
    setSubmitting(false);
    setStatusBusy(false);
    setLoading(true);
    setDetailError("");
    setDrawerError("");
    setPartsError("");
    Promise.all([
      fetchOrder(orderId),
      fetchQuote(orderId),
      fetchParts(),
      fetchTechnicians(),
    ])
      .then(([detail, quoteData, partData, techData]) => {
        if (cancelled) return;
        setOrder(detail);
        setQuote(quoteData);
        setParts(partData.items);
        setTechnicians(techData.items);
        setSelectedPartId(partData.items[0] ? String(partData.items[0].id) : "");
        setAssignTechId(
          detail.technician
            ? String(detail.technician.id)
            : techData.items.find((item) => item.active)
              ? String(techData.items.find((item) => item.active)?.id)
              : "",
        );
      })
      .catch(() => {
        if (!cancelled) setDetailError("加载工单失败，请稍后重试");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [orderId]);

  if (orderId === null) {
    return null;
  }

  async function refresh(currentId: number) {
    const [detail, quoteData, partData] = await Promise.all([
      fetchOrder(currentId),
      fetchQuote(currentId),
      fetchParts(),
    ]);
    setOrder(detail);
    setQuote(quoteData);
    setParts(partData.items);
  }

  function idempotencyKeyFor(currentOrderId: number, partId: number, quantity: number) {
    const current = intentRef.current;
    if (
      current &&
      current.orderId === currentOrderId &&
      current.partId === partId &&
      current.qty === quantity
    ) {
      return current.key;
    }
    const next: PartIntent = {
      orderId: currentOrderId,
      partId,
      qty: quantity,
      key: newIdempotencyKey(),
    };
    intentRef.current = next;
    return next.key;
  }

  async function handleAddPart() {
    if (!order || inFlightRef.current) return;
    const partId = Number(selectedPartId);
    const quantity = Number(qty);
    if (!partId || !Number.isInteger(quantity) || quantity < 1 || quantity > 99) {
      setPartsError("请输入有效的备件和数量");
      return;
    }
    inFlightRef.current = true;
    setSubmitting(true);
    setPartsError("");
    const key = idempotencyKeyFor(order.id, partId, quantity);
    try {
      await addOrderPart(order.id, { part_id: partId, qty: quantity }, key);
      intentRef.current = null;
      onUpdated("备件已添加");
      await refresh(order.id);
      setQty("1");
    } catch (error) {
      const code = error instanceof ApiError ? error.code : "request_failed";
      setPartsError(errorMessage(code));
    } finally {
      inFlightRef.current = false;
      setSubmitting(false);
    }
  }

  async function handleStatus(target: string) {
    if (!order || statusBusyRef.current) return;
    const payload: Record<string, unknown> = {
      version: order.version,
      status: target,
    };
    if (target === "assigned") {
      if (!assignTechId) {
        setDrawerError("请先选择维修师傅");
        return;
      }
      payload.technician_id = Number(assignTechId);
    }
    statusBusyRef.current = true;
    setStatusBusy(true);
    setDrawerError("");
    try {
      await updateOrder(order.id, payload);
      onUpdated("工单已更新");
      onClose();
    } catch (error) {
      const code = error instanceof ApiError ? error.code : "request_failed";
      setDrawerError(errorMessage(code));
    } finally {
      statusBusyRef.current = false;
      setStatusBusy(false);
    }
  }

  const activeTechnicians = technicians.filter((item) => item.active !== false);

  return (
    <div className="drawer-backdrop">
      <aside
        className="drawer"
        data-testid="detail-drawer"
        role="dialog"
        aria-label="工单详情"
      >
        <header className="drawer-header">
          <div>
            <p className="eyebrow">工单详情</p>
            <h2>{order?.code ?? "正在加载…"}</h2>
          </div>
          <button
            className="button button-ghost"
            data-testid="drawer-close"
            type="button"
            onClick={onClose}
          >
            关闭
          </button>
        </header>

        {loading && !order && (
          <div className="state-box" data-testid="detail-loading">
            正在读取工单…
          </div>
        )}
        {detailError && (
          <div className="state-box state-error" data-testid="detail-error">
            {detailError}
          </div>
        )}

        {order && (
          <div className="drawer-body">
            <section className="drawer-section">
              <h3 data-testid="detail-title">{order.title}</h3>
              <dl className="detail-grid">
                <div>
                  <dt>工单编号</dt>
                  <dd data-testid="detail-code">{order.code}</dd>
                </div>
                <div>
                  <dt>当前状态</dt>
                  <dd data-testid="detail-status">
                    {STATUS_LABELS[order.status]}
                  </dd>
                </div>
                <div>
                  <dt>优先级</dt>
                  <dd data-testid="detail-priority">
                    {PRIORITY_LABELS[order.priority]}
                  </dd>
                </div>
                <div>
                  <dt>客户</dt>
                  <dd data-testid="detail-customer">
                    {order.customer.name} ·{" "}
                    {MEMBER_LABELS[order.customer.member_tier]}
                  </dd>
                </div>
                <div>
                  <dt>维修师傅</dt>
                  <dd data-testid="detail-technician">
                    {order.technician
                      ? `${order.technician.name} · ${LEVEL_LABELS[order.technician.level]}`
                      : "未指派"}
                  </dd>
                </div>
                <div>
                  <dt>工时</dt>
                  <dd data-testid="detail-labor-minutes">
                    {order.labor_minutes} 分钟
                  </dd>
                </div>
                <div>
                  <dt>响应时限</dt>
                  <dd>
                    <span
                      className={`badge badge-sla sla-${order.sla_state ?? "on_track"}`}
                      data-testid="detail-sla-state"
                    >
                      {order.sla_state ? SLA_LABELS[order.sla_state] : "—"}
                    </span>
                  </dd>
                </div>
                <div>
                  <dt>到期时间</dt>
                  <dd data-testid="detail-sla-due">
                    {formatDateTime(order.sla_due_at)}
                  </dd>
                </div>
                <div>
                  <dt>预约时间</dt>
                  <dd data-testid="detail-scheduled">
                    {formatDateTime(order.scheduled_at)}
                  </dd>
                </div>
                <div>
                  <dt>报修时间</dt>
                  <dd>{formatDateTime(order.created_at)}</dd>
                </div>
              </dl>

              <div className="status-actions">
                {order.status === "open" && (
                  <>
                    <select
                      data-testid="detail-technician-select"
                      aria-label="选择维修师傅"
                      value={assignTechId}
                      onChange={(event) => setAssignTechId(event.target.value)}
                    >
                      <option value="">选择维修师傅</option>
                      {activeTechnicians.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name} · {LEVEL_LABELS[item.level]}
                        </option>
                      ))}
                    </select>
                    <button
                      className="button button-primary"
                      data-testid="action-assign"
                      type="button"
                      disabled={statusBusy}
                      onClick={() => handleStatus("assigned")}
                    >
                      派单
                    </button>
                  </>
                )}
                {order.status === "assigned" && (
                  <button
                    className="button button-primary"
                    data-testid="action-start"
                    type="button"
                    disabled={statusBusy}
                    onClick={() => handleStatus("in_progress")}
                  >
                    开始维修
                  </button>
                )}
                {order.status === "in_progress" && (
                  <button
                    className="button button-primary"
                    data-testid="action-complete"
                    type="button"
                    disabled={statusBusy}
                    onClick={() => handleStatus("completed")}
                  >
                    完成维修
                  </button>
                )}
                {order.status !== "completed" && order.status !== "cancelled" && (
                  <button
                    className="button button-danger"
                    data-testid="action-cancel"
                    type="button"
                    disabled={statusBusy}
                    onClick={() => handleStatus("cancelled")}
                  >
                    取消工单
                  </button>
                )}
              </div>
              <div className="error-text" data-testid="drawer-error" role="alert">
                {drawerError}
              </div>
            </section>

            <section className="drawer-section">
              <h3>备件清单</h3>
              <ul className="parts-list">
                {order.parts.length === 0 && (
                  <li className="parts-empty">尚未使用备件</li>
                )}
                {order.parts.map((line) => (
                  <li key={line.line_id} data-testid="part-line">
                    <span className="part-name">{line.name}</span>
                    <span>× {line.qty}</span>
                    <span>{formatCents(line.line_total_cents)}</span>
                  </li>
                ))}
              </ul>

              <div className="add-part-row">
                <select
                  data-testid="add-part-select"
                  aria-label="选择备件"
                  value={selectedPartId}
                  onChange={(event) => setSelectedPartId(event.target.value)}
                >
                  {parts.map((part) => (
                    <option key={part.id} value={part.id}>
                      {part.name}（可用 {part.available_qty ?? part.stock_qty}）
                    </option>
                  ))}
                </select>
                <input
                  data-testid="add-part-qty"
                  aria-label="备件数量"
                  type="number"
                  min={1}
                  max={99}
                  value={qty}
                  onChange={(event) => setQty(event.target.value)}
                />
                <button
                  className="button button-primary"
                  data-testid="add-part-submit"
                  type="button"
                  disabled={submitting}
                  onClick={handleAddPart}
                >
                  添加备件
                </button>
              </div>
              <div className="error-text" data-testid="parts-error" role="alert">
                {partsError}
              </div>
            </section>

            <section className="drawer-section">
              <h3>费用预估</h3>
              {quote && (
                <div className="quote-list">
                  <div className="quote-row">
                    <span>备件费</span>
                    <span data-testid="quote-parts">
                      {formatCents(quote.parts_cents)}
                    </span>
                  </div>
                  <div className="quote-row">
                    <span>工时费</span>
                    <span data-testid="quote-labor">
                      {formatCents(quote.labor_cents)}
                    </span>
                  </div>
                  <div className="quote-row quote-discount">
                    <span>会员优惠</span>
                    <span data-testid="quote-member-discount">
                      {formatCents(quote.member_discount_cents ?? 0)}
                    </span>
                  </div>
                  <div className="quote-row quote-discount">
                    <span>优惠券抵扣</span>
                    <span data-testid="quote-coupon">
                      {formatCents(quote.coupon_discount_cents ?? 0)}
                    </span>
                  </div>
                  <div className="quote-row quote-total">
                    <span>合计</span>
                    <span data-testid="quote-total">
                      {formatCents(quote.total_cents)}
                    </span>
                  </div>
                  <div className="quote-lock" data-testid="quote-locked">
                    {quote.locked ? "价格已锁定" : ""}
                  </div>
                </div>
              )}
            </section>
          </div>
        )}
      </aside>
    </div>
  );
}
