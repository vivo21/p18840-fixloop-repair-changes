import { vi } from "vitest";
import type {
  OrderDetail,
  OrderPage,
  Part,
  Quote,
  Technician,
} from "../types";

export interface MockReply {
  status?: number;
  body: unknown;
}

export function installFetch(
  handler: (url: string, init?: RequestInit) => MockReply | Promise<MockReply>,
) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const reply = await handler(url, init);
    const status = reply.status ?? 200;
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => reply.body,
    } as Response;
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

export function pageFixture(overrides: Partial<OrderPage> = {}): OrderPage {
  return {
    items: [
      {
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
      },
      {
        id: 1,
        code: "WO-1001",
        title: "空调不制冷，出风有异味",
        appliance: "空调",
        priority: 2,
        status: "open",
        version: 1,
        customer: { id: 1, name: "陈雨桐", member_tier: "regular" },
        technician: null,
        scheduled_at: null,
        labor_minutes: 0,
        created_at: "2026-12-15T02:00:00Z",
        updated_at: "2026-12-15T02:00:00Z",
        completed_at: null,
        cancelled_at: null,
      },
    ],
    page: 1,
    page_size: 8,
    total: 2,
    total_pages: 1,
    summary: {
      total: 2,
      by_status: {
        open: 1,
        assigned: 0,
        in_progress: 1,
        completed: 0,
        cancelled: 0,
      },
    },
    ...overrides,
  };
}

export function detailFixture(overrides: Partial<OrderDetail> = {}): OrderDetail {
  return {
    ...pageFixture().items[0],
    parts: [
      {
        line_id: 11,
        part_id: 3,
        sku: "BRD-003",
        name: "控制主板",
        qty: 1,
        unit_price_cents: 26800,
        line_total_cents: 26800,
      },
      {
        line_id: 12,
        part_id: 7,
        sku: "FAN-007",
        name: "风扇电机",
        qty: 1,
        unit_price_cents: 15900,
        line_total_cents: 15900,
      },
    ],
    ...overrides,
  };
}

export const quoteFixture: Quote = {
  parts_cents: 42700,
  labor_cents: 5000,
  total_cents: 47700,
};

export const partsFixture: Part[] = [
  { id: 1, sku: "FLT-001", name: "空调滤网", unit_price_cents: 3800, stock_qty: 20 },
  { id: 2, sku: "CAP-002", name: "启动电容", unit_price_cents: 5600, stock_qty: 6 },
];

export const techniciansFixture: Technician[] = [
  { id: 1, name: "赵师傅", level: "junior", active: true },
  { id: 2, name: "钱师傅", level: "senior", active: true },
];
