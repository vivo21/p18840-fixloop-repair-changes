import type { OrderSummary } from "../types";

export default function SummaryCards({ summary }: { summary: OrderSummary }) {
  const cards: Array<{ key: keyof OrderSummary["by_status"]; label: string }> = [
    { key: "open", label: "待处理" },
    { key: "assigned", label: "已派单" },
    { key: "in_progress", label: "维修中" },
    { key: "completed", label: "已完成" },
    { key: "cancelled", label: "已取消" },
  ];

  return (
    <section className="summary-grid" aria-label="工单概览">
      <article className="summary-card summary-card-total">
        <span className="summary-label">全部工单</span>
        <strong className="summary-value" data-testid="summary-total">
          {summary.total}
        </strong>
      </article>
      {cards.map((card) => (
        <article className="summary-card" key={card.key}>
          <span className="summary-label">{card.label}</span>
          <strong className="summary-value" data-testid={`summary-${card.key}`}>
            {summary.by_status[card.key] ?? 0}
          </strong>
        </article>
      ))}
    </section>
  );
}
