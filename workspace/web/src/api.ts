import type {
  Holiday,
  OrderDetail,
  OrderPage,
  OrderStatus,
  Part,
  Quote,
  Technician,
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;
  current?: unknown;

  constructor(status: number, code: string, current?: unknown) {
    super(code);
    this.status = status;
    this.code = code;
    this.current = current;
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let body: { detail?: unknown; current?: unknown } = {};
    try {
      body = (await response.json()) as { detail?: unknown; current?: unknown };
    } catch {
      body = {};
    }
    const code =
      typeof body.detail === "string" ? body.detail : "request_failed";
    throw new ApiError(response.status, code, body.current);
  }
  return (await response.json()) as T;
}

export interface OrderQuery {
  search?: string;
  status?: OrderStatus;
  priority?: number;
  sla_state?: string;
  page?: number;
  page_size?: number;
}

export function fetchOrders(
  params: OrderQuery = {},
  signal?: AbortSignal,
): Promise<OrderPage> {
  const query = new URLSearchParams();
  if (params.search) query.set("search", params.search);
  if (params.status) query.set("status", params.status);
  if (params.priority) query.set("priority", String(params.priority));
  if (params.sla_state) query.set("sla_state", params.sla_state);
  if (params.page) query.set("page", String(params.page));
  if (params.page_size) query.set("page_size", String(params.page_size));
  const suffix = query.toString();
  return request<OrderPage>(
    `/api/orders${suffix ? `?${suffix}` : ""}`,
    signal ? { signal } : undefined,
  );
}

export function fetchOrder(orderId: number): Promise<OrderDetail> {
  return request<OrderDetail>(`/api/orders/${orderId}`);
}

export function fetchQuote(orderId: number): Promise<Quote> {
  return request<Quote>(`/api/orders/${orderId}/quote`);
}

export function fetchParts(): Promise<{ items: Part[] }> {
  return request<{ items: Part[] }>("/api/parts");
}

export function fetchTechnicians(): Promise<{ items: Technician[] }> {
  return request<{ items: Technician[] }>("/api/technicians");
}

export function fetchHolidays(): Promise<{ items: Holiday[] }> {
  return request<{ items: Holiday[] }>("/api/holidays");
}

export function updateOrder(
  orderId: number,
  payload: Record<string, unknown>,
): Promise<OrderDetail> {
  return request<OrderDetail>(`/api/orders/${orderId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function addOrderPart(
  orderId: number,
  payload: { part_id: number; qty: number },
  idempotencyKey?: string,
): Promise<OrderDetail> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
  return request<OrderDetail>(`/api/orders/${orderId}/parts`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
}
