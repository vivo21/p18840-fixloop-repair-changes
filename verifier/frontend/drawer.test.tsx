import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import {
  defaultHandler,
  deferred,
  detailFixture,
  installFetch,
  postCalls,
  quoteFixture,
  type MockReply,
} from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function openFirstOrder(user: ReturnType<typeof userEvent.setup>) {
  render(<App />);
  await user.click((await screen.findAllByTestId("order-row"))[0]);
  await screen.findByTestId("detail-title");
}

describe("T4 drawer", () => {
  it("shows five quote rows in Chinese currency format and SLA", async () => {
    const user = userEvent.setup();
    installFetch((call) => {
      if (call.url.includes("/quote")) return { body: quoteFixture() };
      return defaultHandler(call);
    });
    await openFirstOrder(user);
    await waitFor(() =>
      expect(screen.getByTestId("quote-total")).toHaveTextContent("¥578.05"),
    );
    expect(screen.getByTestId("quote-parts")).toHaveTextContent("¥427.00");
    expect(screen.getByTestId("quote-labor")).toHaveTextContent("¥159.00");
    expect(screen.getByTestId("quote-member-discount")).toHaveTextContent("¥7.95");
    expect(screen.getByTestId("quote-coupon")).toHaveTextContent("¥0.00");
    expect(screen.getByTestId("quote-locked")).toHaveTextContent("");
    expect(screen.getByTestId("detail-sla-state")).toHaveTextContent("已超时");
    expect(screen.getByTestId("detail-sla-due").textContent).not.toBe("—");
  });

  it("shows locked marker and coupon discount when quote is locked", async () => {
    const user = userEvent.setup();
    installFetch((call) => {
      if (call.url.includes("/quote")) {
        return {
          body: quoteFixture({
            locked: true,
            coupon_cents: 1000,
            coupon_applied: true,
            coupon_discount_cents: 1000,
            total_cents: 56805,
          }),
        };
      }
      return defaultHandler(call);
    });
    await openFirstOrder(user);
    await waitFor(() =>
      expect(screen.getByTestId("quote-coupon")).toHaveTextContent("¥10.00"),
    );
    expect(screen.getByTestId("quote-locked")).toHaveTextContent("价格已锁定");
    expect(screen.getByTestId("quote-total")).toHaveTextContent("¥568.05");
  });

  it("reuses Idempotency-Key after failure and rotates it after success", async () => {
    const user = userEvent.setup();
    let postCount = 0;
    const { calls } = installFetch((call) => {
      if (call.method === "POST" && call.url.includes("/api/orders/7/parts")) {
        postCount += 1;
        if (postCount === 1) {
          return { status: 409, body: { detail: "insufficient_stock" } };
        }
        return { status: 201, body: detailFixture() };
      }
      return defaultHandler(call);
    });
    await openFirstOrder(user);
    const submit = screen.getByTestId("add-part-submit");

    await user.click(submit);
    await waitFor(() =>
      expect(screen.getByTestId("parts-error")).toHaveTextContent(
        "库存不足，请调整数量",
      ),
    );
    expect(postCalls(calls, 7)).toHaveLength(1);
    expect(screen.queryByTestId("toast")).not.toBeInTheDocument();
    expect(screen.getByTestId("detail-drawer")).toBeInTheDocument();
    const firstKey = postCalls(calls, 7)[0].headers["idempotency-key"];
    expect(firstKey).toBeTruthy();
    expect(firstKey.length).toBeLessThanOrEqual(128);

    await waitFor(() => expect(submit).not.toBeDisabled());
    await user.click(submit);
    await waitFor(() =>
      expect(screen.getByTestId("toast")).toHaveTextContent("备件已添加"),
    );
    expect(postCalls(calls, 7)).toHaveLength(2);
    expect(postCalls(calls, 7)[1].headers["idempotency-key"]).toBe(firstKey);
    expect(screen.getByTestId("detail-drawer")).toBeInTheDocument();

    await waitFor(() => expect(submit).not.toBeDisabled());
    await user.click(submit);
    await waitFor(() => expect(postCalls(calls, 7)).toHaveLength(3));
    const thirdKey = postCalls(calls, 7)[2].headers["idempotency-key"];
    expect(thirdKey).toBeTruthy();
    expect(thirdKey).not.toBe(firstKey);
  });

  it("double click on add part sends a single request", async () => {
    const user = userEvent.setup();
    const pending: Array<ReturnType<typeof deferred<MockReply>>> = [];
    const { calls } = installFetch((call) => {
      if (call.method === "POST" && call.url.includes("/api/orders/7/parts")) {
        const item = deferred<MockReply>();
        pending.push(item);
        return item.promise;
      }
      return defaultHandler(call);
    });
    await openFirstOrder(user);
    const submit = screen.getByTestId("add-part-submit");
    fireEvent.click(submit);
    fireEvent.click(submit);
    await waitFor(() => expect(postCalls(calls, 7)).toHaveLength(1));
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(postCalls(calls, 7)).toHaveLength(1);
    expect(submit).toBeDisabled();

    pending[0].resolve({ status: 201, body: detailFixture() });
    await waitFor(() =>
      expect(screen.getByTestId("toast")).toHaveTextContent("备件已添加"),
    );
  });

  it("keeps the drawer open and shows Chinese version conflict", async () => {
    const user = userEvent.setup();
    installFetch((call) => {
      if (call.method === "PATCH" && call.url.includes("/api/orders/7")) {
        return { status: 409, body: { detail: "version_conflict" } };
      }
      return defaultHandler(call);
    });
    await openFirstOrder(user);
    await user.click(screen.getByTestId("action-complete"));
    await waitFor(() =>
      expect(screen.getByTestId("drawer-error")).toHaveTextContent(
        "工单已被其他人更新，请重新加载后再试。",
      ),
    );
    expect(screen.getByTestId("detail-drawer")).toBeInTheDocument();
    expect(screen.queryByTestId("toast")).not.toBeInTheDocument();
  });

  it("maps idempotency, closed-order and unknown add-part errors to Chinese", async () => {
    const user = userEvent.setup();
    const responses: Array<{ status: number; body: { detail: string } }> = [
      { status: 409, body: { detail: "idempotency_key_reused" } },
      { status: 409, body: { detail: "order_closed" } },
      { status: 409, body: { detail: "unexpected_code" } },
    ];
    let postCount = 0;
    installFetch((call) => {
      if (call.method === "POST" && call.url.includes("/api/orders/7/parts")) {
        const response = responses[Math.min(postCount, responses.length - 1)];
        postCount += 1;
        return response;
      }
      return defaultHandler(call);
    });
    await openFirstOrder(user);
    const submit = screen.getByTestId("add-part-submit");
    const expected = [
      "本次提交已失效，请重试",
      "工单已结束，无法添加备件",
      "操作失败，请稍后重试",
    ];
    for (const message of expected) {
      await waitFor(() => expect(submit).not.toBeDisabled());
      await user.click(submit);
      await waitFor(() =>
        expect(screen.getByTestId("parts-error")).toHaveTextContent(message),
      );
      expect(screen.getByTestId("detail-drawer")).toBeInTheDocument();
      expect(screen.queryByTestId("toast")).not.toBeInTheDocument();
    }
    expect(postCount).toBe(3);
  });
});
