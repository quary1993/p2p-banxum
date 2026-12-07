// Real-API checks for Smart-Invest matches and the opportunity page (QA audit 2026-10-09):
// A-31 / A-42 are superseded by U33-DEC-19 (no batch approval: every match is confirmed on its own
// opportunity page), A-39 (the opportunity names the borrower and what can really be invested here,
// and the amount parses with or without separators; nothing is pre-filled, U33-DEC-08).
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ComponentType } from "react";
import { beforeAll, beforeEach, expect, test, vi } from "vitest";

import { server } from "./api/mocks/server";
import { getV1MarketplacePrimaryLoansRetrieveResponseMock } from "./api/generated/banxumApi";
import { balancesPayload, emptyCalls, investorShellHandlers, renderLiveApp, type RecordedCalls } from "./test/liveInvestor";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let App: ComponentType;
beforeAll(async () => {
  App = (await import("./App")).App;
});

let calls: RecordedCalls;
beforeEach(() => {
  calls = emptyCalls("codes", "acceptances", "batches", "channels");
});

const LOAN_ID = "88888888-8888-4888-8888-888888888888";

const preview = {
  loan_id: LOAN_ID,
  product_type: "direct",
  investment_flow: "primary_order",
  title: "Audit Direct Loan",
  purpose: "working_capital",
  collateral_type: "real_estate",
  interest_rate_bps: 1200,
  yield_bps: 1200,
  underlying_interest_rate_bps: 1200,
  term_months: 12,
  remaining_term_days: null,
  funding_deadline: "2026-10-30",
  maturity_date: null,
  status: "published",
  loan_status: "published",
  opportunity_status: "open",
  currency: "CHF",
  principal_minor: 1_000_000,
  committed_principal_minor: 0,
  remaining_capacity_minor: 1_000_000,
  fillable_amount_minor: 1_000_000,
  minimum_investment_minor: 100_000,
  ltv_bps: 5000,
  is_refinancing: false,
  originator_id: null,
  originator_name: null,
  borrower_display_name: null,
  skin_in_the_game_bps: 0,
  minimum_subscription_bps: 5000
};

function loanDetail(overrides: Record<string, unknown> = {}) {
  return {
    ...getV1MarketplacePrimaryLoansRetrieveResponseMock(),
    // The generated mock picks this flag at random; Investor GTC 22.2 tests set it on purpose.
    swiss_tax_residents_only: false,
    ...preview,
    borrower_disclosure: { legal_name: "Audit Borrower AG" },
    story: { version: 1, blocks: [] },
    loan_schedule: [],
    originator_schedule: [],
    collateral_value_minor: 2_000_000,
    default_penalty_interest_bps: 0,
    repayment_type: "amortizing_principal_interest",
    entitlement_start_date: null,
    // Not a Swiss-borrower loan: the generated mock fills these at random (a "full" loan blocks investing).
    max_investors: null,
    places_left: null,
    is_existing_investor: false,
    ...overrides
  };
}

