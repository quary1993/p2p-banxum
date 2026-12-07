// IP of Webby-Soft SRL.
// QA 2026-12-04: what an admin saves in an "Edit" form goes to the server and shows again when
// the form opens the next time (borrower with its Swiss UID, the 18.6 terms of a loan draft, a
// dropdown whose stored value is not in its list).
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import type { ComponentType } from "react";
import { beforeAll, expect, test, vi } from "vitest";

import { server } from "../api/mocks/server";
import {
  getOriginatorClaimsAdminOriginatorsListResponseMock,
  getV1AuthMeRetrieveResponseMock,
  getV1EntitiesAdminBorrowersListResponseMock,
  getV1LoansAdminLoansListResponseMock
} from "../api/generated/banxumApi";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let App: ComponentType;
beforeAll(async () => {
  App = (await import("../App")).App;
});

const borrowerId = "77777777-7777-4777-8777-777777777777";
const storedBorrower = {
  ...getV1EntitiesAdminBorrowersListResponseMock()[0],
  id: borrowerId,
  legal_name: "Round Trip AG",
  year_founded: 2011,
  entity_type: "swiss_company",
  kyb_status: "approved",
  compliance_hold: false,
  can_transact: true,
  country: "CH",
  city: "Zug",
  employees: 42,
  employees_year: 2025,
  registration_number: "CH-170.3.012.345-6",
  uid: "",
  business_classification: "Bakery",
  business_classification_public: true,
  registered_address: "Bahnhofstrasse 1, 6300 Zug",
  registered_address_public: false,
  contact_info: "office@round-trip.example",
  contact_info_public: true,
  ownership_structure: "One owner, 100%",
  bank_account_details: { notes: "Account at a Swiss bank" },
  kyb_aml_observations: "No findings.",
  financial_risk: "Seasonal revenue.",
  financials_currency: "CHF",
  assets_minor: 90_000_000,
  liabilities_minor: 40_000_000,
  revenue_last_year_minor: 65_000_000,
  profit_last_year_minor: 5_500_000,
  investor_story: { version: 1, blocks: [] }
};

const loanId = "66666666-6666-4666-8666-666666666667";
const storedLoan = {
  ...getV1LoansAdminLoansListResponseMock()[0],
  id: loanId,
  borrower_id: borrowerId,
  product_type: "direct",
  status: "draft",
  opportunity_status: null,
  title: "Round trip loan",
  investor_summary: "A draft with its own terms.",
  currency: "CHF",
  purpose: "working_capital",
  principal_minor: 3_000_000,
  committed_principal_minor: 0,
  is_refinancing: false,
  interest_rate_bps: 1_000,
  term_months: 12,
  interest_only_months: 0,
  repayment_type: "equal_installments",
  collateral_type: "real_estate",
  collateral_value_minor: 6_000_000,
  risk_rating: "BBB",
  borrower_success_fee_bps: 200,
  loan_start_date: "2026-04-30",
  first_payment_date: "2026-07-30",
  funding_deadline: "2026-04-15",
  minimum_subscription_bps: 6_500,
  interest_convention: "act_365_fixed",
  payment_frequency: "quarterly",
  grace_business_days: 2,
  penalty_daily_rate_percent: "0.0700",
  penalty_investor_share_bps: 8_000,
  security_overview: [],
  pre_publication_paid_installments: [],
  coming_soon_at: null,
  planned_opening_date: null
};

function adminUser() {
  return http.get("*/api/v1/auth/me/", () =>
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
  );
}

function renderAdmin(path: string) {
  window.history.pushState({}, "", path);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <App />
    </QueryClientProvider>
  );
}

async function openEdit(name: string, title: string) {
  const cell = (await screen.findAllByText(name, {}, { timeout: 10_000 }))[0];
  fireEvent.click(within(cell.closest("tr") as HTMLElement).getByRole("button", { name: "Edit" }));
  return screen.getByRole("dialog", { name: title });
}

