import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import {
  deferred,
  installFetch,
  listCalls,
  listItem,
  pageFixture,
  type Deferred,
  type MockReply,
} from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("T4 list", () => {
  it("renders SLA labels and Chinese enums", async () => {
    installFetch((call) => {
      if (call.url.includes("/api/orders")) {
        return {
          body: pageFixture({
            items: [
              listItem({ id: 7, sla_state: "breached" }),
              listItem({
                id: 10,
                code: "WO-1010",
                title: "微波炉按键无反应",
                status: "completed",
                sla_state: "met",
              }),
            ],
            total: 2,
            summary: {
              total: 2,
              by_status: {
                open: 0,
                assigned: 0,
                in_progress: 1,
                completed: 1,
                cancelled: 0,
              },
            },
          }),
        };
      }
      return { status: 404, body: {} };
    });
    render(<App />);
    expect(await screen.findByText("WO-1007")).toBeInTheDocument();
    const sla = screen.getAllByTestId("order-sla").map((node) => node.textContent);
    expect(sla).toEqual(["已超时", "已达成"]);
    const due = screen.getAllByTestId("order-sla-due").map((node) => node.textContent);
    expect(due.every((text) => text && text !== "—")).toBe(true);
    expect(screen.getAllByTestId("order-status").map((node) => node.textContent)).toEqual([
      "维修中",
      "已完成",
    ]);

    const filter = screen.getByTestId("sla-filter") as HTMLSelectElement;
    expect(Array.from(filter.options).map((option) => option.value)).toEqual([
      "",
      "on_track",
      "breached",
      "met",
      "cancelled",
    ]);
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/\b(in_progress|completed|breached|on_track|met|cancelled)\b/);
  });

  it("sends sla_state and keeps filters across pages", async () => {
    const user = userEvent.setup();
    const { calls } = installFetch((call) => {
      const parsed = new URL(call.url, "http://localhost");
      const page = Number(parsed.searchParams.get("page") ?? "1");
      return {
        body: pageFixture({
          page,
          total: 12,
          total_pages: 2,
          items: [listItem({ id: page })],
        }),
      };
    });
    render(<App />);
    await screen.findByText("WO-1007");

    await user.selectOptions(screen.getByTestId("sla-filter"), "breached");
    await waitFor(() =>
      expect(
        listCalls(calls).some((call) => call.url.includes("sla_state=breached")),
      ).toBe(true),
    );
    await waitFor(() =>
      expect(screen.getByTestId("sla-filter")).toHaveValue("breached"),
    );

    await user.type(screen.getByTestId("search-input"), "空调");
    await user.click(screen.getByTestId("search-submit"));
    await waitFor(() =>
      expect(
        listCalls(calls).some(
          (call) =>
            call.url.includes("sla_state=breached") && call.url.includes("search="),
        ),
      ).toBe(true),
    );

    const before = listCalls(calls).length;
    await user.click(screen.getByTestId("page-next"));
    await waitFor(() => expect(listCalls(calls).length).toBeGreaterThan(before));
    const last = listCalls(calls)[listCalls(calls).length - 1];
    expect(last.url).toContain("page=2");
    expect(last.url).toContain("sla_state=breached");
    expect(last.url).toContain("search=");
    expect(screen.getByTestId("sla-filter")).toHaveValue("breached");
    expect(screen.getByTestId("search-input")).toHaveValue("空调");
  });

  it("ignores stale list responses", async () => {
    const user = userEvent.setup();
    const pending: Array<Deferred<MockReply>> = [];
    let listCount = 0;
    installFetch((call) => {
      if (call.url.includes("/api/orders")) {
        listCount += 1;
        if (listCount === 1) return { body: pageFixture() };
        const item = deferred<MockReply>();
        pending.push(item);
        return item.promise;
      }
      return { status: 404, body: {} };
    });

    render(<App />);
    await screen.findByText("WO-1007");

    await user.type(screen.getByTestId("search-input"), "甲");
    await user.click(screen.getByTestId("search-submit"));
    await waitFor(() => expect(pending.length).toBe(1));

    await user.clear(screen.getByTestId("search-input"));
    await user.type(screen.getByTestId("search-input"), "乙");
    await user.click(screen.getByTestId("search-submit"));
    await waitFor(() => expect(pending.length).toBe(2));

    await act(async () => {
      pending[1].resolve({
        body: pageFixture({
          items: [listItem({ id: 3003, code: "WO-3003", title: "第二次搜索结果" })],
        }),
      });
    });
    await waitFor(() => expect(screen.getByText("WO-3003")).toBeInTheDocument());

    await act(async () => {
      pending[0].resolve({
        body: pageFixture({
          items: [listItem({ id: 2002, code: "WO-2002", title: "第一次搜索结果" })],
        }),
      });
    });
    await act(async () => {
      await Promise.resolve();
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(screen.getByText("WO-3003")).toBeInTheDocument();
    expect(screen.queryByText("WO-2002")).not.toBeInTheDocument();
  });

  it("shows the loading state while the list request is pending", async () => {
    const pending = deferred<MockReply>();
    installFetch((call) => {
      if (call.url.includes("/api/orders")) return pending.promise;
      return { status: 404, body: {} };
    });
    render(<App />);
    expect(screen.getByTestId("loading-state")).toHaveTextContent(
      "正在加载工单",
    );
    await act(async () => {
      pending.resolve({ body: pageFixture() });
    });
    await waitFor(() => expect(screen.getByText("WO-1007")).toBeInTheDocument());
    expect(screen.queryByTestId("loading-state")).not.toBeInTheDocument();
  });

  it("shows the Chinese error state when the list request fails", async () => {
    installFetch(() => ({ status: 500, body: { detail: "request_failed" } }));
    render(<App />);
    expect(await screen.findByTestId("error-state")).toHaveTextContent(
      "加载失败，请稍后重试",
    );
  });

  it("shows the empty state when no order matches", async () => {
    installFetch(() => ({
      body: pageFixture({
        items: [],
        total: 0,
        total_pages: 0,
        summary: {
          total: 0,
          by_status: {
            open: 0,
            assigned: 0,
            in_progress: 0,
            completed: 0,
            cancelled: 0,
          },
        },
      }),
    }));
    render(<App />);
    expect(await screen.findByTestId("empty-state")).toHaveTextContent(
      "没有符合条件的工单",
    );
  });
});