// U33-DEC-19 replaces the Smart-Invest batch (A-31 / A-42): a match opens its opportunity page, where
// the single-investment flow asks for the terms, the risk acknowledgement and the code on its own.
test("U33-DEC-19: a Smart-Invest match opens its opportunity page; there is no batch approval", async () => {
  const smart = {
        rule: {
          id: "rule-1",
          is_active: true,
          state: "active",
          revision: 1,
          minimum_yield_bps: null,
          maximum_term_months: null,
          maximum_ltv_bps: null,
          preferred_amount_minor: null,
          originators: [],
          collateral: [],
          currencies: ["CHF"],
          countries: [],
          activated_at: "2026-10-01T00:00:00Z",
          deactivated_at: null,
          created_at: "2026-10-01T00:00:00Z",
          updated_at: "2026-10-01T00:00:00Z"
        },
        notification_channels: { in_app: true, email: true },
        match_count: 1,
        open_opportunity_count: 1,
        matches: [preview]
      };
  server.use(
    ...investorShellHandlers(calls, {
      balances: () => balancesPayload([{ currency: "CHF", investableMinor: 1_000_000 }]),
      marketplaceLoans: () => [preview]
    }),
    http.get("*/api/v1/investor/smart-invest/", () => HttpResponse.json(smart)),
    http.get(`*/api/v1/marketplace/primary/loans/${LOAN_ID}/`, () => HttpResponse.json(loanDetail())),
    http.post("*/api/v1/marketplace/primary/orders/batch/", async ({ request }) => {
      calls.batches.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({}, { status: 400 });
    }),
    http.post("*/api/v1/investor/smart-invest/notifications/", async ({ request }) => {
      const body = (await request.json()) as { in_app: boolean; email: boolean };
      calls.channels.push(body);
      return HttpResponse.json({ ...smart, notification_channels: body });
    })
  );
  renderLiveApp(App, "/smart-invest");
  const review = await screen.findByRole("button", { name: "Review investment in Audit Direct Loan" }, { timeout: 5000 });

  // U33-DEC-30: the channels are saved with their own request.
  fireEvent.click(screen.getByRole("button", { name: /Notification settings/ }));
  const channels = screen.getByRole("dialog", { name: "Notify me about matching investment opportunities" });
  fireEvent.click(within(channels).getByRole("checkbox", { name: "By email" }));
  fireEvent.click(within(channels).getByRole("button", { name: "Save preferences" }));
  await waitFor(() => expect(calls.channels).toEqual([{ in_app: true, email: false }]));
  await waitFor(() => expect(screen.queryByRole("dialog", { name: "Notify me about matching investment opportunities" })).not.toBeInTheDocument());
  expect(screen.getByText("CHF · Any interest rate · Any duration")).toBeInTheDocument();
  // Nothing to select, approve or confirm in bulk on the Smart Invest page.
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Review & confirm|Approve|Place \d/ })).not.toBeInTheDocument();

  fireEvent.click(review);
  await waitFor(() => expect(window.location.pathname).toBe(`/marketplace/${LOAN_ID}`));
  expect(calls.batches).toHaveLength(0);
  expect(calls.codes).toHaveLength(0);
  expect(calls.acceptances).toHaveLength(0);
}, 30_000);

test("design pass 2026-12-02: the Review step saves the preferences, then the alert channels the investor changed", async () => {
  const rule = {
    id: "rule-1",
    is_active: true,
    state: "active",
    revision: 1,
    minimum_yield_bps: null,
    maximum_term_months: null,
    maximum_ltv_bps: null,
    preferred_amount_minor: null,
    originators: [],
    collateral: [],
    currencies: ["CHF"],
    countries: [],
    repayment: [],
    activated_at: "2026-10-01T00:00:00Z",
    deactivated_at: null,
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z"
  };
  const smart = { rule, notification_channels: { in_app: true, email: true }, match_count: 1, open_opportunity_count: 1, matches: [preview] };
  const order: string[] = [];
  server.use(
    ...investorShellHandlers(calls, { marketplaceLoans: () => [preview] }),
    http.get("*/api/v1/investor/smart-invest/", () => HttpResponse.json(smart)),
    http.put("*/api/v1/investor/smart-invest/", async ({ request }) => {
      order.push("preferences");
      const body = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ ...smart, rule: { ...rule, ...body } });
    }),
    http.post("*/api/v1/investor/smart-invest/notifications/", async ({ request }) => {
      const body = (await request.json()) as { in_app: boolean; email: boolean };
      order.push("channels");
      calls.channels.push(body);
      return HttpResponse.json({ ...smart, notification_channels: body });
    })
  );
  renderLiveApp(App, "/smart-invest");
  fireEvent.click(await screen.findByRole("button", { name: "Edit preferences" }, { timeout: 5000 }));
  fireEvent.click(within(screen.getByRole("list", { name: "Smart Invest setup" })).getByRole("button", { name: "Review & save" }));
  const alerts = screen.getByRole("group", { name: "Notify me about matching investment opportunities" });
  fireEvent.click(within(alerts).getByRole("checkbox", { name: "By email" }));
  fireEvent.click(screen.getByRole("button", { name: "Save preferences" }));
  await waitFor(() => expect(order).toEqual(["preferences", "channels"]));
  expect(calls.channels).toEqual([{ in_app: true, email: false }]);
}, 30_000);

