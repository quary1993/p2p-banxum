// IP of Webby-Soft SRL.
// Regression 2026-12-02: an admin resolved the task of a declaration review, the review stayed
// open and the investor stayed blocked. The work of a task is now in the task: the review is
// decided there, the message goes with the close, the server's refusal to close the task alone
// is shown, and other kinds of task open their record.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { beforeAll, beforeEach, expect, test, vi } from "vitest";

import { server } from "../api/mocks/server";
import { getV1AdminOpsTasksRetrieveResponseMock, type AdminTask } from "../api/generated/banxumApi";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let tasksPanel: typeof import("./AdminTasksPanel");
let cards: typeof import("./ComplianceDeclarations");
beforeAll(async () => {
  tasksPanel = await import("./AdminTasksPanel");
  cards = await import("./ComplianceDeclarations");
});
beforeEach(() => window.history.replaceState(null, "", "/admin/tasks"));

const INVESTOR_ID = "33333333-3333-4333-8333-333333333333";
const REVIEW_ID = "44444444-4444-4444-8444-444444444444";
const LOAN_ID = "55555555-5555-4555-8555-555555555555";

function renderLive(node: ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}>{node}</QueryClientProvider>);
}

function task(overrides: Partial<AdminTask>): AdminTask {
  return getV1AdminOpsTasksRetrieveResponseMock({
    title: "Compliance review: QA Regression User 3",
    task_type: "compliance_review",
    status: "open",
    priority: "high",
    notes: "Reasons: Expected yearly volume over 250,000. New investments of this investor wait for the review.",
    related_object_type: "ComplianceReview",
    related_object_id: REVIEW_ID,
    subject_user_id: INVESTOR_ID,
    is_terminal: false,
    completion_note: "",
    ...overrides
  });
}

function renderTask(value: AdminTask, refetchTasks = () => undefined) {
  return renderLive(
    <tasksPanel.TaskDetailDrawer
      events={[]}
      eventsLoading={false}
      onClose={() => undefined}
      onPreviewUpdate={() => undefined}
      refetchEvents={() => undefined}
      refetchTasks={refetchTasks}
      task={value}
    />
  );
}

const review = {
  id: REVIEW_ID,
  investor_id: INVESTOR_ID,
  investor_name: "QA Regression User 3",
  investor_email: "qa3@example.test",
  declaration_version: 1,
  triggers: ["volume_over_250k"],
  trigger_labels: ["Expected yearly volume over 250,000"],
  necessary: true,
  status: "open",
  opened_reason: "Declaration answers that need a review (Q12).",
  investor_message: "",
  outcome_note: "",
  created_at: "2026-12-02T14:03:00Z",
  closed_at: null
};

const declaration = {
  id: "d1",
  version: 1,
  subject_type: "person",
  beneficial_owner_is_self: true,
  beneficial_owner_name: "",
  sources_of_funds: ["salary"],
  savings_origin: "",
  source_other_text: "",
  pep_status: "no",
  pep_person: "",
  pep_relation: "",
  pep_function: "",
  pep_country: "",
  yearly_volume_band: "over_250k",
  company_details: {},
  review_triggers: ["volume_over_250k"],
  submitted_at: "2026-12-02T14:03:00Z"
};

function useInvestorFile(reviews: Array<Record<string, unknown>> = [review]) {
  server.use(
    http.get(`*/api/v1/kyc/admin/compliance/investors/${INVESTOR_ID}/`, () =>
      HttpResponse.json({ investor_id: INVESTOR_ID, declarations: [declaration], reviews, reverifications: [] })
    )
  );
}

