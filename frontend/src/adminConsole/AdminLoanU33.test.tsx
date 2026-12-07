// IP of Webby-Soft SRL.
// Real-API admin follow-ups of the U33 loan features: the loan history (events and audit entries,
// newest first, with who acted and the reason).
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import type { ComponentType } from "react";
import { beforeAll, expect, test, vi } from "vitest";

import { server } from "../api/mocks/server";
import { getV1AdminLoanStatusDaysRetrieveQueryKey, getV1AuthMeRetrieveResponseMock, getV1EntitiesAdminBorrowersListResponseMock, getV1LoansAdminLoansListResponseMock } from "../api/generated/banxumApi";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let App: ComponentType;
beforeAll(async () => {
  App = (await import("../App")).App;
});

export const adminLoanId = "66666666-6666-4666-8666-666666666666";

export const adminLoan = {
  ...getV1LoansAdminLoansListResponseMock()[0],
  id: adminLoanId,
  product_type: "direct",
  status: "late",
  opportunity_status: null,
  title: "History loan",
  currency: "CHF",
  funding_deadline: "2026-01-31",
  principal_minor: 3_000_000,
  committed_principal_minor: 3_000_000,
  schedule_version: 1,
  is_refinancing: false,
  interest_rate_bps: 1_000,
  term_months: 2,
  interest_only_months: 0,
  repayment_type: "equal_installments",
  loan_start_date: "2026-01-31",
  first_payment_date: "2026-02-28",
  total_scheduled_principal_minor: 3_000_000,
  total_scheduled_interest_minor: 52_500,
  pre_publication_paid_installments: [],
  coming_soon_at: null,
  planned_opening_date: null
};

export function adminHandlers() {
  return [
    http.get("*/api/v1/auth/me/", () =>
      HttpResponse.json(
        getV1AuthMeRetrieveResponseMock({
          user: {
            id: "00000000-0000-4000-8000-0000000000ad",
            email: "admin@example.test",
            full_name: "Ops Admin",
            investor_reference: null,
            account_type: "admin",
            status: "active",
            phone_verified: true,
            marketing_consent: false,
            number_format: "european",
            language: "en",
            pin_set: false,
            pin_locked_until: null,
            second_factor: "app",
            phone_number_masked: ""
          },
          platform_business_date: "2026-03-10"
        })
      )
    ),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([adminLoan])),
    http.get("*/api/v1/loans/admin/loans/:loanId/", () => HttpResponse.json(adminLoan)),
    http.get("*/api/v1/loans/admin/loans/:loanId/schedule/", () => HttpResponse.json([]))
  ];
}

export function renderAdmin(path: string) {
  window.history.pushState({}, "", path);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>
  );
  return client;
}

