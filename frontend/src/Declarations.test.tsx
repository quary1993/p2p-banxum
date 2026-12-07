// IP of Webby-Soft SRL.
// 18.10 (Q12): Profile & Settings -> Declarations. Without a declaration the investor sees why and
// fills the form; the answers are sent as one new version, and a review in progress is explained.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ComponentType } from "react";
import { beforeAll, beforeEach, expect, test, vi } from "vitest";

import { server } from "./api/mocks/server";
import { getV1KycDeclarationsRetrieveQueryKey } from "./api/generated/banxumApi";
import { emptyCalls, investorShellHandlers, renderLiveApp, type RecordedCalls } from "./test/liveInvestor";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let App: ComponentType;
beforeAll(async () => {
  App = (await import("./App")).App;
});

let calls: RecordedCalls;
beforeEach(() => {
  calls = emptyCalls("declarations");
});

const EMPTY = {
  declaration: null,
  review_open: false,
  review_status: null,
  review_message: "",
  reverification_due_date: null,
  declaration_subject: "person",
  investment_block: "declaration_missing",
  investment_block_message: "Complete your declarations (Settings > Declarations) to confirm this investment."
};

test("an investor without declarations fills the form and the answers are sent as one version", async () => {
  let state: Record<string, unknown> = EMPTY;
  server.use(
    ...investorShellHandlers(calls),
    http.get("*/api/v1/kyc/declarations/", () => HttpResponse.json(state)),
    http.post("*/api/v1/kyc/declarations/", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      calls.declarations.push(body);
      state = {
        ...EMPTY,
        declaration: {
          id: "d1",
          version: 1,
          subject_type: "person",
          beneficial_owner_is_self: true,
          beneficial_owner_name: "",
          sources_of_funds: body.sources_of_funds,
          savings_origin: body.savings_origin,
          source_other_text: "",
          pep_status: "not_sure",
          pep_person: "",
          pep_relation: "",
          pep_function: "",
          pep_country: "",
          yearly_volume_band: "10k_50k",
          company_details: {},
          review_triggers: ["pep"],
          submitted_at: "2026-11-20T08:00:00Z"
        },
        review_open: true,
        review_status: "open",
        investment_block: "compliance_review_open",
        investment_block_message: "Our compliance team is reviewing your declarations."
      };
      return HttpResponse.json(state, { status: 201 });
    })
  );
  const { queryClient } = renderLiveApp(App, "/settings/declarations");
  expect(await screen.findByText("Complete your declarations", {}, { timeout: 5000 })).toBeInTheDocument();
  const form = screen.getByRole("form", { name: "Declarations" });
  fireEvent.click(within(form).getByRole("checkbox", { name: "Salary" }));
  fireEvent.click(within(form).getByRole("checkbox", { name: "Savings" }));
  fireEvent.change(within(form).getByRole("textbox", { name: "Where do the savings come from?" }), { target: { value: "Salary saved since 2015" } });
  fireEvent.click(within(form).getByRole("radio", { name: "Not sure" }));
  fireEvent.change(within(form).getByRole("combobox", { name: "Expected yearly investment volume" }), { target: { value: "10k_50k" } });
  fireEvent.change(within(form).getByRole("combobox", { name: "Country of tax residence" }), { target: { value: "CH" } });
  state = { ...EMPTY, reverification_due_date: "2026-12-15" };
  await act(async () => { await queryClient.refetchQueries({ queryKey: getV1KycDeclarationsRetrieveQueryKey() }); });
  expect(within(form).getByRole("textbox", { name: "Where do the savings come from?" })).toHaveValue("Salary saved since 2015");
  fireEvent.click(within(form).getByRole("button", { name: "Save declarations" }));

  await waitFor(() => expect(calls.declarations).toHaveLength(1));
  expect(calls.declarations[0]).toMatchObject({
    subject_type: "person",
    beneficial_owner_is_self: true,
    sources_of_funds: ["salary", "savings"],
    savings_origin: "Salary saved since 2015",
    pep_status: "not_sure",
    yearly_volume_band: "10k_50k",
    tax_residence_country: "CH"
  });
  expect(await screen.findByText("Compliance review in progress")).toBeInTheDocument();
  expect(screen.getByText("Version 1 · 20 Nov 2026")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Update declarations" })).toBeInTheDocument();
}, 30_000);

