export type OrderStatus =
  | "open"
  | "assigned"
  | "in_progress"
  | "completed"
  | "cancelled";

export type Priority = 1 | 2 | 3;
export type MemberTier = "regular" | "silver" | "gold";
export type TechnicianLevel = "junior" | "senior" | "expert";
export type SlaState = "on_track" | "breached" | "met" | "cancelled";

export interface Customer {
  id: number;
  name: string;
  member_tier: MemberTier;
}

export interface Technician {
  id: number;
  name: string;
  level: TechnicianLevel;
  active?: boolean;
}

export interface OrderPartLine {
  line_id: number;
  part_id: number;
  sku: string;
  name: string;
  qty: number;
  reserved_qty?: number;
  unit_price_cents: number;
  line_total_cents: number;
}

export interface Quote {
  parts_cents: number;
  labor_cents: number;
  total_cents: number;
  labor_rate_cents?: number;
  labor_minutes?: number;
  technician_level?: TechnicianLevel | null;
  subtotal_cents?: number;
  member_tier?: MemberTier;
  member_discount_cents?: number;
  coupon_cents?: number;
  coupon_applied?: boolean;
  coupon_discount_cents?: number;
  locked?: boolean;
}

export interface OrderSummary {
  total: number;
  by_status: Record<OrderStatus, number>;
}

export interface OrderListItem {
  id: number;
  code: string;
  title: string;
  appliance: string;
  priority: Priority;
  status: OrderStatus;
  version: number;
  customer: Customer;
  technician: Technician | null;
  scheduled_at: string | null;
  labor_minutes: number;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
  sla_due_at?: string;
  sla_hours?: number;
  sla_state?: SlaState;
  total_cents?: number | null;
}

export interface OrderDetail extends OrderListItem {
  parts: OrderPartLine[];
  price_snapshot?: Quote | null;
}

export interface OrderPage {
  items: OrderListItem[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  summary: OrderSummary;
}

export interface Part {
  id: number;
  sku: string;
  name: string;
  unit_price_cents: number;
  stock_qty: number;
  reserved_qty?: number;
  available_qty?: number;
}

export interface Holiday {
  date: string;
  name: string;
}