test("the loan history lists events and changes with the reason and who acted", async () => {
  server.use(
    http.get("*/api/v1/loans/admin/loans/:loanId/history/", () =>
      HttpResponse.json({
        entries: [
          {
            id: "a1",
            kind: "change",
            code: "loan.security_added",
            occurred_at: "2026-03-09T10:00:00Z",
            actor: "ops@example.test",
            previous_status: "",
            new_status: "",
            note: "",
            details: { security_id: "s1", security_type: "personal_guarantee", status: "in_place" }
          },
          {
            id: "e1",
            kind: "event",
            code: "status_thresholds_changed",
            occurred_at: "2026-03-08T10:00:00Z",
            actor: "lead@example.test",
            previous_status: "late",
            new_status: "late",
            note: "Contract clause 7.2",
            details: { effective: { late_days: 20, default_days: 90, source: "contract" } }
          }
        ]
      })
    ),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/history`);

  const table = await screen.findByRole("table", { name: "Loan history" }, { timeout: 10_000 });
  const [, first, second] = within(table).getAllByRole("row");
  expect(within(first).getByText("Security added")).toBeInTheDocument();
  expect(within(first).getByText("Security: Personal Guarantee · Status: In Place")).toBeInTheDocument();
  expect(within(first).getByText("ops@example.test")).toBeInTheDocument();
  expect(within(second).getByText("Late and default days changed")).toBeInTheDocument();
  expect(within(second).getByText("Contract clause 7.2 · Late from day 20, Default from day 90 (Contract)")).toBeInTheDocument();
}, 20_000);

test("the loan list shows Coming soon, contract days, termination and the securities", async () => {
  const listed = {
    ...adminLoan,
    coming_soon_at: "2026-03-01T09:00:00Z",
    planned_opening_date: "2026-04-15",
    opening_alert_count: 3,
    late_threshold_days: 20,
    default_threshold_days: 90,
    contract_terminated_on: "2026-03-05",
    security_overview: [
      { security_type: "real_estate", status: "in_place" },
      { security_type: "personal_guarantee", status: "released" }
    ]
  };
  server.use(http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([listed])), ...adminHandlers());
  renderAdmin("/admin/loans");

  const table = await screen.findByRole("table", { name: "Admin loans" }, { timeout: 10_000 });
  expect(within(table).getByText("Coming soon · opens 15 Apr 2026 · 3 investors wait for the email")).toBeInTheDocument();
  expect(within(table).getByText("Contract days: Late from day 20, Default from day 90")).toBeInTheDocument();
  expect(within(table).getByText("Contract terminated 5 Mar 2026")).toBeInTheDocument();
  expect(within(table).getByText("Securities: Property mortgage, Personal guarantee (released)")).toBeInTheDocument();
}, 20_000);

test("a superadmin changes the platform's late and default days with a reason", async () => {
  const puts: Array<Record<string, unknown>> = [];
  const days = (late: number, defaulted: number, reason: string) => ({
    late_days: late,
    default_days: defaulted,
    default_late_days: 15,
    default_default_days: 60,
    maximum_days: 365,
    last_change: reason ? { changed_at: "2026-03-10T10:00:00Z", changed_by_email: "sa@example.test", reason } : null
  });
  server.use(
    http.get("*/api/v1/auth/me/", () =>
      HttpResponse.json(
        getV1AuthMeRetrieveResponseMock({
          user: {
            id: "00000000-0000-4000-8000-0000000000sa",
            email: "sa@example.test",
            full_name: "Super Admin",
            investor_reference: null,
            account_type: "superadmin",
            status: "active",
            phone_verified: true,
            marketing_consent: false,
            number_format: "european",
            language: "en",
            pin_set: false,
            pin_locked_until: null,
            second_factor: "app",
            phone_number_masked: ""
          },
          qa_controls_available: false,
          platform_business_date: "2026-03-10"
        })
      )
    ),
    http.get("*/api/v1/admin/platform-features/", () => HttpResponse.json({ features: [] })),
    http.get("*/api/v1/admin/loan-status-days/", () => HttpResponse.json(days(15, 60, ""))),
    http.put("*/api/v1/admin/loan-status-days/", async ({ request }) => {
      puts.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(days(20, 90, "Owner decision"));
    }),
    ...adminHandlers()
  );
  const client = renderAdmin("/admin/settings");

  const late = await screen.findByLabelText(/Late from day/, {}, { timeout: 10_000 });
  expect(screen.getByText("Never changed")).toBeInTheDocument();
  fireEvent.change(late, { target: { value: "20" } });
  act(() => { client.setQueryData(getV1AdminLoanStatusDaysRetrieveQueryKey(), days(15, 75, "Updated elsewhere")); });
  await waitFor(() => expect(screen.getByLabelText(/Default from day/)).toHaveValue("75"));
  expect(late).toHaveValue("20");
  fireEvent.change(screen.getByLabelText(/Default from day/), { target: { value: "90" } });
  fireEvent.change(screen.getByLabelText(/Reason for the new days/), { target: { value: "Owner decision" } });
  fireEvent.click(screen.getByRole("button", { name: "Save the days" }));

  await waitFor(() => expect(puts).toEqual([{ late_days: 20, default_days: 90, reason: "Owner decision" }]));
  expect(await screen.findByText(/Loans without contract days are Late from day 20/)).toBeInTheDocument();
}, 20_000);

const security = (id: string, type: string, documents: Array<{ id: string; display_name: string }> = []) => ({
  id,
  position: 0,
  security_type: type,
  is_guarantee: type.endsWith("guarantee"),
  description: "",
  holder_name: "",
  rank: null,
  status: "in_place",
  value_minor: 100_000,
  valuation_date: null,
  valuation_source: "",
  appraiser: "",
  prior_ranking_debt_minor: null,
  insurance: "",
  undertaking_scope: "",
  undertaking_limit_minor: null,
  is_main: id === "s1",
  counts_in_ltv: !type.endsWith("guarantee"),
  valuation_currency: "",
  valuation_amount_minor: null,
  valuation_fx_rate: null,
  valuation_fx_rate_date: null,
  documents
});

test("a draft's securities move up or down and show the documents they rely on", async () => {
  const moves: Array<{ id: string; body: unknown }> = [];
  const saves: Array<Record<string, unknown>> = [];
  // Regression S09: the linkable documents include the files uploaded to the loan, with their check.
  const documents = [
    { id: "d1", display_name: "Land register extract", source: "loan", checked: true },
    { id: "d2", display_name: "Valuation report", source: "borrower", checked: false }
  ];
  server.use(
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([{ ...adminLoan, status: "draft" }])),
    http.get("*/api/v1/loans/admin/loans/:loanId/", () => HttpResponse.json({ ...adminLoan, status: "draft" })),
    http.get("*/api/v1/loans/admin/loans/:loanId/securities/", () =>
      HttpResponse.json({ securities: [security("s1", "real_estate", [documents[0]]), security("s2", "equipment")], borrower_documents: documents })
    ),
    http.post("*/api/v1/loans/admin/loans/:loanId/securities/:securityId/move/", async ({ params, request }) => {
      moves.push({ id: String(params.securityId), body: await request.json() });
      return HttpResponse.json({ securities: [security("s2", "equipment"), security("s1", "real_estate", [documents[0]])], borrower_documents: documents });
    }),
    http.put("*/api/v1/loans/admin/loans/:loanId/securities/:securityId/", async ({ request }) => {
      saves.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(security("s1", "real_estate", documents));
    }),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/securities`);

  // The loan-document upload form below also offers "Land register extract" as a document
  // type, so the rows are found through their buttons and the table.
  expect(await screen.findByRole("button", { name: "Move Property mortgage up" }, { timeout: 10_000 })).toBeDisabled();
  const securitiesTable = screen.getByRole("button", { name: "Move Property mortgage up" }).closest("table") as HTMLElement;
  expect(within(securitiesTable).getByText("Land register extract")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Move Equipment pledge up" }));
  await waitFor(() => expect(moves).toEqual([{ id: "s2", body: { direction: "up" } }]));

  fireEvent.click(within(securitiesTable).getAllByRole("button", { name: "Edit" })[0]);
  const valuation = await screen.findByRole("checkbox", { name: /^Valuation report · borrower's Credit file · waits for its check/ });
  expect(screen.getByRole("checkbox", { name: /^Land register extract · uploaded to this loan · checked/ })).toBeChecked();
  fireEvent.click(valuation);
  // F16: the value counts in the loan-to-value; excluding it is not a release.
  const counts = screen.getByRole("checkbox", { name: /Counts in the loan-to-value/ });
  expect(counts).toBeChecked();
  fireEvent.click(counts);
  fireEvent.click(screen.getByRole("button", { name: "Save security" }));
  await waitFor(() => expect(saves[0]?.document_ids).toEqual(["d1", "d2"]));
  expect(saves[0]).toMatchObject({ counts_in_ltv: false, status: "in_place", valuation_currency: "", asset_reference: "" });
}, 20_000);

test("regression S09: a failed securities load says so instead of 'No security is recorded yet'", async () => {
  server.use(
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([{ ...adminLoan, status: "draft" }])),
    http.get("*/api/v1/loans/admin/loans/:loanId/", () => HttpResponse.json({ ...adminLoan, status: "draft" })),
    http.get("*/api/v1/loans/admin/loans/:loanId/securities/", () => HttpResponse.json({ detail: "Server error." }, { status: 500 })),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/securities`);

  expect(await screen.findByText("Could not load the securities", undefined, { timeout: 10_000 })).toBeInTheDocument();
  expect(screen.queryByText(/No security is recorded yet/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
}, 20_000);

test("C06: the main security is chosen explicitly and a valuation in another currency is converted", async () => {
  const mains: string[] = [];
  const creates: Array<Record<string, unknown>> = [];
  server.use(
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([{ ...adminLoan, status: "draft" }])),
    http.get("*/api/v1/loans/admin/loans/:loanId/", () => HttpResponse.json({ ...adminLoan, status: "draft" })),
    http.get("*/api/v1/loans/admin/loans/:loanId/securities/", () =>
      HttpResponse.json({ securities: [security("s1", "real_estate"), security("s2", "equipment")], borrower_documents: [] })
    ),
    http.post("*/api/v1/loans/admin/loans/:loanId/securities/:securityId/main/", ({ params }) => {
      mains.push(String(params.securityId));
      return HttpResponse.json({ securities: [{ ...security("s1", "real_estate"), is_main: false }, { ...security("s2", "equipment"), is_main: true }], borrower_documents: [] });
    }),
    http.post("*/api/v1/loans/admin/loans/:loanId/securities/", async ({ request }) => {
      creates.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(security("s3", "vehicle"), { status: 201 });
    }),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/securities`);

  expect(await screen.findByText("Main", {}, { timeout: 10_000 })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Make main" }));
  await waitFor(() => expect(mains).toEqual(["s2"]));
  expect(await screen.findByText("Main security saved. It gives the loan's summary.")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Add a security" }));
  fireEvent.change(screen.getByLabelText("Security type"), { target: { value: "vehicle" } });
  expect(screen.queryByRole("option", { name: "Invoices" })).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Valuation currency/), { target: { value: "eur" } });
  fireEvent.click(screen.getByRole("button", { name: "Add security" }));
  expect(screen.getByText(/Enter the value in EUR, the rate to/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Value in EUR/), { target: { value: "100000" } });
  fireEvent.change(screen.getByLabelText(/^Rate/), { target: { value: "0.95" } });
  fireEvent.change(screen.getByLabelText(/Date of the rate/), { target: { value: "2026-11-02" } });
  fireEvent.click(screen.getByRole("button", { name: "Add security" }));
  await waitFor(() => expect(creates).toHaveLength(1));
  expect(creates[0]).toMatchObject({
    security_type: "vehicle",
    valuation_currency: "EUR",
    valuation_amount_minor: 100000,
    valuation_fx_rate: "0.95",
    valuation_fx_rate_date: "2026-11-02",
    counts_in_ltv: true
  });
}, 20_000);

test("removed recovery entries show the reason and who recorded and removed them", async () => {
  server.use(
    http.get("*/api/v1/servicing/admin/loans/:loanId/recovery-stages/", () =>
      HttpResponse.json({
        stages: [
          {
            id: "r1",
            status: "done",
            title: "Reminder sent",
            occurred_on: "2026-03-01",
            investor_note: "",
            created_at: "2026-03-01T09:00:00Z",
            recorded_by_email: "ops@example.test",
            removed_at: "2026-03-02T09:00:00Z",
            removed_reason: "Wrong loan.",
            removed_by_email: "lead@example.test"
          }
        ]
      })
    ),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/recovery_stages`);

  fireEvent.click(await screen.findByText("1 removed entry is kept for the audit", {}, { timeout: 10_000 }));
  const table = screen.getByRole("table", { name: "Removed recovery entries" });
  expect(within(table).getByText("Wrong loan.")).toBeInTheDocument();
  expect(within(table).getByText(/ops@example\.test/)).toBeInTheDocument();
  expect(within(table).getByText(/lead@example\.test/)).toBeInTheDocument();
}, 20_000);

test("the credit file editor takes figures in currency units, checks them and shows last year", async () => {
  const saves: Array<Record<string, unknown>> = [];
  const borrower = { id: "b0000000-0000-4000-8000-000000000001", legal_name: "Packaging Works AG", financials_currency: "CHF" };
  const year2024 = { id: "y24", year: 2024, period_end: "2024-12-31", currency: "CHF", source_document: null, revenue_minor: 1_120_000_000 };
  server.use(
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([{ ...getV1EntitiesAdminBorrowersListResponseMock()[0], ...borrower }])),
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/financial-years/", () => HttpResponse.json({ financial_years: [year2024] })),
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/debt-facilities/", () => HttpResponse.json({ debt_facilities: [] })),
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/documents/", () => HttpResponse.json([])),
    http.post("*/api/v1/entities/admin/borrowers/:borrowerId/financial-years/", async ({ request }) => {
      saves.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ ...year2024, id: "y25", year: 2025 }, { status: 201 });
    }),
    ...adminHandlers()
  );
  renderAdmin("/admin/loans");

  fireEvent.click(await screen.findByRole("button", { name: "Credit file" }, { timeout: 10_000 }));
  fireEvent.click(await screen.findByRole("button", { name: "Add a financial year" }));
  const revenue = screen.getByLabelText("Revenue");
  expect(screen.getByText(/2024: CHF 11'200'000\.00/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Financial year"), { target: { value: "2025" } });
  fireEvent.change(revenue, { target: { value: "1'000" } });
  expect(screen.getByText(/without separators/)).toBeInTheDocument();
  fireEvent.change(revenue, { target: { value: "1000" } });
  fireEvent.change(screen.getByLabelText("Materials & purchased services"), { target: { value: "300" } });
  fireEvent.change(screen.getByLabelText("Staff costs"), { target: { value: "200" } });
  fireEvent.change(screen.getByLabelText("Other operating costs"), { target: { value: "100" } });
  fireEvent.change(screen.getByLabelText("Depreciation"), { target: { value: "50" } });
  fireEvent.change(screen.getByLabelText("Operating profit"), { target: { value: "300" } });
  const checks = screen.getByRole("list", { name: "Checks of the figures" });
  expect(within(checks).getByText(/✗ Revenue less operating costs = operating profit: CHF 350\.00 \(entered CHF 300\.00\)/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save financial year" })).toBeDisabled();

  fireEvent.change(screen.getByLabelText("Operating profit"), { target: { value: "350.50" } });
  fireEvent.change(screen.getByLabelText("Revenue"), { target: { value: "1000.50" } });
  fireEvent.click(screen.getByRole("button", { name: "Save financial year" }));
  await waitFor(() => expect(saves).toHaveLength(1));
  const amounts = saves[0].amounts as Record<string, number | null>;
  expect([amounts.revenue_minor, amounts.operating_profit_minor, amounts.net_profit_minor]).toEqual([100_050, 35_050, null]);
}, 20_000);

test("the credit file uploads a document with its details, confirms its check and links it as a source", async () => {
  const uploads: Array<Record<string, FormDataEntryValue>> = [];
  const checks: Array<Record<string, unknown>> = [];
  const yearSaves: Array<Record<string, unknown>> = [];
  const borrower = { id: "b0000000-0000-4000-8000-000000000002", legal_name: "Upload Works AG", financials_currency: "CHF" };
  const uploaded = {
    id: "d0000000-0000-4000-8000-000000000001",
    borrower_id: borrower.id,
    document_type: "financials",
    display_name: "Annual statements 2025",
    description: "",
    stored_file_id: 1,
    investor_visible: true,
    category: "Financial statements",
    document_date: "2026-03-31",
    period_label: "FY 2025",
    issuer: "Audit Partners AG",
    version: "1.0",
    document_status: "Signed",
    created_by_admin_id: "a0000000-0000-4000-8000-000000000001",
    created_by_account_type: "admin",
    created_at: "2026-12-07T09:00:00Z",
    updated_at: "2026-12-07T09:00:00Z",
    checked: false,
    size_bytes: 1200,
    checksum_sha256: "ab".repeat(32),
    original_filename: "statements.pdf"
  };
  let documents: Array<typeof uploaded> = [];
  server.use(
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([{ ...getV1EntitiesAdminBorrowersListResponseMock()[0], ...borrower }])),
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/financial-years/", () => HttpResponse.json({ financial_years: [] })),
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/debt-facilities/", () => HttpResponse.json({ debt_facilities: [] })),
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/documents/", () => HttpResponse.json(documents)),
    http.post("*/api/v1/entities/admin/borrowers/:borrowerId/documents/upload/", async ({ request }) => {
      uploads.push(Object.fromEntries((await request.formData()).entries()));
      documents = [uploaded];
      return HttpResponse.json(uploaded, { status: 201 });
    }),
    http.post("*/api/v1/entities/admin/borrowers/:borrowerId/documents/:documentId/check/", async ({ request }) => {
      checks.push((await request.json()) as Record<string, unknown>);
      documents = [{ ...uploaded, checked: true }];
      return HttpResponse.json(documents[0]);
    }),
    http.post("*/api/v1/entities/admin/borrowers/:borrowerId/financial-years/", async ({ request }) => {
      yearSaves.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ id: "y25", year: 2025, period_end: "2025-12-31", currency: "CHF", source_document: { id: uploaded.id, display_name: uploaded.display_name } }, { status: 201 });
    }),
    ...adminHandlers()
  );
  renderAdmin("/admin/loans");

  fireEvent.click(await screen.findByRole("button", { name: "Credit file" }, { timeout: 10_000 }));
  expect(await screen.findByText("No document is uploaded for this borrower.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Upload document" }));
  const form = screen.getByRole("form", { name: "Upload a borrower document" });
  const file = new File(["%PDF-1.4 statements"], "statements.pdf", { type: "application/pdf" });
  fireEvent.change(within(form).getByLabelText("File"), { target: { files: [file] } });
  fireEvent.change(within(form).getByLabelText("Document name"), { target: { value: "Annual statements 2025" } });
  fireEvent.change(within(form).getByLabelText("Document type"), { target: { value: "financials" } });
  fireEvent.change(within(form).getByLabelText("Category"), { target: { value: "Financial statements" } });
  fireEvent.change(within(form).getByLabelText("Document date"), { target: { value: "2026-03-31" } });
  fireEvent.change(within(form).getByLabelText("Period"), { target: { value: "FY 2025" } });
  fireEvent.change(within(form).getByLabelText("Issuer"), { target: { value: "Audit Partners AG" } });
  fireEvent.change(within(form).getByLabelText("Version"), { target: { value: "1.0" } });
  fireEvent.change(within(form).getByLabelText("Document status"), { target: { value: "Signed" } });
  fireEvent.click(within(form).getByRole("checkbox", { name: /Show to investors/ }));
  fireEvent.click(within(form).getByRole("button", { name: "Upload document" }));

  await waitFor(() => expect(uploads).toHaveLength(1));
  expect(uploads[0]).toMatchObject({
    display_name: "Annual statements 2025",
    document_type: "financials",
    investor_visible: "true",
    category: "Financial statements",
    document_date: "2026-03-31",
    period_label: "FY 2025",
    issuer: "Audit Partners AG",
    version: "1.0",
    document_status: "Signed"
  });
  expect((uploads[0].file as Blob).size).toBe(file.size);
  expect(await screen.findByText("Waiting for check")).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("SHA-256 of the scanned Annual statements 2025"), { target: { value: "ab".repeat(32) } });
  fireEvent.change(screen.getByLabelText("How Annual statements 2025 was checked"), { target: { value: "Scanned with the office scanner." } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm check" }));
  await waitFor(() => expect(checks).toEqual([{ note: "Scanned with the office scanner.", checksum_sha256: "ab".repeat(32) }]));
  expect(await screen.findByText("Checked")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Add a financial year" }));
  fireEvent.change(screen.getByLabelText("Financial year"), { target: { value: "2025" } });
  fireEvent.change(screen.getByLabelText("Source document"), { target: { value: uploaded.id } });
  fireEvent.click(screen.getByRole("button", { name: "Save financial year" }));
  await waitFor(() => expect(yearSaves).toHaveLength(1));
  expect(yearSaves[0].source_document_id).toBe(uploaded.id);
}, 30_000);

test("a closure task leads to the investor's Help messages, which link back to the task", async () => {
  const investorId = "77777777-7777-4777-8777-777777777777";
  const task = {
    id: "88888888-8888-4888-8888-888888888888",
    task_type: "account_access_review",
    title: "Account closure request CLS-2026-0001",
    priority: "normal",
    status: "open",
    assigned_admin_id: null,
    created_by_id: investorId,
    due_at: null,
    notes: "Account closure request CLS-2026-0001.",
    related_object_type: "InvestorSupportRequest",
    related_object_id: "99999999-9999-4999-8999-999999999999",
    subject_user_id: investorId,
    completed_at: null,
    completion_note: "",
    is_terminal: false,
    created_at: "2026-03-09T09:00:00Z",
    updated_at: "2026-03-09T09:00:00Z"
  };
  const investor = {
    id: investorId,
    email: "una@example.test",
    full_name: "Una Investor",
    investor_reference: "R1",
    account_type: "natural_person_lender",
    status: "active",
    phone_verified: true,
    date_joined: "2026-01-01T09:00:00Z",
    can_impersonate_readonly: false
  };
  server.use(
    http.get("*/api/v1/admin-ops/tasks/", () => HttpResponse.json([task])),
    http.get("*/api/v1/admin-ops/tasks/:taskId/events/", () => HttpResponse.json([])),
    http.get("*/api/v1/admin-ops/users/", () => HttpResponse.json({ count: 1, results: [investor] })),
    http.get("*/api/v1/admin-ops/users/:userId/support-requests/", () =>
      HttpResponse.json({
        support_requests: [
          { id: "s1", reference: "CLS-2026-0001", kind: "account_closure", topic: "", message: "Please close it.", context_label: "", created_at: "2026-03-09T09:00:00Z", admin_task_id: task.id, team_email_status: "sent" },
          { id: "s2", reference: "SUP-2026-0007", kind: "help", topic: "Security", message: "New phone.", context_label: "", created_at: "2026-03-01T09:00:00Z", admin_task_id: null, team_email_status: "sent" }
        ]
      })
    ),
    ...adminHandlers()
  );
  renderAdmin(`/admin/tasks/${task.id}`);

  fireEvent.click(await screen.findByRole("button", { name: "Help messages of the investor" }, { timeout: 10_000 }));
  const table = await screen.findByRole("table", { name: "Help messages and closure requests" });
  expect(within(table).getByText("SUP-2026-0007")).toBeInTheDocument();
  expect(within(table).getByText("Please close it.")).toBeInTheDocument();
  expect(window.location.pathname).toBe(`/admin/users/${investorId}/messages`);
  fireEvent.click(within(table).getByRole("button", { name: "Open task" }));
  await waitFor(() => expect(window.location.pathname).toBe(`/admin/tasks/${task.id}`));
}, 20_000);

test("a check gets its status and the loan gets the standard reporting plan as a proposal", async () => {
  const plans: Array<Record<string, unknown>> = [];
  const checks: Array<Record<string, unknown>> = [];
  const empty = { checks: [], monitoring_frequency: "", monitoring_focus: "", reporting_plan_status: "", reporting_milestones: [] };
  server.use(
    http.get("*/api/v1/loans/admin/loans/:loanId/credit-checks/", () => HttpResponse.json(empty)),
    http.post("*/api/v1/loans/admin/loans/:loanId/credit-checks/", async ({ request }) => {
      checks.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ id: "c1", position: 0, name: "Register", result: "Matched.", source: "", checked_on: null, status: "received" }, { status: 201 });
    }),
    http.put("*/api/v1/loans/admin/loans/:loanId/reporting-plan/", async ({ request }) => {
      plans.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(empty);
    }),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/credit_checks`);

  fireEvent.click(await screen.findByRole("button", { name: "Add a check" }, { timeout: 10_000 }));
  fireEvent.change(screen.getByLabelText("What was checked"), { target: { value: "Register" } });
  fireEvent.change(screen.getByLabelText("Result"), { target: { value: "Matched." } });
  fireEvent.change(screen.getByLabelText("Check status"), { target: { value: "received" } });
  fireEvent.click(screen.getByRole("button", { name: "Save check" }));
  await waitFor(() => expect(checks[0]).toMatchObject({ name: "Register", status: "received" }));

  fireEvent.click(screen.getByRole("button", { name: "Use the standard plan" }));
  expect(screen.getByLabelText("What is reported (step 2)")).toHaveValue("Annual financial statements");
  fireEvent.click(screen.getByRole("button", { name: "Save reporting plan" }));
  await waitFor(() => expect(plans).toHaveLength(1));
  expect(plans[0].status).toBe("proposed");
  expect((plans[0].milestones as unknown[]).length).toBe(3);
}, 20_000);

test("QA 2026-12-04: Manage shows the repayment schedule of a loan after publication", async () => {
  const row = {
    id: "i1",
    schedule_version: 1,
    installment_number: 1,
    due_date: "2026-02-28",
    principal_minor: 1_500_000,
    interest_minor: 26_250,
    total_minor: 1_526_250,
    paid_principal_minor: 1_500_000,
    paid_interest_minor: 26_250,
    outstanding_principal_minor: 0,
    outstanding_interest_minor: 0,
    outstanding_total_minor: 0,
    is_paid: true,
    days_past_due: 0,
    status: "paid",
    row_type: "installment",
    label: "",
    payment_date: "2026-02-27",
    admin_overridden: false
  };
  server.use(
    http.get("*/api/v1/loans/admin/loans/:loanId/schedule/", () =>
      HttpResponse.json([
        row,
        { ...row, id: "i2", installment_number: 2, due_date: "2026-03-31", paid_principal_minor: 0, paid_interest_minor: 0, outstanding_principal_minor: 1_500_000, outstanding_interest_minor: 26_250, outstanding_total_minor: 1_526_250, is_paid: false, days_past_due: 12, status: "overdue", payment_date: null }
      ])
    ),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage`);
  // The loan is late (not a draft): the schedule is one of its actions.
  fireEvent.click(await screen.findByRole("button", { name: /Repayment schedule/ }, { timeout: 10_000 }));

  const table = await screen.findByRole("table", { name: "Repayment schedule" }, { timeout: 10_000 });
  const [, first, second] = within(table).getAllByRole("row");
  expect(first).toHaveTextContent("28 Feb 2026");
  expect(first).toHaveTextContent("Paid");
  expect(first).toHaveTextContent("27 Feb 2026");
  expect(second).toHaveTextContent("31 Mar 2026");
  expect(second).toHaveTextContent("Overdue");
  expect(second).toHaveTextContent("12 days past due");
  expect(within(table).getByRole("rowheader", { name: "Total" })).toBeInTheDocument();
  // What is open of the second instalment: its principal and its interest.
  expect(second).toHaveTextContent("15'262.50");
  expect(within(second).getAllByRole("cell")[0]).toHaveTextContent("2");
}, 20_000);

test("QA 2026-12-04: the order search of Release shows the amount and the status of each order", async () => {
  const orderId = "77777777-7777-4777-8777-777777777777";
  const submitted: unknown[] = [];
  // Funding is open (the deadline is after the business date): an order can be released.
  const published = { ...adminLoan, status: "published", opportunity_status: "open", funding_deadline: "2026-04-30" };
  server.use(
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([published])),
    http.get("*/api/v1/loans/admin/loans/:loanId/", () => HttpResponse.json(published)),
    http.post("*/api/v1/marketplace/primary/admin/orders/:orderId/release-balance/", async ({ request, params }) => {
      submitted.push({ orderId: params.orderId, body: await request.json() });
      return HttpResponse.json({ id: orderId, status: "balance_released" });
    }),
    http.get("*/api/v1/admin-ops/lookups/primary-orders/", () =>
      HttpResponse.json([
        {
          id: orderId,
          kind: "primary_order",
          label: "Alice Lender - History loan",
          meta: "balance_allocated / CHF 4'011.32 reserved",
          payload: { loan_id: adminLoanId, status: "balance_allocated", requested_amount_minor: 400_000, allocated_amount_minor: 400_000, reserved_amount_minor: 401_132, currency: "CHF" }
        },
        {
          id: "other-order", kind: "primary_order", label: "Alice - Other loan", meta: "",
          payload: { loan_id: "other-loan", status: "balance_allocated", display_amount_minor: 10_000, display_amount_kind: "reserved", currency: "CHF" }
        },
        {
          id: "closed-order", kind: "primary_order", label: "Alice - History loan", meta: "",
          payload: { loan_id: adminLoanId, status: "balance_released", display_amount_minor: 10_500, display_amount_kind: "released", reserved_amount_minor: 0, currency: "CHF" }
        }
      ])
    ),
    ...adminHandlers()
  );
  renderAdmin(`/admin/loans/${adminLoanId}/manage/release`);

  const search = await screen.findByLabelText(/Primary order/, undefined, { timeout: 10_000 });
  fireEvent.change(search, { target: { value: "alice" } });
  // The suggestion starts with the amount and the status (a long suggestion is cut at its end).
  const option = await waitFor(() => {
    // The suggestions of this field (the page has other search fields with their own lists).
    const found = document.getElementById(search.getAttribute("list") ?? "")?.querySelector<HTMLOptionElement>("option") ?? null;
    expect(found).not.toBeNull();
    return found as HTMLOptionElement;
  }, { timeout: 5_000 });
  expect(option.value).toMatch(new RegExp(`^CHF 4.011.32 reserved · Balance Allocated · Alice Lender - History loan \\(${orderId}\\)$`));
  const releaseButton = screen.getByRole("button", { name: "Release order balance" });
  fireEvent.change(search, { target: { value: "other-order" } });
  expect(screen.getByText(/open its loan to release it/i)).toBeInTheDocument();
  expect(releaseButton).toBeDisabled();
  fireEvent.change(search, { target: { value: "closed-order" } });
  expect(screen.getByRole("group", { name: "Selected order" })).toHaveTextContent(/105.00 released/);
  expect(releaseButton).toBeDisabled();
  fireEvent.change(search, { target: { value: option.value } });
  const selected = await screen.findByRole("group", { name: "Selected order" });
  expect(selected).toHaveTextContent("CHF 4'011.32");
  expect(selected).toHaveTextContent("reserved");
  expect(selected).toHaveTextContent("Balance Allocated");
  fireEvent.click(screen.getByRole("button", { name: "Release order balance" }));
  const confirmDialog = await screen.findByRole("dialog", { name: "Confirm order balance release" });
  expect(confirmDialog).toHaveTextContent("Amount reserved");
  expect(confirmDialog).toHaveTextContent("Alice Lender - History loan");
  expect(submitted).toEqual([]);
  fireEvent.click(within(confirmDialog).getByRole("button", { name: "Release balance" }));
  await waitFor(() => expect(submitted).toEqual([{ orderId, body: expect.objectContaining({ expected_loan_id: adminLoanId }) }]));
  await waitFor(() => expect(releaseButton).toBeDisabled());
}, 20_000);
