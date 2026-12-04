// IP of Webby-Soft SRL.
// "Preview as investor" of a borrower (QA 2026-12-04; admin console TODO "investor disclosure
// preview"). The admin sees what investors see of the borrower before a loan is published: the
// fields marked public, the documents marked for investors and the story of "Meet the
// borrower". The data comes from entities/admin/borrowers/<id>/investor-disclosure-preview/,
// which never has the ownership, the bank notes, the KYB/AML observations or the risk notes.
import type { ReactNode } from "react";

import {
  useV1EntitiesAdminBorrowersInvestorDisclosurePreviewRetrieve,
  type BorrowerEntity,
  type BorrowerInvestorDisclosure
} from "../api/generated/banxumApi";
import { countryLabel } from "../investorPortal/countries";
import { isFixturePreview } from "../investorPortal/data";
import { normalizeStory, storyIsEmpty } from "../investorPortal/story";
import { StoryView } from "../investorPortal/StoryView";
import { Banner, Modal, Money } from "../investorPortal/ui";
import { storyEditorImageUrl } from "./storyImages";

type Borrower = Pick<
  BorrowerEntity,
  | "id"
  | "legal_name"
  | "year_founded"
  | "business_classification"
  | "business_classification_public"
  | "registered_address"
  | "registered_address_public"
  | "contact_info"
  | "contact_info_public"
  | "country"
  | "city"
  | "employees"
  | "employees_year"
  | "financials_currency"
  | "assets_minor"
  | "liabilities_minor"
  | "revenue_last_year_minor"
  | "profit_last_year_minor"
  | "investor_story"
>;

/** The fixture preview has no server: the same rule as the endpoint, from the record. */
function disclosureOfRecord(borrower: Borrower): BorrowerInvestorDisclosure {
  const optional = <T,>(value: T | null | undefined | "") => (value === null || value === undefined || value === "" ? undefined : value);
  return {
    legal_name: borrower.legal_name,
    year_founded: borrower.year_founded,
    business_classification: borrower.business_classification_public ? optional(borrower.business_classification) : undefined,
    registered_address: borrower.registered_address_public ? optional(borrower.registered_address) : undefined,
    contact_info: borrower.contact_info_public ? optional(borrower.contact_info) : undefined,
    country: optional(borrower.country),
    city: optional(borrower.city),
    employees: optional(borrower.employees),
    employees_year: optional(borrower.employees_year),
    financials_currency: optional(borrower.financials_currency),
    assets_minor: optional(borrower.assets_minor),
    liabilities_minor: optional(borrower.liabilities_minor),
    revenue_last_year_minor: optional(borrower.revenue_last_year_minor),
    profit_last_year_minor: optional(borrower.profit_last_year_minor),
    story: borrower.investor_story
  };
}

function text(value: unknown) {
  return typeof value === "string" ? value : "";
}

function errorText(error: unknown) {
  return error instanceof Error && error.message ? error.message : "The request failed. Try again.";
}

export function BorrowerInvestorPreviewModal({ borrower, onClose }: { borrower: Borrower; onClose: () => void }) {
  const query = useV1EntitiesAdminBorrowersInvestorDisclosurePreviewRetrieve(borrower.id, {
    query: { enabled: !isFixturePreview, retry: false, staleTime: 0 }
  });
  const preview = isFixturePreview ? disclosureOfRecord(borrower) : query.data;
  const story = normalizeStory(preview?.story);
  const currency = preview?.financials_currency ?? "";
  const amount = (minor: number | undefined) => (minor === undefined ? null : <Money amountMinor={minor} currency={currency} />);
  // The fields that the record has but that are not marked "Show to lenders".
  const keptInternal = [
    borrower.business_classification && !borrower.business_classification_public ? "business classification" : "",
    borrower.registered_address && !borrower.registered_address_public ? "registered address" : "",
    borrower.contact_info && !borrower.contact_info_public ? "contact info" : ""
  ].filter(Boolean);
  const rows: Array<[string, ReactNode]> = preview
    ? [
        ["Legal name", preview.legal_name],
        ["Founded", String(preview.year_founded)],
        ["Business", preview.business_classification ?? null],
        ["Registered address", preview.registered_address ?? null],
        ["Contact", preview.contact_info ?? null],
        ["Country", preview.country ? countryLabel(preview.country) : null],
        ["City", preview.city ?? null],
        ["Employees", preview.employees === undefined ? null : `${preview.employees}${preview.employees_year ? ` (${preview.employees_year})` : ""}`],
        ["Assets", amount(preview.assets_minor)],
        ["Liabilities", amount(preview.liabilities_minor)],
        ["Revenue, last year", amount(preview.revenue_last_year_minor)],
        ["Profit, last year", amount(preview.profit_last_year_minor)]
      ]
    : [];
  const documents = preview?.documents ?? [];
  return (
    <Modal onClose={onClose} title={`Preview as investor - ${borrower.legal_name}`} wide>
      <div className="admin-drawer-body">
        <Banner tone="info" title="What investors see of this borrower">
          The fields marked "Show to lenders", the documents marked for investors and the story. The preview uses the
          saved record: save your changes first. Never shown to investors: ownership, bank accounts, KYB/AML
          observations, financial risk, the KYB status and the registration numbers.
        </Banner>
        {query.error && !isFixturePreview ? <Banner tone="bad" title="Could not load the preview">{errorText(query.error)}</Banner> : null}
        {!preview && !query.error ? <p className="muted">Loading the preview...</p> : null}
        {preview ? (
          <>
            <div aria-label="Public fields" className="admin-detail-grid" role="group">
              {rows.filter(([, value]) => value !== null && value !== "").map(([label, value]) => (
                <div className="admin-review-row" key={label}>
                  <span>{label}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>
            {keptInternal.length ? (
              <p className="muted">Not shown, because it is not marked "Show to lenders": {keptInternal.join(", ")}.</p>
            ) : null}
            <div>
              <h4>Documents for investors</h4>
              {documents.length ? (
                <ul>
                  {documents.map((document, index) => (
                    <li key={text(document.id) || index}>
                      {text(document.display_name) || "Document"}
                      {text(document.document_type) ? <span className="muted"> · {text(document.document_type).replace(/_/g, " ")}</span> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No document of this borrower is marked for investors.</p>
              )}
            </div>
            <div>
              <h4>Story ("Meet the borrower")</h4>
              {storyIsEmpty(story) ? (
                <p className="muted">No story is saved. Investors see "No profile of this borrower has been published yet."</p>
              ) : (
                <StoryView imageUrl={storyEditorImageUrl} story={story} />
              )}
            </div>
          </>
        ) : null}
      </div>
    </Modal>
  );
}
