import type { OrderStatus } from "../types";

interface FiltersProps {
  searchInput: string;
  status: OrderStatus | "";
  priority: string;
  slaState: string;
  onSearchInputChange: (value: string) => void;
  onSearchSubmit: () => void;
  onStatusChange: (value: OrderStatus | "") => void;
  onPriorityChange: (value: string) => void;
  onSlaChange: (value: string) => void;
  onReset: () => void;
}

export default function Filters({
  searchInput,
  status,
  priority,
  slaState,
  onSearchInputChange,
  onSearchSubmit,
  onStatusChange,
  onPriorityChange,
  onSlaChange,
  onReset,
}: FiltersProps) {
  return (
    <form
      className="filters"
      aria-label="筛选工单"
      onSubmit={(event) => {
        event.preventDefault();
        onSearchSubmit();
      }}
    >
      <div className="filter-field filter-search">
        <label htmlFor="search-input">搜索工单</label>
        <input
          id="search-input"
          data-testid="search-input"
          type="text"
          value={searchInput}
          placeholder="输入工单编号、标题、家电或客户"
          onChange={(event) => onSearchInputChange(event.target.value)}
        />
      </div>
      <div className="filter-field">
        <label htmlFor="status-filter">工单状态</label>
        <select
          id="status-filter"
          data-testid="status-filter"
          value={status}
          onChange={(event) =>
            onStatusChange(event.target.value as OrderStatus | "")
          }
        >
          <option value="">全部状态</option>
          <option value="open">待处理</option>
          <option value="assigned">已派单</option>
          <option value="in_progress">维修中</option>
          <option value="completed">已完成</option>
          <option value="cancelled">已取消</option>
        </select>
      </div>
      <div className="filter-field">
        <label htmlFor="priority-filter">优先级</label>
        <select
          id="priority-filter"
          data-testid="priority-filter"
          value={priority}
          onChange={(event) => onPriorityChange(event.target.value)}
        >
          <option value="">全部优先级</option>
          <option value="1">紧急</option>
          <option value="2">普通</option>
          <option value="3">低</option>
        </select>
      </div>
      <div className="filter-field">
        <label htmlFor="sla-filter">响应时限</label>
        <select
          id="sla-filter"
          data-testid="sla-filter"
          value={slaState}
          onChange={(event) => onSlaChange(event.target.value)}
        >
          <option value="">全部</option>
          <option value="on_track">正常</option>
          <option value="breached">已超时</option>
          <option value="met">已达成</option>
          <option value="cancelled">已取消</option>
        </select>
      </div>
      <div className="filter-actions">
        <button
          className="button button-primary"
          data-testid="search-submit"
          type="submit"
        >
          搜索
        </button>
        <button
          className="button button-ghost"
          data-testid="filters-reset"
          type="button"
          onClick={onReset}
        >
          重置
        </button>
      </div>
    </form>
  );
}
