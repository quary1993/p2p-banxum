// IP of Webby-Soft SRL.
// 18.10 (Q12): new investments pause without declarations, while a necessary compliance review is
// open, or after the re-verification date. The server refuses them too; this tells the screens
// why before the investor confirms (ComplianceBlockNotice shows it).
import { useV1KycDeclarationsRetrieve } from "../api/generated/banxumApi";
import { isFixturePreview } from "./data";

export type ComplianceBlock = { reason: string; message: string };

const KNOWN_BLOCKS = new Set(["declaration_missing", "compliance_review_open", "reverification_due", "tax_residence_missing", "swiss_tax_residents_only"]);

// Investor GTC v3.37 clause 22.2 (2026-12-07): the server's texts
// (kyc_compliance/declarations.py) for a project open only to tax residents of Switzerland.
export const SWISS_TAX_RESIDENTS_ONLY_MESSAGE =
  "This project is open only to investors whose tax residence is Switzerland, because its security is Swiss real estate. Your country of tax residence is in Settings > Declarations.";
export const TAX_RESIDENCE_MISSING_MESSAGE =
  "This project is open only to investors whose tax residence is Switzerland. Add your country of tax residence in Settings > Declarations.";

function useComplianceStatus() {
  return useV1KycDeclarationsRetrieve({ query: { enabled: !isFixturePreview, retry: false, staleTime: 30_000 } });
}

/** Audit S7-7: the status is not known yet, or could not be loaded. The confirmation stays
 * disabled until the server answered (the server checks again in any case). */
export const STATUS_LOADING = "status_loading";
export const STATUS_UNAVAILABLE = "status_unavailable";

/** The current block reason and its message, or null when the investor can invest. Loading,
 * an error or an unknown reason from the server also block (fail closed). */
export function useComplianceBlock(loan?: { swiss_tax_residents_only?: boolean } | null): ComplianceBlock | null {
  const status = useComplianceStatus();
  if (isFixturePreview) return null;
  if (status.isError) return { reason: STATUS_UNAVAILABLE, message: "We could not check your compliance status. Reload the page or try again in a moment." };
  if (!status.data) return { reason: STATUS_LOADING, message: "Checking your compliance status…" };
  const reason = status.data.investment_block ?? "";
  if (!reason && loan?.swiss_tax_residents_only) {
    const country = status.data.declaration?.tax_residence_country ?? "";
    if (!country) return { reason: "tax_residence_missing", message: TAX_RESIDENCE_MISSING_MESSAGE };
    if (country !== "CH") return { reason: "swiss_tax_residents_only", message: SWISS_TAX_RESIDENTS_ONLY_MESSAGE };
  }
  if (!reason) return null;
  const message = status.data.investment_block_message || "New investments are paused. See your declarations.";
  return { reason: KNOWN_BLOCKS.has(reason) ? reason : "unknown", message };
}

/** 18.11 "re-verification in progress": the date set by compliance, when one is open. */
export function useReverificationDate(): string | null {
  const status = useComplianceStatus();
  const value = status.data?.reverification_due_date;
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : null;
}
