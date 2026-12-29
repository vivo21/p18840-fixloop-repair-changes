import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import {
  detailFixture,
  installFetch,
  pageFixture,
  partsFixture,
  quoteFixture,
  techniciansFixture,
} from "./mocks";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function defaultHandler(url: string, init?: RequestInit) {
  if (url.includes("/api/orders/7/quote")) return { body: quoteFixture };
  if (url.includes("/api/orders/7/parts") && init?.method === "POST") {
    return { status: 201, body: detailFixture() };
  }
  if (url.includes("/api/orders/7")) return { body: detailFixture() };
  if (url.includes("/api/parts")) return { body: { items: partsFixture } };
  if (url.includes("/api/technicians")) {
    return { body: { items: techniciansFixture } };
  }
  if (url.includes("/api/orders")) return { body: pageFixture() };
  return { status: 404, body: { detail: "not_found" } };
}

describe("FixLoop 工单列表", () => {
  it("渲染汇总卡片、工单行与中文状态标签", async () => {
    installFetch(() => ({ body: pageFixture() }));
    render(<App />);
    expect(await screen.findByText("WO-1007")).toBeInTheDocument();
    expect(screen.getByTestId("summary-total")).toHaveTextContent("2");
    expect(screen.getByTestId("summary-in_progress")).toHaveTextContent("1");
    expect(screen.getAllByTestId("order-row")).toHaveLength(2);
    expect(screen.getAllByTestId("order-status")[0]).toHaveTextContent("维修中");
    expect(screen.getAllByTestId("order-status")[1]).toHaveTextContent("待处理");
  });

  it("搜索与状态筛选进入请求参数，翻页时保留筛选条件", async () => {
    const user = userEvent.setup();
    const calls: string[] = [];
    installFetch((url) => {
      calls.push(url);
      const parsed = new URL(url, "http://localhost");
      const page = Number(parsed.searchParams.get("page") ?? "1");
      return {
        body: pageFixture({
          page,
          total: 12,
          total_pages: 2,
          summary: {
            total: 12,
            by_status: {
              open: 3,
              assigned: 2,
              in_progress: 4,
              completed: 2,
              cancelled: 1,
            },
          },
        }),
      };
    });

    render(<App />);
    await screen.findByText("WO-1007");
    await user.selectOptions(screen.getByTestId("status-filter"), "in_progress");
    await waitFor(() =>
      expect(calls.some((url) => url.includes("status=in_progress"))).toBe(true),
    );

    await user.type(screen.getByTestId("search-input"), "空调");
    await user.click(screen.getByTestId("search-submit"));
    await waitFor(() =>
      expect(
        calls.some(
          (url) => url.includes("status=in_progress") && url.includes("search="),
        ),
      ).toBe(true),
    );

    calls.length = 0;
    await user.click(screen.getByTestId("page-next"));
    await waitFor(() => expect(calls.length).toBeGreaterThan(0));
    const next = calls[calls.length - 1];
    expect(next).toContain("page=2");
    expect(next).toContain("status=in_progress");
    expect(next).toContain("search=");
    expect(screen.getByTestId("search-input")).toHaveValue("空调");
  });

  it("接口失败时显示中文错误态", async () => {
    installFetch(() => ({ status: 500, body: { detail: "request_failed" } }));
    render(<App />);
    expect(await screen.findByTestId("error-state")).toHaveTextContent(
      "加载失败，请稍后重试",
    );
  });
});

describe("FixLoop 工单详情", () => {
  it("打开详情后显示工单、备件与费用预估", async () => {
    const user = userEvent.setup();
    installFetch(defaultHandler);
    render(<App />);
    await user.click((await screen.findAllByTestId("order-row"))[0]);
    expect(await screen.findByTestId("detail-drawer")).toBeInTheDocument();
    expect(await screen.findByTestId("detail-title")).toHaveTextContent(
      "洗碗机无法启动",
    );
    expect(screen.getByTestId("detail-code")).toHaveTextContent("WO-1007");
    expect(screen.getAllByTestId("part-line")).toHaveLength(2);
    expect(screen.getByTestId("quote-parts")).toHaveTextContent("¥427.00");
    expect(screen.getByTestId("quote-labor")).toHaveTextContent("¥50.00");
    expect(screen.getByTestId("quote-total")).toHaveTextContent("¥477.00");
  });

  it("添加备件成功后提示并刷新费用", async () => {
    const user = userEvent.setup();
    let quoteCalls = 0;
    const fetchMock = installFetch(async (url, init) => {
      if (url.includes("/api/orders/7/parts") && init?.method === "POST") {
        return { status: 201, body: detailFixture() };
      }
      if (url.includes("/api/orders/7/quote")) {
        quoteCalls += 1;
        return {
          body:
            quoteCalls === 1
              ? quoteFixture
              : { parts_cents: 46500, labor_cents: 5000, total_cents: 51500 },
        };
      }
      return defaultHandler(url, init);
    });

    render(<App />);
    await user.click((await screen.findAllByTestId("order-row"))[0]);
    await screen.findByTestId("detail-title");
    await user.clear(screen.getByTestId("add-part-qty"));
    await user.type(screen.getByTestId("add-part-qty"), "1");
    await user.click(screen.getByTestId("add-part-submit"));
    expect(await screen.findByTestId("toast")).toHaveTextContent("备件已添加");
    await waitFor(() =>
      expect(screen.getByTestId("quote-total")).toHaveTextContent("¥515.00"),
    );
    const post = fetchMock.mock.calls.find(
      ([url, init]) =>
        String(url).includes("/api/orders/7/parts") &&
        (init as RequestInit | undefined)?.method === "POST",
    );
    expect(post).toBeTruthy();
    expect(JSON.parse(String((post?.[1] as RequestInit).body))).toEqual({
      part_id: 1,
      qty: 1,
    });
  });

  it("库存不足时在详情内显示中文错误且不关闭详情", async () => {
    const user = userEvent.setup();
    installFetch(async (url, init) => {
      if (url.includes("/api/orders/7/parts") && init?.method === "POST") {
        return { status: 409, body: { detail: "insufficient_stock" } };
      }
      return defaultHandler(url, init);
    });

    render(<App />);
    await user.click((await screen.findAllByTestId("order-row"))[0]);
    await screen.findByTestId("detail-title");
    await user.click(screen.getByTestId("add-part-submit"));
    await waitFor(() =>
      expect(screen.getByTestId("parts-error")).toHaveTextContent(
        "库存不足，请调整数量",
      ),
    );
    expect(screen.getByTestId("detail-drawer")).toBeInTheDocument();
    expect(screen.queryByTestId("toast")).not.toBeInTheDocument();
  });
});
