// IP of Webby-Soft SRL.
// Which document a /legal/<slug> address shows (u33/pages/Legal.tsx): a content.ts document,
// a backend template category, or both (DESIGN_TEMPLATES below).
import type { CategoryEnum } from "../../api/generated/banxumApi";
import { siteLegal, type SiteLegalDoc } from "../content";
import { legalTemplateCategory } from "../legalDocuments";

/**
 * Documents whose text is a published backend template once there is one. 2026-12-07 (owner
 * decision): /legal/terms is the Platform Terms of Use; the account agreement accepted at
 * registration is the General Terms & Conditions for Investors (/legal/investor-terms); the Fee
 * Schedule is /legal/fees; the Privacy & Cookie Notice is /legal/privacy.
 */
const DESIGN_TEMPLATES: Record<string, CategoryEnum> = {
  terms: "platform_terms_of_use",
  "investor-terms": "registration",
  fees: "fee_schedule",
  privacy: "privacy_notice",
  risk: "risk_disclosure"
};
const TEMPLATE_DESIGNS: Partial<Record<CategoryEnum, string>> = {
  platform_terms_of_use: "terms",
  registration: "investor-terms",
  fee_schedule: "fees",
  privacy_notice: "privacy",
  risk_disclosure: "risk"
};

export type LegalRoute = { design: SiteLegalDoc | null; category: CategoryEnum | null };

export function legalRoute(slug: string): LegalRoute | null {
  const design = siteLegal.find((item) => item.id === slug);
  if (design) return { design, category: DESIGN_TEMPLATES[design.id] ?? null };
  const category = legalTemplateCategory(slug);
  if (!category) return null;
  const designId = TEMPLATE_DESIGNS[category];
  return { design: siteLegal.find((item) => item.id === designId) ?? null, category };
}

/** Whether /legal/<slug> has a page (else the 404). */
export function isPublicLegalDocument(slug: string) {
  return legalRoute(slug) !== null;
}