test("a Swiss UID added in Edit is sent with every stored field, and Edit shows it again", async () => {
  let borrower: Record<string, unknown> = { ...storedBorrower };
  const patched: Array<Record<string, unknown>> = [];
  let lists = 0;
  server.use(
    adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => {
      lists += 1;
      return HttpResponse.json([borrower]);
    }),
    http.patch("*/api/v1/entities/admin/borrowers/:borrowerId/", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      patched.push(body);
      // The server stores the UID in its standard form.
      borrower = { ...borrower, ...body, uid: "CHE-123.456.788" };
      return HttpResponse.json(borrower);
    }),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([])),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([]))
  );
  renderAdmin("/admin/loans");

  const form = await openEdit("Round Trip AG", "Edit borrower - Round Trip AG");
  const field = (label: string) => within(form).getByLabelText(label);
  // The form shows the stored record.
  expect(field("Swiss UID (CHE-123.456.789)")).toHaveValue("");
  expect(field("Legal name")).toHaveValue("Round Trip AG");
  expect(field("Year founded")).toHaveValue("2011");
  expect(field("Entity type")).toHaveValue("swiss_company");
  expect(field("KYB status")).toHaveValue("approved");
  expect(field("City")).toHaveValue("Zug");
  expect(field("Employees")).toHaveValue("42");
  expect(field("Employees year")).toHaveValue("2025");
  expect(field("Registration number")).toHaveValue("CH-170.3.012.345-6");
  expect(field("Business classification")).toHaveValue("Bakery");
  expect(field("Registered address")).toHaveValue("Bahnhofstrasse 1, 6300 Zug");
  expect(field("Contact info")).toHaveValue("office@round-trip.example");
  expect(field("Ownership")).toHaveValue("One owner, 100%");
  expect(field("Bank accounts")).toHaveValue("Account at a Swiss bank");
  expect(field("KYB/AML observations")).toHaveValue("No findings.");
  expect(field("Financial risk")).toHaveValue("Seasonal revenue.");
  expect(field("Assets minor units")).toHaveValue("90000000");
  expect(field("Liabilities minor units")).toHaveValue("40000000");
  expect(field("Revenue last year minor")).toHaveValue("65000000");
  expect(field("Profit last year minor")).toHaveValue("5500000");
  expect(within(form).getByLabelText("Show business classification to lenders.")).toBeChecked();
  expect(within(form).getByLabelText("Show registered address to lenders.")).not.toBeChecked();
  expect(within(form).getByLabelText("Show contact info to lenders.")).toBeChecked();

  fireEvent.change(field("Swiss UID (CHE-123.456.789)"), { target: { value: "che 123 456 788" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save borrower changes" }));

  await waitFor(() => expect(patched).toHaveLength(1));
  expect(patched[0]).toMatchObject({
    uid: "che 123 456 788",
    legal_name: "Round Trip AG",
    year_founded: 2011,
    entity_type: "swiss_company",
    kyb_status: "approved",
    compliance_hold: false,
    country: "CH",
    city: "Zug",
    employees: 42,
    employees_year: 2025,
    registration_number: "CH-170.3.012.345-6",
    business_classification: "Bakery",
    business_classification_public: true,
    registered_address: "Bahnhofstrasse 1, 6300 Zug",
    registered_address_public: false,
    contact_info: "office@round-trip.example",
    contact_info_public: true,
    ownership_structure: "One owner, 100%",
    bank_account_details: { notes: "Account at a Swiss bank" },
    kyb_aml_observations: "No findings.",
    financial_risk: "Seasonal revenue.",
    financials_currency: "CHF",
    assets_minor: 90_000_000,
    liabilities_minor: 40_000_000,
    revenue_last_year_minor: 65_000_000,
    profit_last_year_minor: 5_500_000
  });

  // The dialog closes and the list is read again; Edit then shows the stored UID.
  await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit borrower - Round Trip AG" })).not.toBeInTheDocument());
  await waitFor(() => expect(lists).toBeGreaterThanOrEqual(2));
  await waitFor(async () => {
    const again = await openEdit("Round Trip AG", "Edit borrower - Round Trip AG");
    try {
      expect(within(again).getByLabelText("Swiss UID (CHE-123.456.789)")).toHaveValue("CHE-123.456.788");
    } finally {
      fireEvent.click(within(again).getByRole("button", { name: /Close/ }));
    }
  });
}, 30_000);

test("Edit shows the 18.6 terms of a loan draft and sends a changed frequency", async () => {
  const patched: Array<Record<string, unknown>> = [];
  server.use(
    adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([storedBorrower])),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([storedLoan])),
    http.patch("*/api/v1/loans/admin/loans/:loanId/", async ({ request }) => {
      patched.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(storedLoan);
    }),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([]))
  );
  renderAdmin("/admin/loans");

  const form = await openEdit("Round trip loan", "Edit loan - Round trip loan");
  const field = (label: string) => within(form).getByLabelText(label);
  expect(field("Payment frequency")).toHaveValue("quarterly");
  expect(field("Payment frequency")).toBeEnabled();
  expect(field("Grace business days")).toHaveValue("2");
  expect(field("Penalty X (% per day)")).toHaveValue("0.07");
  expect(field("Investors' share of penalty X (%)")).toHaveValue("80");
  expect(field("Funding deadline")).toBeRequired();

  // A penalty that is not a number stops the save, with the reason.
  fireEvent.change(field("Penalty X (% per day)"), { target: { value: "five" } });
  expect(within(form).getByText("Penalty X must be a number with at most 4 decimals, for example 0.05.")).toBeInTheDocument();
  expect(within(form).getByRole("button", { name: "Save loan changes" })).toBeDisabled();
  fireEvent.change(field("Penalty X (% per day)"), { target: { value: "0.07" } });

  const share = field("Investors' share of penalty X (%)");
  for (const invalid of ["80.019", "1e2", "100.01"]) {
    fireEvent.change(share, { target: { value: invalid } });
    expect(within(form).getByRole("button", { name: "Save loan changes" })).toBeDisabled();
  }
  fireEvent.change(share, { target: { value: "80.01" } });
  fireEvent.change(field("Payment frequency"), { target: { value: "half_yearly" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save loan changes" }));

  await waitFor(() => expect(patched).toHaveLength(1));
  expect(patched[0]).toMatchObject({
    title: "Round trip loan",
    payment_frequency: "half_yearly",
    grace_business_days: 2,
    penalty_daily_rate_percent: "0.07",
    penalty_investor_share_bps: 8_001,
    minimum_subscription_bps: 6_500,
    funding_deadline: "2026-04-15"
  });
}, 30_000);

// QA 2026-12-07 (owner decision): the borrower success fee is set in the console, 0% to 10%,
// standard 2%, and can change only while the loan is a draft.
test("Edit sends a changed borrower success fee of a draft and refuses a fee above 10%", async () => {
  const patched: Array<Record<string, unknown>> = [];
  server.use(
    adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([storedBorrower])),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([storedLoan])),
    http.patch("*/api/v1/loans/admin/loans/:loanId/", async ({ request }) => {
      patched.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(storedLoan);
    }),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([]))
  );
  renderAdmin("/admin/loans");

  const form = await openEdit("Round trip loan", "Edit loan - Round trip loan");
  const fee = within(form).getByLabelText("Borrower success fee (%)");
  expect(fee).toHaveValue("2");
  expect(fee).not.toHaveAttribute("readonly");
  const save = within(form).getByRole("button", { name: "Save loan changes" });
  for (const invalid of ["12", "10.01", "2.555", "-1", "two"]) {
    fireEvent.change(fee, { target: { value: invalid } });
    expect(within(form).getByText(/The borrower success fee must be between 0% and 10%/)).toBeInTheDocument();
    expect(save).toBeDisabled();
  }
  fireEvent.change(fee, { target: { value: "2.5" } });
  expect(within(form).queryByText(/The borrower success fee must be between 0% and 10%/)).not.toBeInTheDocument();
  fireEvent.click(save);

  await waitFor(() => expect(patched).toHaveLength(1));
  expect(patched[0]).toMatchObject({ title: "Round trip loan", borrower_success_fee_bps: 250 });
}, 30_000);