test("A-39: the opportunity page names the borrower and what can be invested here, and its amount parses", async () => {
  server.use(
    ...investorShellHandlers(calls, {
      // A wallet of CHF 100,500.01 and a loan with CHF 10,000.00 left.
      balances: () => balancesPayload([{ currency: "CHF", investableMinor: 10_050_001 }]),
      marketplaceLoans: () => [preview]
    }),
    // U33-DEC-08: no rule means that the platform does not prefill the amount.
    // Do not use the generated fallback here because its preferred amount is random.
    http.get("*/api/v1/investor/smart-invest/", () => HttpResponse.json({
      rule: null,
      notification_channels: { in_app: true, email: true },
      match_count: 0,
      open_opportunity_count: 1,
      matches: []
    })),
    http.get(`*/api/v1/marketplace/primary/loans/${LOAN_ID}/`, () => HttpResponse.json(loanDetail()))
  );
  renderLiveApp(App, `/marketplace/${LOAN_ID}`);
  await screen.findByRole("heading", { level: 1, name: "Audit Direct Loan" }, { timeout: 5000 });

  // The claim is against the borrower, not the loan title; the limits come from the loan.
  expect(screen.getByText(/Audit Borrower AG/)).toBeInTheDocument();
  expect(screen.getByText(/Minimum CHF 1\.000,00 · CHF 10\.000,00 available/)).toBeInTheDocument();
  expect(screen.getByText("Principal and interest paid monthly")).toBeInTheDocument();
  const amount = screen.getByRole("textbox", { name: "Choose investment amount" });
  expect(amount).toHaveValue("");
  await screen.findByText(/Your CHF balance for this loan: CHF 100\.500,01/, {}, { timeout: 5000 });

  // 18.3: "Help with this step" answers with the live minimum, balance and capacity.
  fireEvent.click(screen.getByRole("button", { name: "Help with this step" }));
  const help = screen.getByRole("dialog", { name: "Choosing your amount" });
  expect(help).toHaveTextContent("The minimum is CHF 1.000,00. You have CHF 100.500,01 available in your Banxum account. The project has CHF 10.000,00 available to invest.");
  fireEvent.keyDown(help, { key: "Escape" });
  expect(screen.queryByRole("dialog", { name: "Choosing your amount" })).not.toBeInTheDocument();

  // More than the loan still takes names the capacity, not the wallet.
  fireEvent.change(amount, { target: { value: "50000" } });
  fireEvent.click(screen.getByRole("button", { name: /Review investment/ }));
  const error = document.getElementById("iv-error") as HTMLElement;
  expect(error).toHaveTextContent(/This opportunity has only CHF 10\.000,00 left/);
  expect(error).not.toHaveTextContent(/100\.500,01/);

  // An ambiguous comma is refused with a hint, never guessed.
  fireEvent.change(amount, { target: { value: "1,000" } });
  fireEvent.click(screen.getByRole("button", { name: /Review investment/ }));
  expect(screen.getByText(/Write thousands as 1\.000\./)).toBeInTheDocument();

  // A Swiss-style amount is read and handed to Review & sign.
  fireEvent.change(amount, { target: { value: "9’000,50" } });
  fireEvent.click(screen.getByRole("button", { name: /Review investment/ }));
  expect(window.location.pathname).toBe(`/marketplace/${LOAN_ID}/invest`);
  expect(await screen.findByRole("textbox", { name: "Your investment amount" })).toHaveValue("9.000,50");
  fireEvent.click(screen.getByRole("button", { name: "Help with this step" }));
  expect(screen.getByRole("dialog", { name: "Reviewing and signing" })).toHaveTextContent("The purchase agreement for CHF 9.000,50 in Audit Direct Loan.");
}, 30_000);
