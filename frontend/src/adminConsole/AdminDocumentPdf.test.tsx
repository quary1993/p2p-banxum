// IP of Webby-Soft SRL.
// 2026-12-07 (owner decision): a document version can carry the official PDF made from the
// lawyers' document. The superadmin adds it in "Create version"; the PDF is uploaded first and
// the version names it. The Fee Schedule is published for reading only (no checkbox).
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import type { ComponentType } from "react";
import { beforeAll, expect, test, vi } from "vitest";
import { server } from "../api/mocks/server";
import { getV1AuthMeRetrieveResponseMock } from "../api/generated/banxumApi";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let App: ComponentType;
beforeAll(async () => {
  App = (await import("../App")).App;
});

const superadmin = () =>
  http.get("*/api/v1/auth/me/", () =>
    HttpResponse.json(
      getV1AuthMeRetrieveResponseMock({
        user: {
          id: "00000000-0000-4000-8000-0000000000ad",
          email: "superadmin@example.test",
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
        platform_business_date: "2026-12-07"
      })
    )
  );

function renderAdmin(path: string) {
  window.history.pushState({}, "", path);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <App />
    </QueryClientProvider>
  );
}

const pdf = {
  id: 42,
  original_filename: "Terms-of-Use-v2.4.pdf",
  size_bytes: 120_000,
  checksum_sha256: "a".repeat(64),
  scan_status: "quarantined"
};

test("Create version uploads the official PDF and names it in the new version", async () => {
  const uploads: string[] = [];
  const created: Array<Record<string, unknown>> = [];
  server.use(
    superadmin(),
    http.get("*/api/v1/documents/admin/templates/versions/", () => HttpResponse.json([])),
    http.post("*/api/v1/documents/admin/templates/pdf/", async ({ request }) => {
      const form = await request.formData();
      const file = form.get("file");
      uploads.push(file instanceof Blob ? String((file as File).name ?? "blob") : String(file));
      return HttpResponse.json(pdf, { status: 201 });
    }),
    http.post("*/api/v1/documents/admin/templates/versions/", async ({ request }) => {
      created.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({}, { status: 201 });
    })
  );
  renderAdmin("/admin/settings?category=platform_terms_of_use");

  fireEvent.click(await screen.findByRole("button", { name: "Create version" }, { timeout: 10_000 }));
  const dialog = screen.getByRole("dialog", { name: "Document template version" });
  fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "Platform Terms of Use" } });
  fireEvent.change(within(dialog).getByLabelText("Title"), { target: { value: "BANXUM Platform - Terms of Use" } });
  fireEvent.change(within(dialog).getByLabelText("Body"), { target: { value: "# 1. Operator and purpose\n\nText." } });
  fireEvent.change(within(dialog).getByLabelText("Checkbox labels"), { target: { value: "I have read and accept the Platform Terms of Use." } });
  const file = new File(["%PDF-1.7"], "Terms of Use v2.4.pdf", { type: "application/pdf" });
  fireEvent.change(within(dialog).getByLabelText("Official PDF"), { target: { files: [file] } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Create version" }));

  await waitFor(() => expect(created).toHaveLength(1));
  expect(uploads).toHaveLength(1);
  expect(created[0]).toMatchObject({
    category: "platform_terms_of_use",
    title: "BANXUM Platform - Terms of Use",
    checkbox_labels: ["I have read and accept the Platform Terms of Use."],
    document_pdf_file_id: 42
  });
}, 30_000);

test("the Fee Schedule has no checkbox labels and the version list names the PDF", async () => {
  const created: Array<Record<string, unknown>> = [];
  server.use(
    superadmin(),
    http.get("*/api/v1/documents/admin/templates/versions/", () =>
      HttpResponse.json([
        {
          id: "55555555-5555-4555-8555-555555555555",
          template: {
            id: "66666666-6666-4666-8666-666666666666",
            category: "fee_schedule",
            template_key: "default",
            language: "en",
            name: "Fee Schedule",
            description: "",
            current_published_version_id: "55555555-5555-4555-8555-555555555555",
            created_by_superadmin_id: "00000000-0000-4000-8000-0000000000ad",
            updated_by_superadmin_id: null,
            created_at: "2026-12-07T10:00:00Z",
            updated_at: "2026-12-07T10:00:00Z"
          },
          version_number: 1,
          status: "published",
          title: "Fee Schedule",
          body: "# Fees",
          checkbox_labels: [],
          variable_schema: {},
          content_hash: "f".repeat(64),
          created_by_superadmin_id: "00000000-0000-4000-8000-0000000000ad",
          source_version_id: null,
          published_at: "2026-12-07T10:00:00Z",
          legal_review_reference: "",
          metadata: {},
          document_pdf: { ...pdf, original_filename: "Fee-Schedule.pdf", scan_status: "clean" },
          created_at: "2026-12-07T10:00:00Z",
          updated_at: "2026-12-07T10:00:00Z"
        }
      ])
    ),
    http.post("*/api/v1/documents/admin/templates/versions/", async ({ request }) => {
      created.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({}, { status: 201 });
    })
  );
  renderAdmin("/admin/settings?category=fee_schedule");

  expect(await screen.findByText("Fee-Schedule.pdf", {}, { timeout: 10_000 })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Create version" }));
  const dialog = screen.getByRole("dialog", { name: "Document template version" });
  expect(within(dialog).queryByLabelText("Checkbox labels")).not.toBeInTheDocument();
  expect(within(dialog).getByText("This document is published for reading only. It has no checkbox.")).toBeInTheDocument();
  fireEvent.click(within(dialog).getByRole("button", { name: "Create version" }));
  await waitFor(() => expect(created).toHaveLength(1));
  expect(created[0]).toMatchObject({ category: "fee_schedule", checkbox_labels: [] });
  expect(created[0]).not.toHaveProperty("document_pdf_file_id");
}, 30_000);
