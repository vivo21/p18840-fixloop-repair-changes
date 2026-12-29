import { vi } from "vitest";

export interface MockReply {
  status?: number;
  body: unknown;
}

export interface FetchCall {
  url: string;
  method: string;
  headers: Record<string, string>;
  body: unknown;
}

export function installFetch(
  handler: (
    call: FetchCall,
  ) => MockReply | Promise<MockReply>,
) {
  const calls: FetchCall[] = [];
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const headers = normalizeHeaders(init?.headers);
    const body = typeof init?.body === "string" ? safeJson(init.body) : undefined;
    const call: FetchCall = {
      url,
      method: (init?.method ?? "GET").toUpperCase(),
      headers,
      body,
    };
    calls.push(call);
    const replyPromise = Promise.resolve(handler(call));
    const signal = init?.signal;
    const reply = await new Promise<MockReply>((resolve, reject) => {
      if (signal) {
        if (signal.aborted) {
          const error = new Error("Aborted");
          error.name = "AbortError";
          reject(error);
          return;
        }
        const onAbort = () => {
          const error = new Error("Aborted");
          error.name = "AbortError";
          reject(error);
        };
        signal.addEventListener("abort", onAbort, { once: true });
        replyPromise.then(
          (value) => {
            signal.removeEventListener("abort", onAbort);
            resolve(value);
          },
          (error) => {
            signal.removeEventListener("abort", onAbort);
            reject(error);
          },
        );
        return;
      }
      replyPromise.then(resolve, reject);
    });
    const status = reply.status ?? 200;
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => reply.body,
    } as Response;
  });
  vi.stubGlobal("fetch", mock);
  return { mock, calls };
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function normalizeHeaders(headers: HeadersInit | undefined): Record<string, string> {
  const result: Record<string, string> = {};
  if (!headers) return result;
  if (headers instanceof Headers) {
    headers.forEach((value, key) => {
      result[key.toLowerCase()] = value;
    });
    return result;
  }
  if (Array.isArray(headers)) {
    for (const [key, value] of headers) result[key.toLowerCase()] = value;
    return result;
  }
  for (const [key, value] of Object.entries(headers)) {
    result[key.toLowerCase()] = String(value);
  }
  return result;
}

export interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
}

export function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

export function listItem(overrides: Record<string, unknown> = {}) {
  return {
    id: 7,
    code: "WO-1007",
    title: "洗碗机无法启动",
    appliance: "洗碗机",
    priority: 1,
    status: "in_progress",
    version: 1,
    customer: { id: 2, name: "李承泽", member_tier: "silver" },
    technician: { id: 3, name: "孙师傅", level: "expert" },
    scheduled_at: null,
    labor_minutes: 60,
    created_at: "2026-12-12T02:10:00Z",
    updated_at: "2026-12-12T02:10:00Z",
    completed_at: null,
    cancelled_at: null,
    sla_hours: 4,
    sla_due_at: "2026-12-12T06:10:00Z",
    sla_state: "breached",
    total_cents: null,
    ...overrides,
  };
}

export function pageFixture(overrides: Record<string, unknown> = {}) {
  return {
    items: [listItem()],
    page: 1,
    page_size: 8,
    total: 1,
    total_pages: 1,
    summary: {
      total: 1,
      by_status: {
        open: 0,
        assigned: 0,
        in_progress: 1,
        completed: 0,
        cancelled: 0,
      },
    },
    ...overrides,
  };
}

export function detailFixture(overrides: Record<string, unknown> = {}) {
  return {
    ...listItem(),
    parts: [
      {
        line_id: 11,
        part_id: 3,
        sku: "BRD-003",
        name: "控制主板",
        qty: 1,
        reserved_qty: 0,
        unit_price_cents: 26800,
        line_total_cents: 26800,
      },
      {
        line_id: 12,
        part_id: 7,
        sku: "FAN-007",
        name: "风扇电机",
        qty: 1,
        reserved_qty: 0,
        unit_price_cents: 15900,
        line_total_cents: 15900,
      },
    ],
    coupon_cents: 0,
    coupon_min_subtotal_cents: 0,
    price_snapshot: null,
    ...overrides,
  };
}

export function quoteFixture(overrides: Record<string, unknown> = {}) {
  return {
    parts_cents: 42700,
    labor_cents: 15900,
    labor_rate_cents: 265,
    labor_minutes: 60,
    technician_level: "expert",
    subtotal_cents: 57805,
    member_tier: "silver",
    member_discount_cents: 795,
    coupon_cents: 0,
    coupon_min_subtotal_cents: 0,
    coupon_applied: false,
    coupon_discount_cents: 0,
    total_cents: 57805,
    locked: false,
    ...overrides,
  };
}

export const partsFixture = [
  { id: 1, sku: "FLT-001", name: "空调滤网", unit_price_cents: 3800, stock_qty: 20, reserved_qty: 0, available_qty: 20 },
  { id: 2, sku: "CAP-002", name: "启动电容", unit_price_cents: 5600, stock_qty: 6, reserved_qty: 0, available_qty: 6 },
];

export const techniciansFixture = [
  { id: 1, name: "赵师傅", level: "junior", active: true },
  { id: 2, name: "钱师傅", level: "senior", active: true },
];

export function defaultHandler(call: FetchCall): MockReply | Promise<MockReply> {
  if (call.url.includes("/quote")) return { body: quoteFixture() };
  if (call.url.includes("/parts") && call.method === "POST") {
    return { status: 201, body: detailFixture() };
  }
  if (/\/api\/orders\/\d+/.test(call.url)) return { body: detailFixture() };
  if (call.url.includes("/api/parts")) return { body: { items: partsFixture } };
  if (call.url.includes("/api/technicians")) {
    return { body: { items: techniciansFixture } };
  }
  if (call.url.includes("/api/orders")) return { body: pageFixture() };
  return { status: 404, body: { detail: "not_found" } };
}

export function listCalls(calls: FetchCall[]): FetchCall[] {
  return calls.filter(
    (call) =>
      call.method === "GET" &&
      call.url.includes("/api/orders") &&
      !/\/api\/orders\/\d+/.test(call.url),
  );
}

export function postCalls(calls: FetchCall[], orderId = 7): FetchCall[] {
  return calls.filter(
    (call) =>
      call.method === "POST" &&
      call.url.includes(`/api/orders/${orderId}/parts`),
  );
}
