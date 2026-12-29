import type {
  MemberTier,
  OrderStatus,
  Priority,
  SlaState,
  TechnicianLevel,
} from "./types";

export const STATUS_LABELS: Record<OrderStatus, string> = {
  open: "待处理",
  assigned: "已派单",
  in_progress: "维修中",
  completed: "已完成",
  cancelled: "已取消",
};

export const PRIORITY_LABELS: Record<Priority, string> = {
  1: "紧急",
  2: "普通",
  3: "低",
};

export const MEMBER_LABELS: Record<MemberTier, string> = {
  regular: "普通会员",
  silver: "银卡会员",
  gold: "金卡会员",
};

export const LEVEL_LABELS: Record<TechnicianLevel, string> = {
  junior: "初级技师",
  senior: "高级技师",
  expert: "专家技师",
};

export const SLA_LABELS: Record<SlaState, string> = {
  on_track: "正常",
  breached: "已超时",
  met: "已达成",
  cancelled: "已取消",
};

export const ERROR_MESSAGES: Record<string, string> = {
  insufficient_stock: "库存不足，请调整数量",
  order_closed: "工单已结束，无法添加备件",
  idempotency_key_reused: "本次提交已失效，请重试",
  version_conflict: "工单已被其他人更新，请重新加载后再试。",
  technician_required: "请先指派维修师傅",
  labor_required: "请填写工时后再完成",
  terminal_state: "工单已结束，不能再次修改",
  invalid_transition: "当前状态不允许该操作",
  unknown_technician: "维修师傅不存在或已停用",
  not_found: "工单不存在",
  request_failed: "操作失败，请稍后重试",
};

export function errorMessage(code: string): string {
  return ERROR_MESSAGES[code] ?? ERROR_MESSAGES.request_failed;
}

export function formatCents(cents: number): string {
  return `¥${(cents / 100).toFixed(2)}`;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(
    date.getDate(),
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