test("a declaration review is decided in its task, and the message goes with the close", async () => {
  const decisions: Array<Record<string, unknown>> = [];
  let taskUpdates = 0;
  let refetched = 0;
  useInvestorFile();
  server.use(
    http.post(`*/api/v1/kyc/admin/compliance/reviews/${REVIEW_ID}/decision/`, async ({ request }) => {
      decisions.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ ...review, status: "closed", outcome_note: "Volume explained.", closed_at: "2026-12-02T15:00:00Z" });
    }),
    http.patch("*/api/v1/admin-ops/tasks/:taskId/", () => {
      taskUpdates += 1;
      return HttpResponse.json(task({}));
    })
  );
  renderTask(task({}), () => { refetched += 1; });

  const action = await screen.findByRole("region", { name: "Action of this task" });
  expect(within(action).getByRole("heading", { name: "Decide the declaration review" })).toBeInTheDocument();
  expect(within(action).getByText(/This task closes when the review is closed/)).toBeInTheDocument();
  // The investor's file is in the task: no search and no other screen.
  expect(await within(action).findByText("Over 250,000")).toBeInTheDocument();
  expect(within(action).getByText("QA Regression User 3")).toBeInTheDocument();
  expect(within(action).getByText(/New investments of the investor are paused/)).toBeInTheDocument();
  // The decision form is not inside the task form.
  const close = within(action).getByRole("button", { name: "Close the review" });
  expect(close).toBeDisabled();
  expect(close.closest("form")).not.toBe(screen.getByRole("button", { name: "Save changes" }).closest("form"));

  fireEvent.change(within(action).getByRole("textbox", { name: "Outcome" }), { target: { value: "Volume explained." } });
  fireEvent.change(within(action).getByRole("textbox", { name: "Message to the investor" }), { target: { value: "Thank you for the contract." } });
  fireEvent.click(within(action).getByRole("button", { name: "Close the review and send the message" }));

  await waitFor(() => expect(decisions).toHaveLength(1));
  expect(decisions[0]).toEqual({ decision: "close", note: "Volume explained.", investor_message: "Thank you for the contract." });
  expect(await within(action).findByText(/The review is closed and its task is resolved/)).toBeInTheDocument();
  // The decision closes the task on the server; the screen sends no task update of its own.
  expect(taskUpdates).toBe(0);
  await waitFor(() => expect(refetched).toBeGreaterThan(0));
});

test("an admin without the compliance role sees who decides the review", async () => {
  server.use(
    http.get(`*/api/v1/kyc/admin/compliance/investors/${INVESTOR_ID}/`, () =>
      HttpResponse.json({ detail: "Only the compliance role or its deputy can do this (granted by a superadmin)." }, { status: 403 })
    )
  );
  renderTask(task({}));
  const action = await screen.findByRole("region", { name: "Action of this task" });
  expect(await within(action).findByText("You need the compliance role")).toBeInTheDocument();
  expect(within(action).getByText(/A superadmin gives the role in Compliance > Staff roles/)).toBeInTheDocument();
  expect(within(action).queryByRole("button", { name: "Close the review" })).not.toBeInTheDocument();
  fireEvent.click(within(action).getByRole("button", { name: "Open Compliance" }));
  expect(window.location.pathname).toBe("/admin/compliance");
});

test("the server's refusal to close the task alone is shown, and the status stays open", async () => {
  const refusal = "The compliance review is still open, and the new investments of this investor stay paused. Close the review first.";
  useInvestorFile();
  server.use(http.patch("*/api/v1/admin-ops/tasks/:taskId/", () => HttpResponse.json({ detail: refusal }, { status: 400 })));
  renderTask(task({}));
  const drawer = screen.getByRole("dialog", { name: "Compliance review: QA Regression User 3" });

  fireEvent.click(within(drawer).getByRole("button", { name: "Resolve" }));
  const confirm = screen.getByRole("dialog", { name: "Resolve this task?" });
  expect(confirm).toHaveTextContent(/a declaration review, a settlement calendar or a failed return closes by itself/);
  fireEvent.click(within(confirm).getByRole("button", { name: "Mark as resolved" }));

  expect(await within(drawer).findByText(refusal)).toBeInTheDocument();
  await waitFor(() => expect(within(drawer).getByLabelText("Status")).toHaveValue("open"));
});