test("Create loan draft starts with a 2% borrower success fee and refuses a fee above 10%", async () => {
  server.use(
    adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([storedBorrower])),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([storedLoan])),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([]))
  );
  renderAdmin("/admin/loans");
  await screen.findAllByText("Round trip loan", {}, { timeout: 10_000 });

  fireEvent.click(screen.getByRole("button", { name: "Create direct loan" }));
  const form = screen.getByRole("dialog", { name: "Create loan draft" });
  const fee = within(form).getByLabelText("Borrower success fee (%)");
  expect(fee).toHaveValue("2");
  fireEvent.change(fee, { target: { value: "10.5" } });
  expect(within(form).getByText(/The borrower success fee must be between 0% and 10%/)).toBeInTheDocument();
  expect(within(form).getByRole("button", { name: "Create loan draft" })).toBeDisabled();
  fireEvent.change(fee, { target: { value: "10" } });
  expect(within(form).queryByText(/The borrower success fee must be between 0% and 10%/)).not.toBeInTheDocument();
  // Investor GTC 22.2: a new loan is open to all investors unless the admin ticks the box.
  const swissOnly = within(form).getByRole("checkbox", { name: /Swiss tax residents only/ });
  expect(swissOnly).not.toBeChecked();
  expect(swissOnly).toBeEnabled();
}, 30_000);