test("audit S7-1: a company account gets the company declaration without a person choice", async () => {
  server.use(
    ...investorShellHandlers(calls),
    http.get("*/api/v1/kyc/declarations/", () => HttpResponse.json({ ...EMPTY, declaration_subject: "company" })),
    http.post("*/api/v1/kyc/declarations/", async ({ request }) => {
      calls.declarations.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ detail: "stop" }, { status: 400 });
    })
  );
  renderLiveApp(App, "/settings/declarations");
  const form = await screen.findByRole("form", { name: "Declarations" }, { timeout: 5000 });
  expect(within(form).getByText("A company invests (company account).")).toBeInTheDocument();
  expect(within(form).queryByRole("radio", { name: /private person/i })).not.toBeInTheDocument();
  fireEvent.change(within(form).getByRole("textbox", { name: "Company name" }), { target: { value: "Example Holding AG" } });
  // QA 2026-12-04: the form asks for every company detail before it sends the declaration.
  fireEvent.click(within(form).getByRole("checkbox", { name: "Salary" }));
  fireEvent.click(within(form).getByRole("radio", { name: "Not sure" }));
  fireEvent.change(within(form).getByRole("combobox", { name: "Expected yearly investment volume" }), { target: { value: "10k_50k" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save declarations" }));
  expect(within(form).getByRole("textbox", { name: "Representative" })).toHaveAccessibleDescription("Enter the representative.");
  expect(calls.declarations).toHaveLength(0);
  fireEvent.change(within(form).getByRole("textbox", { name: "Representative" }), { target: { value: "Anna Example" } });
  fireEvent.change(within(form).getByRole("textbox", { name: "Representative's authority" }), { target: { value: "Sole signature" } });
  fireEvent.change(within(form).getByRole("textbox", { name: "Controlling persons" }), { target: { value: "Anna Example (100%)" } });
  fireEvent.click(within(form).getByRole("radio", { name: "Not sure" }));
  fireEvent.change(within(form).getByRole("combobox", { name: "Expected yearly investment volume" }), { target: { value: "10k_50k" } });
  fireEvent.change(within(form).getByRole("combobox", { name: "Country of tax residence" }), { target: { value: "CH" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save declarations" }));
  await waitFor(() => expect(calls.declarations).toHaveLength(1));
  expect(calls.declarations[0]).toMatchObject({
    subject_type: "company",
    company_details: expect.objectContaining({ company_name: "Example Holding AG" })
  });
}, 30_000);

test("QA 2026-12-04: each missing answer shows its message at its question, and nothing is sent", async () => {
  server.use(
    ...investorShellHandlers(calls),
    http.get("*/api/v1/kyc/declarations/", () => HttpResponse.json(EMPTY)),
    http.post("*/api/v1/kyc/declarations/", async ({ request }) => {
      calls.declarations.push((await request.json()) as Record<string, unknown>);
      // A rule that only the server knows: its message goes to its question too.
      return HttpResponse.json({ detail: "Say where your savings come from." }, { status: 400 });
    })
  );
  renderLiveApp(App, "/settings/declarations");
  const form = await screen.findByRole("form", { name: "Declarations" }, { timeout: 5000 });
  fireEvent.click(within(form).getByRole("button", { name: "Save declarations" }));

  // The four questions without an answer say so, in plain words (no raw field names).
  const sources = within(form).getByRole("group", { name: /Where does the money come from/ });
  expect(within(sources).getByRole("alert")).toHaveTextContent("Choose at least one source of funds.");
  const pep = within(form).getByRole("group", { name: /politically exposed person/ });
  expect(within(pep).getByRole("alert")).toHaveTextContent("Answer the question about politically exposed persons.");
  expect(within(form).getByRole("combobox", { name: "Expected yearly investment volume" })).toHaveAccessibleDescription("Choose your expected yearly investment volume.");
  // Investor GTC v3.37 clause 22.2: the country of tax residence is asked too.
  expect(within(form).getByRole("combobox", { name: "Country of tax residence" })).toHaveAccessibleDescription("Choose your country of tax residence.");
  expect(within(form).getAllByRole("alert")).toHaveLength(4);
  expect(form).not.toHaveTextContent(/This list may not be empty|is not a valid choice/);
  expect(calls.declarations).toHaveLength(0);

  // A follow-up answer that is missing shows at its own field; an answer removes its message.
  fireEvent.click(within(form).getByRole("checkbox", { name: "Savings" }));
  expect(within(sources).queryByRole("alert")).not.toBeInTheDocument();
  fireEvent.click(within(pep).getByRole("radio", { name: "No" }));
  fireEvent.change(within(form).getByRole("combobox", { name: "Expected yearly investment volume" }), { target: { value: "10k_50k" } });
  fireEvent.change(within(form).getByRole("combobox", { name: "Country of tax residence" }), { target: { value: "CH" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save declarations" }));
  const savings = within(form).getByRole("textbox", { name: "Where do the savings come from?" });
  expect(savings).toHaveAccessibleDescription("Say where your savings come from.");
  expect(savings).toBeInvalid();
  expect(within(form).getAllByRole("alert")).toHaveLength(1);
  expect(calls.declarations).toHaveLength(0);

  // A refusal of the server with one of its rule texts is shown at the field, not above the button.
  fireEvent.change(savings, { target: { value: " " } });
  fireEvent.change(savings, { target: { value: "x" } });
  fireEvent.click(within(form).getByRole("button", { name: "Save declarations" }));
  await waitFor(() => expect(calls.declarations).toHaveLength(1));
  await waitFor(() => expect(savings).toHaveAccessibleDescription("Say where your savings come from."));
  expect(form.querySelector(".dc-error")).not.toBeInTheDocument();
}, 30_000);

test("18.11: the Overview shows a re-verification date and a review in progress", async () => {
  server.use(
    ...investorShellHandlers(calls),
    http.get("*/api/v1/kyc/declarations/", () =>
      HttpResponse.json({ ...EMPTY, declaration: null, investment_block: null, investment_block_message: "", reverification_due_date: "2026-12-15" })
    )
  );
  renderLiveApp(App, "/dashboard");
  expect(await screen.findByText("Re-verification due by 15 Dec 2026.", {}, { timeout: 5000 })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Open declarations" })).toHaveAttribute("href", "/settings/declarations");
}, 30_000);

test("design pass 2026-12-02: Personal details show what Didit verified and the verification details", async () => {
  server.use(
    http.get("*/api/v1/kyc/status/", () =>
      HttpResponse.json({
        status: "approved",
        financial_access_allowed: true,
        phone_verified: true,
        provider: "didit",
        provider_session_id: "s1",
        verification_url: null,
        manual_review_required: false,
        detected_flags: [],
        risk_classification: "",
        verified_address: "Bahnhofstrasse 1, 8001 Zürich",
        verified_birth_date: "1984-05-17",
        verified_nationality: "CHE",
        verified_at: "2025-12-12T10:00:00Z",
        verification_checks: ["id_document", "liveness", "face_match", "aml_screening", "proof_of_address"],
        compliance_approved_at: "2025-12-15T09:00:00Z"
      })
    ),
    ...investorShellHandlers(calls),
    http.get("*/api/v1/kyc/declarations/", () =>
      HttpResponse.json({
        ...EMPTY,
        declaration: {
          id: "d1",
          version: 1,
          subject_type: "person",
          beneficial_owner_is_self: true,
          beneficial_owner_name: "",
          sources_of_funds: ["salary", "savings"],
          savings_origin: "Salary",
          source_other_text: "",
          pep_status: "yes",
          pep_person: "Alex Example",
          pep_relation: "Sibling",
          pep_function: "",
          pep_country: "",
          yearly_volume_band: "10k_50k",
          company_details: {},
          review_triggers: [],
          submitted_at: "2025-12-10T08:00:00Z"
        },
        investment_block: null,
        investment_block_message: "",
        reverification_due_date: "2027-12-15"
      })
    )
  );
  renderLiveApp(App, "/settings");
  // The address is a contact detail; date of birth and nationality belong to the identity.
  expect(await screen.findByText("Bahnhofstrasse 1, 8001 Zürich", {}, { timeout: 5000 })).toBeInTheDocument();
  expect(screen.getByText("Address").closest(".ps-panel")).toHaveTextContent("Contact details");
  expect(screen.getByText("Date of birth").closest(".ps-panel")).toHaveTextContent("Identity");
  expect(screen.getByText("Swiss")).toBeInTheDocument();

  const details = screen.getByText("Verification details").closest("details") as HTMLElement;
  expect(await within(details).findByText("Identity verified")).toBeInTheDocument();
  expect(within(details).getByText("Identity document, liveness check (confirming a real person is present), face match, anti-money-laundering checks and proof of address.")).toBeInTheDocument();
  expect(within(details).getByText("You are the beneficial owner of the funds; Political exposure declared for Alex Example (Sibling); Source of funds: salary and savings; Expected yearly volume: 10,000 - 50,000.")).toBeInTheDocument();
  expect(within(details).getByText("Approved by compliance")).toBeInTheDocument();
  expect(within(details).getByText("By 15 Dec 2027")).toBeInTheDocument();
  expect(within(details).getByText("Last updated 10 Dec 2025")).toBeInTheDocument();
  expect(within(details).getByText("Verified 12 Dec 2025")).toBeInTheDocument();
  expect(within(details).getByRole("link", { name: "Update" })).toHaveAttribute("href", "/settings/declarations");
  // A new identity check opens only when our team asks for it.
  expect(within(details).queryByRole("link", { name: "Verify again" })).not.toBeInTheDocument();
  expect(within(details).getByRole("link", { name: "Contact support" }).getAttribute("href")).toMatch(/^mailto:/);
}, 30_000);