test("the task of an account gives the screens of that account", async () => {
  useInvestorFile();
  renderTask(task({}));
  const drawer = screen.getByRole("dialog", { name: "Compliance review: QA Regression User 3" });
  // The notes are readable at the top of the task, and stay editable in the task form.
  const about = within(drawer).getByRole("heading", { name: "About this task" }).parentElement as HTMLElement;
  expect(within(about).getByText(/Reasons: Expected yearly volume over 250,000/)).toBeInTheDocument();
  expect(within(drawer).getByLabelText("Notes")).toHaveValue(task({}).notes);
  fireEvent.click(within(drawer).getByRole("button", { name: "Compliance file" }));
  expect(`${window.location.pathname}${window.location.search}`).toBe(`/admin/compliance?investor=${INVESTOR_ID}`);
});

test("a settlement calendar task opens its own currency and year", async () => {
  const asked: string[] = [];
  server.use(
    http.get("*/api/v1/admin/settlement-calendars/", ({ request }) => {
      const params = new URL(request.url).searchParams;
      asked.push(`${params.get("currency")}:${params.get("year")}`);
      return HttpResponse.json({ currency: params.get("currency"), year: Number(params.get("year")), stored: true, preloaded_at: null, confirmed_at: null, confirmed_by_admin_id: null, confirmation_note: "", revision: 1, reconfirmation_needed_since: null, days: [] });
    })
  );
  renderTask(task({ title: "Confirm the EUR settlement calendar for 2027", task_type: "settlement_calendar", related_object_type: "SettlementCalendarYear", related_object_id: "EUR:2027", subject_user_id: null }));
  const action = await screen.findByRole("region", { name: "Action of this task" });
  expect(within(action).getByText(/This task closes when the year is confirmed/)).toBeInTheDocument();
  expect(within(action).getByLabelText("Currency")).toHaveValue("EUR");
  expect(within(action).getByLabelText("Year")).toHaveValue(2027);
  await waitFor(() => expect(asked).toContain("EUR:2027"));
  expect(asked).not.toContain("CHF:2027");
});

test("a loan task opens the loan in Manage", async () => {
  renderTask(task({ title: "Funding close failed", task_type: "loan_setup", related_object_type: "LoanFundingCloseFailure", related_object_id: LOAN_ID, subject_user_id: null }));
  const action = await screen.findByRole("region", { name: "Action of this task" });
  expect(within(action).getByText(/This task closes when the funding close succeeds/)).toBeInTheDocument();
  fireEvent.click(within(action).getByRole("button", { name: "Open the loan in Manage" }));
  expect(window.location.pathname).toBe(`/admin/loans/${LOAN_ID}/manage`);
});

test("a task without a record has no action block", () => {
  renderTask(task({ title: "Call the bank", task_type: "other", related_object_type: "", related_object_id: "", subject_user_id: null }));
  expect(screen.queryByRole("region", { name: "Action of this task" })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Resolve" })).toBeInTheDocument();
});

test("Compliance opens the investor and the review that the URL names", async () => {
  window.history.replaceState(null, "", `/admin/compliance?investor=${INVESTOR_ID}&review=${REVIEW_ID}`);
  useInvestorFile();
  server.use(
    http.get("*/api/v1/admin-ops/lookups/investors/", () =>
      HttpResponse.json([{ id: INVESTOR_ID, kind: "investor", label: "QA Regression User 3", meta: "qa3@example.test", payload: {} }])
    ),
    http.get("*/api/v1/kyc/admin/compliance/reviews/", () => HttpResponse.json([review]))
  );
  renderLive(
    <>
      <cards.DeclarationReviewsCard />
      <cards.InvestorComplianceCard />
    </>
  );
  // The review named in the URL is open with its decision; the file card shows the investor.
  expect(await screen.findByRole("button", { name: "Close the review" })).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: "Open the review" })).toBeInTheDocument();
  expect((await screen.findAllByText("QA Regression User 3")).length).toBeGreaterThan(1);
});