test("after publication the 18.6 terms are shown but cannot be changed or sent", async () => {
  const patched: Array<Record<string, unknown>> = [];
  const published = { ...storedLoan, status: "published", title: "Published terms loan" };
  server.use(
    adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([storedBorrower])),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([published])),
    http.patch("*/api/v1/loans/admin/loans/:loanId/", async ({ request }) => {
      patched.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(published);
    }),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([]))
  );
  renderAdmin("/admin/loans");

  const form = await openEdit("Published terms loan", "Edit loan - Published terms loan");
  expect(within(form).getByLabelText("Payment frequency")).toHaveValue("quarterly");
  expect(within(form).getByLabelText("Payment frequency")).toBeDisabled();
  expect(within(form).getByLabelText("Funding deadline")).toHaveAttribute("readonly");
  expect(within(form).getByLabelText("Grace business days")).toHaveAttribute("readonly");
  expect(within(form).getByLabelText("Penalty X (% per day)")).toHaveAttribute("readonly");
  expect(within(form).getByLabelText("Investors' share of penalty X (%)")).toHaveAttribute("readonly");
  expect(within(form).getByLabelText("Borrower success fee (%)")).toHaveValue("2");
  expect(within(form).getByLabelText("Borrower success fee (%)")).toHaveAttribute("readonly");
  // Investor GTC 22.2: the Swiss-tax-residents-only flag is frozen at publication.
  expect(within(form).getByRole("checkbox", { name: /Swiss tax residents only/ })).toBeDisabled();

  fireEvent.change(within(form).getByLabelText("Title"), { target: { value: "Published terms loan (new title)" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save loan changes" }));

  await waitFor(() => expect(patched).toHaveLength(1));
  expect(patched[0]).toMatchObject({ title: "Published terms loan (new title)" });
  for (const key of ["payment_frequency", "grace_business_days", "penalty_daily_rate_percent", "penalty_investor_share_bps", "borrower_success_fee_bps", "swiss_tax_residents_only"]) {
    expect(patched[0]).not.toHaveProperty(key);
  }
}, 30_000);

test("editing a borrower does not fill in an unknown country or financial currency", async () => {
  const borrower = { ...storedBorrower, country: "", financials_currency: "", assets_minor: null,
    liabilities_minor: null, revenue_last_year_minor: null, profit_last_year_minor: null };
  const patched: unknown[] = [];
  server.use(adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([borrower])),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([])),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([])),
    http.patch("*/api/v1/entities/admin/borrowers/:id/", async ({ request }) => {
      patched.push(await request.json());
      return HttpResponse.json(borrower);
    }));
  renderAdmin("/admin/loans");
  const form = await openEdit("Round Trip AG", "Edit borrower - Round Trip AG");
  expect(within(form).getByLabelText("Country")).toHaveValue("");
  expect(within(form).getByLabelText("Financials currency")).toHaveValue("");
  fireEvent.change(within(form).getByLabelText("City"), { target: { value: "Basel" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save borrower changes" }));
  await waitFor(() => expect(patched[0]).toMatchObject({ country: "", financials_currency: "", city: "Basel" }));
}, 30_000);

test("a dropdown shows the stored value when the value is not in its list", async () => {
  const originator = {
    ...getOriginatorClaimsAdminOriginatorsListResponseMock()[0],
    id: "55555555-5555-4555-8555-555555555555",
    legal_name: "Archive Originator AG",
    public_name: "Archive Originator",
    status: "archived",
    founded_year: 2010,
    default_premium_fee_bps: 5_000,
    investor_story: { version: 1, blocks: [] }
  };
  server.use(
    adminUser(),
    http.get("*/api/v1/entities/admin/borrowers/", () => HttpResponse.json([])),
    http.get("*/api/v1/loans/admin/loans/", () => HttpResponse.json([])),
    http.get("*/api/v1/originator-claims/admin/originators/", () => HttpResponse.json([originator]))
  );
  renderAdmin("/admin/loans");

  const form = await openEdit("Archive Originator", "Edit Loan Originator - Archive Originator");
  const status = within(form).getByLabelText("Status") as HTMLSelectElement;
  expect(status).toHaveValue("archived");
  expect(status.selectedOptions[0]).toHaveTextContent("Archived");
  expect([...status.options].map((option) => option.value)).toEqual(["archived", "inactive", "active", "blocked"]);
}, 30_000);
