// IP of Webby-Soft SRL.
// 2026-12-07 (owner decision): the Platform Terms of Use are a document apart from the
// investors' general terms. Registration shows their box when a version is published and sends
// the accepted version; with no published version there is no box.
import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ComponentType } from "react";
import { beforeAll, beforeEach, expect, test, vi } from "vitest";
import { server } from "./api/mocks/server";
import { getV1DocumentsTemplatesCurrentRetrieveQueryKey } from "./api/generated/banxumApi";
import { renderLiveApp } from "./test/liveHarness";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let App: ComponentType;
beforeAll(async () => {
  App = (await import("./App")).App;
});

const template = (category: string, id: string, title: string, label: string) => ({
  id,
  category,
  template_key: "default",
  language: "en",
  version_number: 1,
  title,
  body: `# ${title}\n\nText.`,
  checkbox_labels: [label],
  content_hash: `${category}-hash`,
  published_at: "2026-12-07T10:00:00Z",
  has_official_pdf: false
});

const TERMS_ID = "33333333-3333-4333-8333-333333333333";
const TERMS_LABEL = "I have read and accept the Platform Terms of Use.";
let termsPublished = true;
let currentTermsId = TERMS_ID;
let gtcId = "11111111-1111-4111-8111-111111111111";
let registerBodies: Array<Record<string, unknown>> = [];

beforeEach(() => {
  window.sessionStorage.clear();
  termsPublished = true;
  currentTermsId = TERMS_ID;
  gtcId = "11111111-1111-4111-8111-111111111111";
  registerBodies = [];
  server.use(
    http.get("*/api/v1/documents/templates/current/", ({ request }) => {
      const category = new URL(request.url).searchParams.get("category");
      if (category === "registration") {
        return HttpResponse.json(template("registration", gtcId, "General Terms & Conditions for Investors", "I accept the General Terms & Conditions for Investors."));
      }
      if (category === "risk_disclosure") {
        return HttpResponse.json(template("risk_disclosure", "22222222-2222-4222-8222-222222222222", "Risk disclosure", "I acknowledge possible capital loss."));
      }
      if (category === "platform_terms_of_use" && termsPublished) {
        return HttpResponse.json(template("platform_terms_of_use", currentTermsId, "BANXUM Platform - Terms of Use", TERMS_LABEL));
      }
      return HttpResponse.json({ detail: "No published template exists for this category." }, { status: 404 });
    }),
    http.post("*/api/v1/auth/register/natural-person/", async ({ request }) => {
      registerBodies.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ detail: "Check your email.", email_login_sent: true }, { status: 202 });
    }),
    http.get("*/api/v1/auth/me/", () => HttpResponse.json({ detail: "Not signed in." }, { status: 401 }))
  );
});

function fillDetails() {
  fireEvent.change(screen.getByLabelText("First name"), { target: { value: "Una" } });
  fireEvent.change(screen.getByLabelText("Last name"), { target: { value: "Investor" } });
  fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "una@example.test" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "quiet-harbour-lantern-47" } });
  fireEvent.change(screen.getByLabelText("Repeat password"), { target: { value: "quiet-harbour-lantern-47" } });
  fireEvent.change(screen.getByLabelText("Mobile number"), { target: { value: "791234567" } });
}

test("registration asks for the published Platform Terms of Use apart from the general terms", async () => {
  renderLiveApp(App, "/register");
  const termsBox = await screen.findByRole("checkbox", { name: /I have read and accept the Platform Terms of Use\./ }, { timeout: 5000 });
  expect(screen.getByRole("link", { name: "Read the Terms of Use" })).toHaveAttribute("href", "/legal/terms");
  const generalBox = screen.getByRole("checkbox", { name: /I accept the General Terms & Conditions for Investors\./ });
  const riskBox = screen.getByRole("checkbox", { name: /I acknowledge possible capital loss\./ });
  fillDetails();
  fireEvent.click(generalBox);
  fireEvent.click(riskBox);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(await screen.findByText("Accept the required agreements.", {}, { timeout: 3000 })).toBeInTheDocument();
  expect(registerBodies).toHaveLength(0);

  fireEvent.click(termsBox);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await waitFor(() => expect(registerBodies).toHaveLength(1));
  expect(registerBodies[0]).toMatchObject({
    terms_of_use_document_template_version_id: TERMS_ID,
    accepted_terms_of_use_checkbox_labels: [TERMS_LABEL],
    accepted_checkbox_labels: ["I accept the General Terms & Conditions for Investors."],
    accepted_risk_checkbox_labels: ["I acknowledge possible capital loss."]
  });
}, 30_000);

test("with no published Terms of Use there is no box and nothing is sent for them", async () => {
  termsPublished = false;
  renderLiveApp(App, "/register");
  const generalBox = await screen.findByRole("checkbox", { name: /I accept the General Terms & Conditions for Investors\./ }, { timeout: 5000 });
  fillDetails();
  fireEvent.click(generalBox);
  fireEvent.click(screen.getByRole("checkbox", { name: /I acknowledge possible capital loss\./ }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled());
  expect(screen.queryByRole("checkbox", { name: /Platform Terms of Use/ })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await waitFor(() => expect(registerBodies).toHaveLength(1));
  expect(registerBodies[0]).not.toHaveProperty("terms_of_use_document_template_version_id");
  expect(registerBodies[0]).not.toHaveProperty("accepted_terms_of_use_checkbox_labels");
}, 30_000);

test("replacing either agreement with identical checkbox text clears its acceptance", async () => {
  const client = renderLiveApp(App, "/register");
  const box = await screen.findByRole("checkbox", { name: /I have read and accept the Platform Terms of Use\./ });
  fireEvent.click(box);
  expect(box).toBeChecked();
  const generalBox = screen.getByRole("checkbox", { name: /I accept the General Terms/ });
  fireEvent.click(generalBox);
  expect(generalBox).toBeChecked();
  gtcId = "55555555-5555-4555-8555-555555555555";
  currentTermsId = "44444444-4444-4444-8444-444444444444";
  await act(async () => {
    await client.invalidateQueries({ queryKey: getV1DocumentsTemplatesCurrentRetrieveQueryKey() });
  });
  await waitFor(() => expect(box).not.toBeChecked());
  expect(generalBox).not.toBeChecked();
  expect(registerBodies).toHaveLength(0);
});
