import { useEffect, useMemo, useRef, useState } from "react";
import { fetchOrders } from "./api";
import Filters from "./components/Filters";
import OrderDrawer from "./components/OrderDrawer";
import OrdersTable from "./components/OrdersTable";
import SummaryCards from "./components/SummaryCards";
import type { OrderPage, OrderStatus, OrderSummary } from "./types";

const EMPTY_SUMMARY: OrderSummary = {
  total: 0,
  by_status: {
    open: 0,
    assigned: 0,
    in_progress: 0,
    completed: 0,
    cancelled: 0,
  },
};

export default function App() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<OrderStatus | "">("");
  const [priority, setPriority] = useState("");
  const [slaState, setSlaState] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize] = useState(8);
  const [data, setData] = useState<OrderPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [toast, setToast] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const requestSeq = useRef(0);

  useEffect(() => {
    const seq = requestSeq.current + 1;
    requestSeq.current = seq;
    setLoading(true);
    setError("");
    fetchOrders({
      search: search || undefined,
      status: status || undefined,
      priority: priority ? Number(priority) : undefined,
      sla_state: slaState || undefined,
      page,
      page_size: pageSize,
    })
      .then((result) => {
        if (seq !== requestSeq.current) return;
        setData(result);
        setLoading(false);
      })
      .catch(() => {
        if (seq !== requestSeq.current) return;
        setError("加载失败，请稍后重试");
        setLoading(false);
      });
  }, [search, status, priority, slaState, page, pageSize, refreshKey]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 4000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const orders = data?.items ?? [];
  const summary = useMemo(() => data?.summary ?? EMPTY_SUMMARY, [data]);

  function handlePage(next: number) {
    if (!data || next < 1 || next > data.total_pages) return;
    setPage(next);
  }

  function handleUpdated(message: string) {
    setToast(message);
    setRefreshKey((value) => value + 1);
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <p className="eyebrow">上门维修调度工作台</p>
          <h1>FixLoop 维修工单台</h1>
          <p className="header-copy">
            查看报修工单、分派维修师傅、登记备件与费用，并跟进每一次上门服务。
          </p>
        </div>
        <div className="header-meta" aria-label="数据说明">
          <span className="meta-dot" aria-hidden="true" />
          <span>演示数据 · 共 {data?.total ?? 0} 条匹配工单</span>
        </div>
      </header>

      <main className="app-main">
        <SummaryCards summary={summary} />
        <section className="panel">
          <Filters
            searchInput={searchInput}
            status={status}
            priority={priority}
            slaState={slaState}
            onSearchInputChange={setSearchInput}
            onSearchSubmit={() => {
              setSearch(searchInput.trim());
              setPage(1);
            }}
            onStatusChange={(value) => {
              setStatus(value);
              setPage(1);
            }}
            onPriorityChange={(value) => {
              setPriority(value);
              setPage(1);
            }}
            onSlaChange={(value) => {
              setSlaState(value);
              setPage(1);
            }}
            onReset={() => {
              setSearchInput("");
              setSearch("");
              setStatus("");
              setPriority("");
              setSlaState("");
              setPage(1);
            }}
          />

          <div className="panel-heading">
            <div>
              <h2>工单列表</h2>
              <p>按创建时间倒序排列，点击任意一行查看详情</p>
            </div>
            {loading && orders.length > 0 && (
              <span className="refreshing" data-testid="refreshing">
                正在刷新…
              </span>
            )}
          </div>

          <OrdersTable
            orders={orders}
            loading={loading}
            error={error}
            onOpen={(order) => setSelectedId(order.id)}
          />

          {!error && (
            <nav className="pagination" aria-label="分页">
              <p className="pagination-summary" data-testid="pagination-summary">
                共 {data?.total ?? 0} 条，第 {data?.page ?? 1} /{" "}
                {data?.total_pages ?? 0} 页
              </p>
              <div className="pagination-actions">
                <button
                  className="button button-ghost"
                  data-testid="page-prev"
                  type="button"
                  disabled={!data || data.page <= 1}
                  onClick={() => handlePage((data?.page ?? 1) - 1)}
                >
                  上一页
                </button>
                <button
                  className="button button-ghost"
                  data-testid="page-next"
                  type="button"
                  disabled={!data || data.page >= data.total_pages}
                  onClick={() => handlePage((data?.page ?? 1) + 1)}
                >
                  下一页
                </button>
              </div>
            </nav>
          )}
        </section>
      </main>

      <OrderDrawer
        orderId={selectedId}
        onClose={() => setSelectedId(null)}
        onUpdated={handleUpdated}
      />

      {toast && (
        <div className="toast" data-testid="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}
