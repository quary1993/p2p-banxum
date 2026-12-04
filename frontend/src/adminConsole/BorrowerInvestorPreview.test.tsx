// IP of Webby-Soft SRL.
// QA 2026-12-04: "Preview as investor" opens what investors see of a borrower, from the endpoint
// entities/admin/borrowers/<id>/investor-disclosure-preview/.
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { beforeAll, expect, test, vi } from "vitest";

import { server } from "../api/mocks/server";
import { getV1EntitiesAdminBorrowersListResponseMock } from "../api/generated/banxumApi";

vi.stubEnv("MODE", "development");
vi.stubEnv("VITE_PREVIEW", "false");

let preview: typeof import("./BorrowerInvestorPreview");
beforeAll(async () => {
  preview = await import("./BorrowerInvestorPreview");
});

const BORROWER_ID = "88888888-8888-4888-8888-888888888888";

test("the preview shows the public fields and the story, and nothing internal", async () => {
  const requested: string[] = [];
  server.use(
    http.get("*/api/v1/entities/admin/borrowers/:borrowerId/investor-disclosure-preview/", ({ params }) => {
      requested.push(String(params.borrowerId));
      return HttpResponse.json({
        legal_name: "Preview Borrower AG",
        year_founded: 2015,
        business_classification: "Construction",
        country: "CH",
        financials_currency: "CHF",
        revenue_last_year_minor: 250_000_00,
        documents: [{ id: "d1", display_name: "Financials 2025", document_type: "financials" }],
        story: { version: 1, blocks: [{ type: "paragraph", runs: [{ text: "We build homes in Zurich." }] }] }
      });
    })
  );
  // The record of the admin has internal fields; the preview does not use them.
  const borrower = {
    ...getV1EntitiesAdminBorrowersListResponseMock()[0],
    id: BORROWER_ID,
    legal_name: "Preview Borrower AG",
    business_classification: "Construction",
    business_classification_public: true,
    registered_address: "Bahnhofstrasse 1, Zurich",
    registered_address_public: false,
    contact_info: "",
    contact_info_public: false,
    ownership_structure: "Owner: A. Example (100%)",
    kyb_aml_observations: "No adverse media.",
    financial_risk: "High customer concentration."
  };
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <preview.BorrowerInvestorPreviewModal borrower={borrower} onClose={() => undefined} />
    </QueryClientProvider>
  );

  const dialog = screen.getByRole("dialog", { name: "Preview as investor - Preview Borrower AG" });
  const fields = await within(dialog).findByRole("group", { name: "Public fields" });
  expect(requested).toEqual([BORROWER_ID]);
  expect(fields).toHaveTextContent("Construction");
  expect(fields).toHaveTextContent("2015");
  expect(fields).toHaveTextContent("CHF 250'000.00");
  expect(within(dialog).getByText("Financials 2025")).toBeInTheDocument();
  expect(within(dialog).getByText("We build homes in Zurich.")).toBeInTheDocument();
  // An address that is not marked public is named as not shown; internal notes never appear.
  expect(within(dialog).getByText(/Not shown, because it is not marked "Show to lenders": registered address\./)).toBeInTheDocument();
  expect(dialog).not.toHaveTextContent("Bahnhofstrasse");
  expect(dialog).not.toHaveTextContent("A. Example");
  expect(dialog).not.toHaveTextContent("adverse media");
  expect(dialog).not.toHaveTextContent("customer concentration");
});
