import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  AccountAccessChangeRequestReasonCodeEnum,
  BorrowerEntityTypeEnum,
  BorrowerKybStatusEnum,
  CategoryEnum,
  CollateralTypeEnum,
  DecisionEnum,
  KycManualReviewDecisionRequestReasonCodeEnum,
  NewStatusEnum,
  NoteTypeEnum,
  PeriodPresetEnum,
  PurposeEnum,
  RedactionModeEnum,
  RepaymentTypeEnum,
  ReportGenerateRequestOutputFormatEnum,
  ReportTypeEnum,
  RiskRatingEnum,
  VisibilityEnum,
  AdminUserDocumentArtifactRequestOutputFormatEnum,
  getV1AdminPlatformFeaturesRetrieveQueryKey,
  useV1AdminPlatformFeaturesCreate,
  useV1AdminPlatformFeaturesRetrieve,
  getV1AdminLoanStatusDaysRetrieveQueryKey,
  useV1AdminLoanStatusDaysRetrieve,
  useV1AdminLoanStatusDaysUpdate,
  useV1AuthAdminUsersAccessCreate,
  useV1AuthAdminUsersCreate,
  useV1AdminOpsUsersDocumentsArtifactCreate,
  useV1AdminOpsUsersDocumentsRetrieve,
  useV1AdminOpsUsersReadonlyImpersonationCreate,
  useV1DocumentsAdminTemplatesVersionsCreate,
  v1DocumentsAdminTemplatesPdfCreate,
  useV1DocumentsAdminTemplatesVersionsPublishCreate,
  useV1EntitiesAdminBorrowersCreate,
  useV1EntitiesAdminBorrowersPartialUpdate,
  useV1FxAdminExternalSettlementsCreate,
  useV1KycAdminCasesManualReviewCreate,
  useV1LedgerAdminBalanceAgeingScansCreate,
  useV1LedgerAdminBorrowerDisbursementsCreate,
  useV1LedgerAdminLenderDepositsCreate,
  useV1LedgerAdminReconciliationSnapshotsCreate,
  useV1LedgerAdminWithdrawalRequestsCancelCreate,
  useV1LedgerAdminWithdrawalRequestsFinalizeCreate,
  useV1LoansAdminLoansCreate,
  useV1LoansAdminLoansOriginalScheduleList,
  useV1LoansAdminLoansPartialUpdate,
  useV1LoansAdminLoansComingSoonCreate,
  getV1LoansAdminLoansCreditChecksRetrieveQueryKey,
  useV1LoansAdminLoansCreditChecksCreate,
  useV1LoansAdminLoansCreditChecksDestroy,
  useV1LoansAdminLoansCreditChecksRetrieve,
  useV1LoansAdminLoansCreditChecksUpdate,
  useV1LoansAdminLoansMonitoringCreate,
  useV1LoansAdminLoansRepaymentSourceCreate,
  getV1EntitiesAdminBorrowersDebtFacilitiesRetrieveQueryKey,
  getV1EntitiesAdminBorrowersDocumentsListQueryKey,
  getV1EntitiesAdminBorrowersFinancialYearsRetrieveQueryKey,
  useV1EntitiesAdminBorrowersDebtFacilitiesCreate,
  useV1EntitiesAdminBorrowersDebtFacilitiesDestroy,
  useV1EntitiesAdminBorrowersDebtFacilitiesMoveCreate,
  useV1LoansAdminLoansCreditChecksMoveCreate,
  useV1LoansAdminLoansReportingPlanUpdate,
  useV1EntitiesAdminBorrowersDebtFacilitiesRetrieve,
  useV1EntitiesAdminBorrowersDebtFacilitiesUpdate,
  useV1EntitiesAdminBorrowersDocumentsCheckCreate,
  useV1EntitiesAdminBorrowersDocumentsList,
  useV1EntitiesAdminBorrowersDocumentsMetadataCreate,
  useV1EntitiesAdminBorrowersDocumentsUploadCreate,
  useV1EntitiesAdminBorrowersFinancialYearsCreate,
  useV1EntitiesAdminBorrowersFinancialYearsDestroy,
  useV1EntitiesAdminBorrowersFinancialYearsRetrieve,
  useV1EntitiesAdminBorrowersFinancialYearsUpdate,
  type BorrowerDebtFacility,
  type BorrowerDocument,
  type BorrowerFinancialYear,
  type LoanCreditCheck,
  getV1LoansAdminLoansSecuritiesRetrieveQueryKey,
  getV1LoansAdminLoansSecurityProofsListQueryKey,
  useV1LoansAdminLoansSecuritiesCreate,
  useV1LoansAdminLoansSecuritiesDestroy,
  useV1LoansAdminLoansSecuritiesRetrieve,
  useV1LoansAdminLoansSecuritiesUpdate,
  type LoanSecurity,
  type LoanSecurityRequest,
  useV1LoansAdminLoansComingSoonDestroy,
  useV1LoansAdminLoansPublishCreate,
  useV1LoansAdminLoansScheduleList,
  useOriginatorClaimsAdminLoansCreate,
  useOriginatorClaimsAdminLoansFundingClose,
  useOriginatorClaimsAdminLoansHold,
  useOriginatorClaimsAdminLoansClaimPurchaseAnnex,
  useOriginatorClaimsAdminLoansPublish,
  useOriginatorClaimsAdminLoansRetrieve,
  useOriginatorClaimsAdminLoansSubscriptionCancel,
  useOriginatorClaimsAdminLoansOfferFailed,
  useEntitiesAdminCreditorModeRetrieve,
  getEntitiesAdminCreditorModeRetrieveQueryKey,
  useEntitiesAdminCreditorModeUpdate,
  useEntitiesAdminExternalDebtsCreate,
  useEntitiesAdminExternalDebtsEnd,
  useEntitiesAdminSnbRatesCreate,
  useOriginatorClaimsAdminLoansSubscriptionResume,
  useOriginatorClaimsAdminLoansUpdate,
  useOriginatorClaimsAdminLoanRepaymentsCreate,
  useOriginatorClaimsAdminOriginatorsCreate,
  useOriginatorClaimsAdminOriginatorsList,
  useOriginatorClaimsAdminOriginatorsUpdate,
  useOriginatorClaimsAdminSettlementsCreate,
  useOriginatorClaimsAdminSettlementsOutstandingList,
  useV1MarketplacePrimaryAdminLoansCancelFundingCreate,
  useV1MarketplacePrimaryAdminLoansExpiryScanCreate,
  useV1MarketplacePrimaryAdminOrdersReleaseBalanceCreate,
  useV1MarketplaceSecondaryAdminListingsRejectCreate,
  useV1MarketplaceSecondaryAdminListingsRemoveCreate,
  useV1QaDevModeAdvanceCreate,
  useV1QaDevModeEnableCreate,
  useV1QaDevModeRetrieve,
  useV1QaDevModeRevertCreate,
  useV1QaDevModeSnapshotCreate,
  useV1ReportingAdminReportsCreate,
  useV1ServicingAdminBorrowerRepaymentsAdvancePreviewCreate,
  useV1ServicingAdminBorrowerRepaymentsCreate,
  getV1ServicingAdminLoansServicingPositionRetrieveQueryKey,
  useV1ServicingAdminLoansDefaultDeclarationCancelCreate,
  useV1ServicingAdminLoansDefaultDeclarationCreate,
  useV1ServicingAdminLoansExpensesCreate,
  useV1ServicingAdminLoansPaymentPreviewCreate,
  useV1ServicingAdminLoansServicingPositionRetrieve,
  type EnginePaymentPreview,
  type LoanServicingPosition,
  useV1ServicingAdminLoansContractTerminationCreate,
  getV1ServicingAdminLoansRecoveryStagesRetrieveQueryKey,
  useV1ServicingAdminLoansRecoveryStagesCreate,
  useV1ServicingAdminLoansRecoveryStagesRemoveCreate,
  useV1ServicingAdminLoansRecoveryStagesRetrieve,
  useV1LoansAdminLoansHistoryRetrieve,
  useV1LoansAdminLoansSecuritiesMainCreate,
  useV1LoansAdminLoansSecuritiesMoveCreate,
  useV1AdminOpsUsersSupportRequestsRetrieve,
  useV1ServicingAdminLoansStatusThresholdsCreate,
  useV1ServicingAdminRecoveriesCreate,
  useV1ServicingAdminRiskNotesCreate,
  useV1ServicingAdminStatusScanCreate,
  type AccountAccessChangeRequest,
  type AdminDashboardQueueItem,
  type AdminTask,
  type AccountAccessChangeRequestReasonCodeEnum as AccountAccessReasonCode,
  type AdminLookupResult,
  type AdvanceRepaymentScheduleRow,
  type AdminUserDocument,
  type AdminUserDocumentArtifactResponse,
  type AdminSecondaryMarketListingRow,
  type AdminUserDirectoryRow,
  type AdminUserCreateRequest,
  type BalanceAgeingScanRequest,
  type BorrowerEntity,
  type BorrowerDisbursementFinalizeRequest,
  type BorrowerEntityCreateRequest,
  type BorrowerEntityTypeEnum as BorrowerEntityType,
  type BorrowerKybStatusEnum as BorrowerKybStatus,
  type BorrowerRepaymentAdvancePreviewResponse,
  type BorrowerRepaymentRecordRequest,
  type CategoryEnum as DocumentCategory,
  type CollateralTypeEnum as LoanCollateralType,
  type DecisionEnum as KycDecision,
  type DocumentTemplateVersion,
  type DocumentTemplateVersionCreateRequest,
  type FxExternalSettlementDeclareRequest,
  type InvestorWithdrawalCancelRequest,
  type InvestorWithdrawalFinalizeRequest,
  type KycAdminCase,
  type KycManualReviewDecisionRequest,
  type KycManualReviewDecisionRequestReasonCodeEnum as KycReasonCode,
  type LenderDepositDeclareRequest,
  type Loan,
  type LoanCreateRequest,
  type LoanInstallment,
  type LoanOriginator,
  type LoanOriginatorCreate,
  type LoanRecoveryPaymentRecordRequest,
  type LoanRiskNoteCreateRequest,
  type LoanServicingStatusScanRequest,
  type NewStatusEnum as AccountNewStatus,
  type PlatformFeature,
  type PlatformFeatures,
  type OriginalLoanScheduleRow,
  type OriginatorBorrowerRepaymentRequest,
  type OriginatorAdminLoanDetailResponse,
  type OriginatorFundingRoundCloseRequest,
  type OriginatorLoanCreate,
  type OriginatorSubscriptionCancellationRequest,
  type OriginatorSettlementQueueRow,
  type OriginatorSettlementRequest,
  type PatchedLoanOriginatorUpdate,
  type PatchedOriginatorLoanReplace,
  type PatchedBorrowerEntityUpdateRequest,
  type PatchedLoanUpdateRequest,
  type PeriodPresetEnum as ReportPeriodPreset,
  type PurposeEnum as LoanPurpose,
  type QaDevModeState,
  type RepaymentTypeEnum as LoanRepaymentType,
  type PrimaryInvestmentOrderReleaseRequest,
  type PrimaryLoanCancellationRequest,
  type PrimaryLoanExpiryScanRequest,
  type ReconciliationSnapshotCreateRequest,
  type RedactionModeEnum as ReportRedactionMode,
  type ReportGenerateRequest,
  type ReportGenerateRequestOutputFormatEnum as ReportOutputFormat,
  type ReportGenerateResponse,
  type ReportTypeEnum as AdminReportType,
  type RiskRatingEnum as LoanRiskRating,
  type V1EntitiesAdminBorrowersListKybStatus as BorrowerListKybStatus,
  type V1LoansAdminLoansListStatus as LoanListStatus,
  BorrowerDocumentTypeEnum
} from "../api/generated/banxumApi";
import { ApiClientError } from "../api/client/httpClient";
import { writeReadonlyImpersonation } from "../api/client/impersonation";
import { isFixturePreview } from "../investorPortal/data";
import { formatDate, formatDateTime, formatMoneyMinor, formatRateBps, minorUnitDecimalsForCurrency } from "../investorPortal/format";
import { Banner, Button, Card, Chip, Empty, Field, Modal, Money, Tooltip, type Tone } from "../investorPortal/ui";
import { adminFormDefaults } from "./adminFixtures";
import { financialYearCheckResults, minorToUnits, unitsToMinor } from "./statementUnits";
import { withIdempotencyKey } from "./adminIdempotency";
import { DeclarationReviewsCard, InvestorComplianceCard, SecurityProofsPanel, StaffRolesCard } from "./ComplianceDeclarations";
import { BorrowerInvestorPreviewModal } from "./BorrowerInvestorPreview";
import { StoryEditor } from "./StoryEditor";
import { emptyStory, type StoryDocument } from "../investorPortal/story";
import { adminHref, navigateAdmin, useAdminParam, useAdminSegments } from "./adminRoute";
import {
  isWithdrawalQueueItem,
  taskTypeLabel,
  uniqueQueueItems,
  useAdminWithdrawalHistoryData,
  useAuditEventsData,
  useAdminBorrowerLookupData,
  useAdminDocumentTemplateVersionLookupData,
  useAdminInvestorLookupData,
  useAdminKycCaseLookupData,
  useAdminLoanLookupData,
  useAdminPrimaryOrderLookupData,
  useAdminUserLookupData,
  useAdminSecondaryListingsData,
  useAdminOperationsDashboardData,
  useAdminTasksData,
  useAdminUsersDirectoryData,
  useAdminWithdrawalLookupData,
  useBorrowersData,
  collectionAccountFor,
  useCollectionAccountsData,
  useDocumentTemplateVersionsData,
  useFxDeltaReportData,
  useFxRealizedSettlementReportData,
  useInvestorBalanceSummaryData,
  useKycManualReviewsData,
  useAdminLoanData,
  useLoansData
} from "./data";
import { useAdminBusinessDate } from "./adminBusinessDate";
import {
  DepositAccountVerificationCard,
  ReturnedTransferForm,
  ReturnFailuresCard,
  SettlementCalendarsCard
} from "./ReturnsAndCalendars";
import { CollectionAccountSelect } from "./CollectionAccountSelect";
import { securityTypeLabel, securityTypeOptions } from "./securityTypes";
import { PayoutIbanQueue } from "./PayoutIbans";

type MutationLike = {
  isPending: boolean;
  error: unknown;
};

function copyAdminText(value: string) {
  const writeClipboard = navigator.clipboard?.writeText?.bind(navigator.clipboard);
  if (writeClipboard) {
    void writeClipboard(value);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = value;
  textarea.setAttribute("readonly", "true");
  textarea.style.left = "-9999px";
  textarea.style.position = "fixed";
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand("copy");
  document.body.removeChild(textarea);
}

function AdminCopyIdButton({ id, label }: { id: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const accessibleLabel = copied ? "Copied" : label;
  return (
    <Tooltip content={accessibleLabel} focusable={false}>
      <Button
        aria-label={accessibleLabel}
        className="copy-id-btn icon-only"
        icon="copy"
        onClick={(event) => {
          event.stopPropagation();
          copyAdminText(id);
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1400);
        }}
        size="sm"
        variant="ghost"
      />
    </Tooltip>
  );
}

const defaultCollectionAccount = adminFormDefaults.collectionAccount;

function labelize(value: string | null | undefined) {
  if (!value) return "-";
  if (value === "written_off") return "Written Off";
  if (value === "recovery_write_off") return "Recovery/default";
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function errorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  return "The request failed. Check the input, backend session, and audit logs.";
}



function refetchLive(refetch: () => Promise<unknown>) {
  if (!isFixturePreview) void refetch();
}

// Whole numbers only. Number.parseInt("25000.00") would silently give 25000 minor units
// (CHF 250.00 instead of 25'000.00), so anything that is not a plain integer falls back.
// Integer inputs also carry a pattern, so the browser blocks such a form before submit.
const INTEGER_INPUT_PATTERN = "-?[0-9]+";

function integerInputError(value: string, minorUnits = false) {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  if (!/^-?\d+$/.test(trimmed)) {
    return minorUnits
      ? "Enter whole minor units only: no decimals, spaces or separators (2500000 = 25'000.00)."
      : "Enter a whole number only: no decimals, spaces or separators.";
  }
  if (!Number.isSafeInteger(Number(trimmed))) return "This number is too large.";
  return undefined;
}

function intValue(value: string, fallback = 0) {
  const trimmed = value.trim();
  if (!/^-?\d+$/.test(trimmed)) return fallback;
  const parsed = Number(trimmed);
  return Number.isSafeInteger(parsed) ? parsed : fallback;
}

/** A stored decimal ("0.0500") as an admin types it ("0.05"); empty or missing gives "0". */
function decimalText(value: string | null | undefined) {
  const text = (value ?? "").trim();
  if (!text) return "0";
  return text.includes(".") ? text.replace(/0+$/, "").replace(/\.$/, "") : text;
}

async function readTextFile(file: File | undefined) {
  return file ? file.text() : "";
}

function parseJsonObject(value: string, label: string) {
  try {
    const parsed: unknown = JSON.parse(value);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error(`${label} must be a JSON object.`);
    }
    return parsed as Record<string, unknown>;
  } catch (error) {
    if (error instanceof Error && error.message.endsWith("must be a JSON object.")) throw error;
    throw new Error(`${label} is not valid JSON.`, { cause: error });
  }
}

function parseJsonArray(value: string, label: string) {
  try {
    const parsed: unknown = JSON.parse(value || "[]");
    if (!Array.isArray(parsed)) throw new Error(`${label} must be a JSON list.`);
    return parsed;
  } catch (error) {
    if (error instanceof Error && error.message.endsWith("must be a JSON list.")) throw error;
    throw new Error(`${label} is not valid JSON.`, { cause: error });
  }
}

function recordValue(value: unknown) {
  return value && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {};
}

function optionalMinorValue(value: string) {
  return value.trim() ? intValue(value) : null;
}

function bankAccountDetailsText(value: unknown) {
  if (!value || typeof value !== "object") return "";
  const maybeNotes = (value as { notes?: unknown }).notes;
  if (typeof maybeNotes === "string") return maybeNotes;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return "";
  }
}

function bankAccountDetailsPayload(value: string) {
  const trimmed = value.trim();
  if (!trimmed) return {};
  if (trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) return parsed as Record<string, unknown>;
    } catch {
      return { notes: trimmed };
    }
  }
  return { notes: trimmed };
}

type DownloadableArtifact = Pick<
  ReportGenerateResponse | AdminUserDocumentArtifactResponse,
  "content" | "content_encoding" | "content_type" | "filename"
>;

function artifactContentBytes(response: DownloadableArtifact) {
  if (response.content_encoding.toLowerCase().includes("base64")) {
    const binary = window.atob(response.content);
    return Uint8Array.from(binary, (char) => char.charCodeAt(0));
  }
  return new TextEncoder().encode(response.content);
}

function downloadArtifact(response: DownloadableArtifact) {
  const blob = new Blob([artifactContentBytes(response)], {
    type: response.content_type || "application/octet-stream"
  });
  const url = window.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = response.filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  window.URL.revokeObjectURL(url);
}

function downloadReportArtifact(response: ReportGenerateResponse) {
  downloadArtifact(response);
}

function statusTone(status: string): Tone {
  if (["approved", "active", "funded", "published", "repaid", "finalized", "current", "clean"].includes(status)) return "ok";
  if (["manual_review", "pending", "pending_review", "approval_requested", "late", "draft"].includes(status)) return "warn";
  if (["declined", "defaulted", "written_off", "locked", "closed", "restricted", "sanctions_hit"].includes(status)) return "bad";
  return "neutral";
}

function LoanFundingProgress({ loan }: { loan: Loan }) {
  const percent =
    loan.principal_minor > 0
      ? Math.min(100, Math.max(0, Math.round((loan.committed_principal_minor / loan.principal_minor) * 100)))
      : 0;

  return (
    <div className="admin-loan-funding-progress">
      <div className="admin-loan-funding-amounts">
        <span><Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /></span>
        <span><Money amountMinor={loan.principal_minor} currency={loan.currency} /></span>
      </div>
      <div
        aria-label={`Funding progress for ${loan.title}`}
        aria-valuemax={100}
        aria-valuemin={0}
        aria-valuenow={percent}
        className="admin-loan-funding-bar"
        role="progressbar"
      >
        <span style={{ width: `${percent}%` }} />
      </div>
      <div className="admin-loan-funding-caption">
        <span>Funded</span>
        <span>Total · {percent}% funded</span>
      </div>
    </div>
  );
}

function FieldGrid({ children }: { children: ReactNode }) {
  return <div className="admin-form-grid">{children}</div>;
}

function TextInput({
  label,
  value,
  onChange,
  required = false,
  type = "text",
  hint,
  placeholder,
  readOnly = false,
  integer = false
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  type?: string;
  hint?: string;
  placeholder?: string;
  readOnly?: boolean;
  /** Whole numbers only (bps, months, years): the form cannot be submitted with "7.5" or "1'000". */
  integer?: boolean;
}) {
  const error = integer ? integerInputError(value) : undefined;
  return (
    <Field error={error} hint={hint} label={label}>
      <input
        aria-invalid={error ? true : undefined}
        aria-label={label}
        inputMode={integer ? "numeric" : undefined}
        onChange={(event) => onChange(event.target.value)}
        pattern={integer ? INTEGER_INPUT_PATTERN : undefined}
        placeholder={placeholder}
        readOnly={readOnly}
        required={required}
        title={integer ? "Whole number only" : undefined}
        type={integer && type === "number" ? "text" : type}
        value={value}
      />
    </Field>
  );
}

function minorUnitPreview(value: string, currency: string) {
  const trimmed = value.trim();
  const normalizedCurrency = currency.trim().toUpperCase() || "CHF";
  if (!trimmed) return `Formatted amount: ${normalizedCurrency} -`;
  if (!/^-?\d+$/.test(trimmed)) return "Enter whole minor units only.";
  const parsed = Number.parseInt(trimmed, 10);
  if (!Number.isSafeInteger(parsed)) return "Amount is outside the safe display range.";
  return `Formatted amount: ${normalizedCurrency} ${formatMoneyMinor(parsed, normalizedCurrency)}`;
}

function MoneyMinorInput({
  label,
  value,
  onChange,
  currency,
  required = false,
  hint,
  placeholder,
  readOnly = false
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  currency: string;
  required?: boolean;
  hint?: string;
  placeholder?: string;
  readOnly?: boolean;
}) {
  const error = integerInputError(value, true);
  const helper = [minorUnitPreview(value, currency), hint].filter(Boolean).join(" ");
  return (
    <Field error={error} hint={helper} label={label}>
      <input
        aria-invalid={error ? true : undefined}
        aria-label={label}
        inputMode="numeric"
        onChange={(event) => onChange(event.target.value)}
        pattern={INTEGER_INPUT_PATTERN}
        placeholder={placeholder}
        readOnly={readOnly}
        required={required}
        title="Whole minor units only"
        value={value}
      />
    </Field>
  );
}

function addMonthsToDateString(value: string, months: number) {
  const [yearRaw, monthRaw, dayRaw] = value.split("-").map((part) => Number.parseInt(part, 10));
  const year = Number.isFinite(yearRaw) ? yearRaw : new Date().getUTCFullYear();
  const month = Number.isFinite(monthRaw) ? monthRaw : 1;
  const day = Number.isFinite(dayRaw) ? dayRaw : 1;
  const targetMonthIndex = month - 1 + months;
  const lastDay = new Date(Date.UTC(year, targetMonthIndex + 1, 0)).getUTCDate();
  const date = new Date(Date.UTC(year, targetMonthIndex, Math.min(day, lastDay)));
  return date.toISOString().slice(0, 10);
}

function splitMinorAmount(totalMinor: number, parts: number, index: number) {
  if (parts <= 0) return 0;
  const base = Math.trunc(totalMinor / parts);
  const remainder = totalMinor - base * parts;
  return base + (index < remainder ? 1 : 0);
}


function previewScheduleRows(loan: Loan, businessDate: string): LoanInstallment[] {
  const term = Math.max(1, loan.term_months || 1);
  // The loan's own schedule is generated from the financeable principal.
  const firstDueDate =
    loan.first_payment_date || addMonthsToDateString(loan.loan_start_date || loan.funding_deadline || businessDate, 1);
  const schedulePrincipalMinor = loan.principal_minor;
  const totalInterestMinor =
    loan.total_scheduled_interest_minor ||
    Math.round((schedulePrincipalMinor * loan.interest_rate_bps * term) / 120000);
  return Array.from({ length: term }, (_, index) => {
    const principalMinor = splitMinorAmount(schedulePrincipalMinor, term, index);
    const interestMinor = splitMinorAmount(totalInterestMinor, term, index);
    return {
      id: `${loan.id}-preview-installment-${index + 1}`,
      schedule_version: loan.schedule_version || 1,
      installment_number: index + 1,
      due_date: addMonthsToDateString(firstDueDate, index),
      principal_minor: principalMinor,
      interest_minor: interestMinor,
      total_minor: principalMinor + interestMinor,
      paid_principal_minor: 0,
      paid_interest_minor: 0,
      outstanding_principal_minor: principalMinor,
      outstanding_interest_minor: interestMinor,
      outstanding_total_minor: principalMinor + interestMinor,
      is_paid: false,
      days_past_due: 0,
      status: "upcoming",
      row_type: "scheduled_installment",
      label: `Installment ${index + 1}`,
      payment_date: null,
      admin_overridden: false,
    };
  });
}

type ScheduleRowLike = {
  installment_number: number;
  due_date: string;
  principal_minor: number;
  interest_minor: number;
  total_minor: number;
  outstanding_after_minor: number;
};

function annuityScheduleRows(
  principalMinor: number,
  interestRateBps: number,
  termMonths: number,
  startDate: string,
  startNumber = 1,
  firstDueMonthOffset = 1
): ScheduleRowLike[] {
  const term = Math.max(1, Math.trunc(termMonths) || 1);
  const principal = Math.max(0, Math.trunc(principalMinor) || 0);
  const monthlyRate = interestRateBps / 120000;
  const paymentMinor =
    monthlyRate > 0
      ? Math.round((principal * monthlyRate) / (1 - Math.pow(1 + monthlyRate, -term)))
      : Math.round(principal / term);
  let outstanding = principal;
  return Array.from({ length: term }, (_, index) => {
    const interestMinor = Math.round(outstanding * monthlyRate);
    const isLast = index === term - 1;
    const principalPortion = isLast ? outstanding : Math.max(0, Math.min(outstanding, paymentMinor - interestMinor));
    outstanding -= principalPortion;
    return {
      installment_number: startNumber + index,
      due_date: addMonthsToDateString(startDate, firstDueMonthOffset + index),
      principal_minor: principalPortion,
      interest_minor: interestMinor,
      total_minor: principalPortion + interestMinor,
      outstanding_after_minor: outstanding
    };
  });
}

function originalPreviewScheduleRows(
  principalMinor: number,
  interestRateBps: number,
  termMonths: number,
  startDate: string,
  repaymentType: string,
  interestOnlyMonths: number
): ScheduleRowLike[] {
  const term = Math.max(1, Math.trunc(termMonths) || 1);
  const principal = Math.max(0, Math.trunc(principalMinor) || 0);
  const monthlyRate = interestRateBps / 120000;
  const monthlyInterest = Math.round(principal * monthlyRate);

  if (
    repaymentType === RepaymentTypeEnum.bullet_periodic_interest ||
    repaymentType === RepaymentTypeEnum.interest_only_then_bullet
  ) {
    let outstanding = principal;
    return Array.from({ length: term }, (_, index) => {
      const principalPortion = index === term - 1 ? outstanding : 0;
      outstanding -= principalPortion;
      return {
        installment_number: index + 1,
        due_date: addMonthsToDateString(startDate, index + 1),
        principal_minor: principalPortion,
        interest_minor: monthlyInterest,
        total_minor: principalPortion + monthlyInterest,
        outstanding_after_minor: outstanding
      };
    });
  }

  if (repaymentType === RepaymentTypeEnum.amortizing_principal_interest) {
    let outstanding = principal;
    return Array.from({ length: term }, (_, index) => {
      const principalPortion = splitMinorAmount(principal, term, index);
      const interestMinor = Math.round(outstanding * monthlyRate);
      outstanding -= principalPortion;
      return {
        installment_number: index + 1,
        due_date: addMonthsToDateString(startDate, index + 1),
        principal_minor: principalPortion,
        interest_minor: interestMinor,
        total_minor: principalPortion + interestMinor,
        outstanding_after_minor: Math.max(0, outstanding)
      };
    });
  }

  if (repaymentType === RepaymentTypeEnum.interest_only_then_amortizing) {
    const ioMonths = Math.trunc(interestOnlyMonths) || 0;
    if (ioMonths <= 0 || ioMonths >= term) return [];
    const interestOnlyRows = Array.from({ length: ioMonths }, (_, index) => ({
      installment_number: index + 1,
      due_date: addMonthsToDateString(startDate, index + 1),
      principal_minor: 0,
      interest_minor: monthlyInterest,
      total_minor: monthlyInterest,
      outstanding_after_minor: principal
    }));
    return [
      ...interestOnlyRows,
      ...annuityScheduleRows(
        principal,
        interestRateBps,
        term - ioMonths,
        startDate,
        ioMonths + 1,
        ioMonths + 1
      )
    ];
  }

  return annuityScheduleRows(principal, interestRateBps, term, startDate);
}

function previewOriginalScheduleRows(loan: Loan): OriginalLoanScheduleRow[] {
  if (!loan.is_refinancing || !loan.original_loan_start_date) return [];
  const paidNumbers = new Set(loan.pre_publication_paid_installments ?? []);
  return originalPreviewScheduleRows(
    loan.original_principal_minor,
    loan.original_interest_rate_bps ?? 0,
    loan.original_term_months ?? 1,
    loan.original_loan_start_date,
    loan.original_repayment_type ?? loan.repayment_type,
    loan.original_interest_only_months ?? 0
  ).map((row) => ({ ...row, paid_before_publication: paidNumbers.has(row.installment_number) }));
}

function isPastBusinessDate(value: string, businessDate: string) {
  return value < businessDate;
}

function dateDifferenceDays(later: string, earlier: string) {
  const laterTimestamp = Date.parse(`${later}T00:00:00Z`);
  const earlierTimestamp = Date.parse(`${earlier}T00:00:00Z`);
  if (!Number.isFinite(laterTimestamp) || !Number.isFinite(earlierTimestamp)) return 0;
  return Math.round((laterTimestamp - earlierTimestamp) / 86_400_000);
}

function lookupDisplay(option: AdminLookupResult) {
  return `${option.label}${option.meta ? ` - ${option.meta}` : ""} (${option.id})`;
}

function payloadRecord(option: AdminLookupResult | null | undefined) {
  if (!option || typeof option.payload !== "object" || option.payload === null) return {};
  return option.payload as Record<string, unknown>;
}

function payloadString(option: AdminLookupResult | null | undefined, key: string) {
  const value = payloadRecord(option)[key];
  return typeof value === "string" ? value : "";
}

function compactInvestorReference(value: string) {
  return value.toUpperCase().match(/L[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{8,9}/)?.[0] ?? "";
}

function useDebouncedValue(value: string, delayMs = 250) {
  const [debounced, setDebounced] = useState(value);

  useEffect(() => {
    const timeout = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(timeout);
  }, [delayMs, value]);

  return debounced;
}

function AdminLookupInput({
  label,
  value,
  onChange,
  query,
  onQueryChange,
  options,
  loading,
  error,
  required = false,
  placeholder,
  hint,
  minLength = 3,
  onSelect,
  display = lookupDisplay
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  options: AdminLookupResult[];
  loading?: boolean;
  error?: unknown;
  required?: boolean;
  placeholder?: string;
  hint?: string;
  minLength?: number;
  onSelect?: (option: AdminLookupResult) => void;
  /** The text of one result (default: label - meta (id)). */
  display?: (option: AdminLookupResult) => string;
}) {
  const lookupDisplay = display;
  const listId = useId();
  const selected = options.find((option) => option.id === value) ?? null;
  const queryIsUnselected = required && Boolean(query.trim()) && !value;
  const displayValue = query || (selected ? lookupDisplay(selected) : value);
  const helper = [
    value ? `Selected ID: ${value}` : hint || `Type at least ${minLength} characters to search.`,
    queryIsUnselected ? "Select a matching result before submitting." : "",
    loading ? "Searching..." : "",
    error ? errorMessage(error) : ""
  ].filter(Boolean).join(" ");

  function handleChange(rawValue: string) {
    const matched = options.find(
      (option) => option.id === rawValue || lookupDisplay(option) === rawValue
    );
    if (matched) {
      onChange(matched.id);
      onQueryChange(lookupDisplay(matched));
      onSelect?.(matched);
      return;
    }
    onQueryChange(rawValue);
    onChange("");
  }

  return (
    <Field hint={helper} label={label}>
      <input
        list={listId}
        onBlur={(event) => {
          const matched = options.find((option) => lookupDisplay(option) === event.target.value);
          if (matched) handleChange(lookupDisplay(matched));
        }}
        onChange={(event) => handleChange(event.target.value)}
        placeholder={placeholder}
        required={required}
        aria-invalid={queryIsUnselected || undefined}
        onInvalid={(event) => {
          if (queryIsUnselected) {
            event.currentTarget.setCustomValidity("Select a matching result from the lookup before submitting.");
          }
        }}
        onInput={(event) => event.currentTarget.setCustomValidity("")}
        value={displayValue}
      />
      <datalist id={listId}>
        {options.map((option) => (
          <option key={option.id} value={lookupDisplay(option)} />
        ))}
      </datalist>
    </Field>
  );
}

function InvestorLookupInput({
  label = "Investor",
  value,
  onChange,
  query,
  onQueryChange,
  iban = "",
  status,
  required = false,
  placeholder,
  hint,
  onSelect,
  onResults
}: {
  label?: string;
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  iban?: string;
  status?: string;
  required?: boolean;
  placeholder?: string;
  hint?: string;
  onSelect?: (option: AdminLookupResult) => void;
  onResults?: (options: AdminLookupResult[]) => void;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const debouncedIban = useDebouncedValue(iban);
  const lookup = useAdminInvestorLookupData({ q: debouncedQuery, iban: debouncedIban, status, limit: 20 });
  useEffect(() => {
    onResults?.(lookup.data ?? []);
  }, [lookup.data, onResults]);
  return (
    <AdminLookupInput
      error={lookup.error}
      hint={hint || "Search by investor reference, full name, email, UUID, or matching payout IBAN."}
      label={label}
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      onSelect={onSelect}
      options={lookup.data ?? []}
      placeholder={placeholder || "Reference, name, email, UUID, or IBAN"}
      query={query}
      required={required}
      value={value}
    />
  );
}

function UserLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  required = false,
  label = "User"
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  required?: boolean;
  label?: string;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminUserLookupData({ q: debouncedQuery, limit: 20 });
  return (
    <AdminLookupInput
      error={lookup.error}
      hint="Search by UUID, full name, email, or investor reference."
      label={label}
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      options={lookup.data ?? []}
      placeholder="Name, email, reference, or UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function BorrowerLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  required = false,
  onSelect
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  required?: boolean;
  onSelect?: (option: AdminLookupResult) => void;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminBorrowerLookupData({ q: debouncedQuery, limit: 20 });
  return (
    <AdminLookupInput
      error={lookup.error}
      hint="Search by borrower legal name, registration number, country, KYB status, or UUID."
      label="Borrower"
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      onSelect={onSelect}
      options={lookup.data ?? []}
      placeholder="Borrower name, registration, or UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function LoanLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  required = false,
  status,
  borrowerId,
  onSelect
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  required?: boolean;
  status?: string;
  borrowerId?: string;
  onSelect?: (option: AdminLookupResult) => void;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminLoanLookupData({ q: debouncedQuery, status, borrower_id: borrowerId, limit: 20 });
  return (
    <AdminLookupInput
      error={lookup.error}
      hint="Search by loan title, borrower name, status, or UUID."
      label="Loan"
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      onSelect={onSelect}
      options={lookup.data ?? []}
      placeholder="Loan title, borrower, status, or UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function KycCaseLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  required = false,
  onSelect
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  required?: boolean;
  onSelect?: (option: AdminLookupResult) => void;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminKycCaseLookupData({ q: debouncedQuery, limit: 20 });
  return (
    <AdminLookupInput
      error={lookup.error}
      hint="Search by person name, email, investor reference, subject reference, Didit session, or case UUID."
      label="KYC case"
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      onSelect={onSelect}
      options={lookup.data ?? []}
      placeholder="Name, email, Didit session, reference, or UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function WithdrawalLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  required = false,
  onSelect
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  required?: boolean;
  onSelect?: (option: AdminLookupResult) => void;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminWithdrawalLookupData({ q: debouncedQuery, status: "requested", limit: 20 });
  return (
    <AdminLookupInput
      error={lookup.error}
      hint="Search by lender name, email, reference, withdrawal UUID, or IBAN suffix."
      label="Requested withdrawal"
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      onSelect={onSelect}
      options={lookup.data ?? []}
      placeholder="Lender, amount context, date, IBAN suffix, or UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function primaryOrderAmount(option: AdminLookupResult) {
  const payload = payloadRecord(option);
  const rawStatus = payloadString(option, "status");
  const kind = payloadString(option, "display_amount_kind") || ({
    balance_allocated: "reserved", partially_allocated: "reserved",
    closed_invested: "invested", balance_released: "released"
  }[rawStatus] ?? "requested");
  const amount = payload.display_amount_minor ?? (kind === "requested" ? payload.requested_amount_minor
    : kind === "reserved" ? payload.reserved_amount_minor ?? payload.allocated_amount_minor : payload.allocated_amount_minor);
  return {
    amountMinor: typeof amount === "number" ? amount : 0,
    currency: payloadString(option, "currency"),
    kind, rawStatus, status: labelize(rawStatus)
  };
}

/**
 * QA 2026-12-04: a result of the order search starts with the amount and the status. The
 * browser cuts a long suggestion, and the amount was at its end, after the investor and the loan.
 */
function primaryOrderDisplay(option: AdminLookupResult) {
  const order = primaryOrderAmount(option);
  return `${order.currency} ${formatMoneyMinor(order.amountMinor, order.currency)} ${order.kind} · ${order.status} · ${option.label} (${option.id})`;
}

function PrimaryOrderLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  onSelect,
  required = false
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  onSelect?: (option: AdminLookupResult) => void;
  required?: boolean;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminPrimaryOrderLookupData({ q: debouncedQuery, limit: 20 });
  return (
    <AdminLookupInput
      display={primaryOrderDisplay}
      error={lookup.error}
      hint="Search by investor name, email, reference, loan title, or order UUID."
      label="Primary order"
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      onSelect={onSelect}
      options={lookup.data ?? []}
      placeholder="Investor, loan title, or order UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function TemplateVersionLookupInput({
  value,
  onChange,
  query,
  onQueryChange,
  category,
  required = false
}: {
  value: string;
  onChange: (value: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  category?: string;
  required?: boolean;
}) {
  const debouncedQuery = useDebouncedValue(query);
  const lookup = useAdminDocumentTemplateVersionLookupData({ q: debouncedQuery, category, limit: 20 });
  return (
    <AdminLookupInput
      error={lookup.error}
      hint="Search by title, template key, legal review reference, or version UUID."
      label="Template version"
      loading={lookup.isFetching}
      onChange={onChange}
      onQueryChange={onQueryChange}
      options={lookup.data ?? []}
      placeholder="Template title, key, legal ref, or UUID"
      query={query}
      required={required}
      value={value}
    />
  );
}

function SelectInput<T extends string>({
  label,
  value,
  onChange,
  options,
  hint,
  optionLabel = labelize,
  disabled = false
}: {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: readonly T[];
  hint?: string;
  optionLabel?: (option: T) => string;
  disabled?: boolean;
}) {
  // QA 2026-12-04: a stored value that is not in the list is still shown. Without it the
  // browser shows the first option, which is not the value of the record.
  const shownOptions = value && !options.includes(value) ? [value, ...options] : options;
  return (
    <Field hint={hint} label={label}>
      <select aria-label={label} disabled={disabled} onChange={(event) => onChange(event.target.value as T)} value={value}>
        {!value && !options.includes(value) ? <option disabled value="">Not set</option> : null}
        {shownOptions.map((option) => (
          <option key={option} value={option}>
            {options.includes(option) ? optionLabel(option) : labelize(option)}
          </option>
        ))}
      </select>
    </Field>
  );
}

function TextAreaInput({
  label,
  value,
  onChange,
  required = false,
  rows = 3,
  hint,
  placeholder
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  rows?: number;
  hint?: string;
  placeholder?: string;
}) {
  return (
    <Field hint={hint} label={label}>
      <textarea
        aria-label={label}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        required={required}
        rows={rows}
        value={value}
      />
    </Field>
  );
}

function ActionFooter({
  mutation,
  previewMessage,
  successMessage,
  disabled = false,
  submitLabel
}: {
  mutation: MutationLike;
  previewMessage: string | null;
  successMessage?: string;
  disabled?: boolean;
  submitLabel: string;
}) {
  return (
    <div className="admin-action-footer">
      {mutation.error ? (
        <Banner tone="bad" title="Action failed">
          {errorMessage(mutation.error)}
        </Banner>
      ) : null}
      {previewMessage ? (
        <Banner tone="info" title="Preview action recorded">
          {previewMessage}
        </Banner>
      ) : null}
      {successMessage ? (
        <Banner tone="ok" title="Action submitted">
          {successMessage}
        </Banner>
      ) : null}
      <Button disabled={disabled || mutation.isPending} type="submit" variant="primary">
        {submitLabel}
      </Button>
    </div>
  );
}

function PreviewNotice({ children }: { children: ReactNode }) {
  if (!isFixturePreview) return null;
  return (
    <Banner tone="info" title="Preview admin mode">
      {children}
    </Banner>
  );
}

function JsonPreview({ value }: { value: unknown }) {
  return <pre className="admin-json">{JSON.stringify(value, null, 2)}</pre>;
}

function OperationConfirmButton({
  children,
  title,
  description,
  details,
  confirmLabel,
  onConfirm,
  disabled = false,
  variant = "default"
}: {
  children: ReactNode;
  title: string;
  description: string;
  details: Array<{ label: string; value: ReactNode }>;
  confirmLabel: string;
  onConfirm: () => void;
  disabled?: boolean;
  variant?: "default" | "primary" | "danger";
}) {
  const [open, setOpen] = useState(false);

  function confirm() {
    onConfirm();
    setOpen(false);
  }

  return (
    <>
      <Button disabled={disabled} onClick={() => setOpen(true)} variant={variant}>
        {children}
      </Button>
      {open ? (
        <Modal title={title} onClose={() => setOpen(false)}>
          <div className="admin-confirm-body">
            <Banner tone={variant === "danger" ? "bad" : "warn"} title="Review before submitting">
              {description}
            </Banner>
            <div className="admin-detail-grid">
              {details.map((detail) => (
                <div className="admin-review-row" key={detail.label}>
                  <span>{detail.label}</span>
                  <strong>{detail.value}</strong>
                </div>
              ))}
            </div>
            <div className="modal-foot inline-foot">
              <Button onClick={() => setOpen(false)}>Cancel</Button>
              <Button onClick={confirm} variant={variant === "danger" ? "danger" : "primary"}>
                {confirmLabel}
              </Button>
            </div>
          </div>
        </Modal>
      ) : null}
    </>
  );
}

function SectionHeader({
  title,
  description,
  action
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="admin-dashboard-head">
      <div>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      {action}
    </div>
  );
}

function EntityTableHeader({
  title,
  description,
  search,
  onSearch,
  searchPlaceholder,
  filters,
  action
}: {
  title: string;
  description: string;
  search?: string;
  onSearch?: (value: string) => void;
  searchPlaceholder?: string;
  filters?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="admin-entity-head">
      <div>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      <div className="admin-entity-actions">
        {onSearch ? (
          <input
            aria-label={`Search ${title}`}
            className="admin-search-input"
            onChange={(event) => onSearch(event.target.value)}
            placeholder={searchPlaceholder || "Search"}
            value={search ?? ""}
          />
        ) : null}
        {filters}
        {action}
      </div>
    </div>
  );
}

function UnsupportedRemoveNote({ label }: { label: string }) {
  const explanation = `${label} records are retained for audit evidence.`;
  return (
    <Tooltip content={explanation} label={`No delete. ${explanation}`}>
      <span className="admin-action-note">No delete</span>
    </Tooltip>
  );
}

export function CompliancePanel() {
  const kycQuery = useKycManualReviewsData();
  const cases = useMemo(() => kycQuery.data ?? [], [kycQuery.data]);
  // The selected case and page live in the URL (?case=<id>&page=2).
  const [caseParam, setSelectedCaseId] = useAdminParam("case");
  const selectedCaseId = caseParam || cases[0]?.id || "";
  const [pageParam, setPageParam] = useAdminParam("page");
  const pageSize = 10;
  const pageCount = Math.max(1, Math.ceil(cases.length / pageSize));
  const requestedPage = Math.max(0, intValue(pageParam, 1) - 1);
  const page = requestedPage > pageCount - 1 ? 0 : requestedPage;
  const setPage = (update: (current: number) => number) => {
    const next = update(page);
    setPageParam(next > 0 ? String(next + 1) : "");
  };
  const pageCases = cases.slice(page * pageSize, page * pageSize + pageSize);

  return (
    <div className="admin-content">
      <PreviewNotice>Compliance cases are dummy Didit status mappings. Live mode reads only backend-owned KYC evidence.</PreviewNotice>
      <section className="admin-kpi-grid">
        <StatLike label="Manual review" value={cases.length} sub="Provider-routed cases" />
        <StatLike label="PEP/high risk" value={cases.filter((item) => item.detected_flags.some((flag) => flag.includes("pep") || flag.includes("high"))).length} sub="AML officer queue" />
        <StatLike label="Pending decision" value={cases.filter((item) => !item.decision_at).length} sub="No Garanta decision yet" />
        <StatLike label="Provider" value={cases[0]?.provider ?? "Didit"} sub="External KYC/KYB provider" />
      </section>

      <section className="admin-stack">
        <DeclarationReviewsCard />
        <InvestorComplianceCard />
        <StaffRolesCard />
      </section>

      <section className="admin-stack">
        <Card padded>
          <SectionHeader
            action={<Button icon="refresh" onClick={() => refetchLive(kycQuery.refetch)} size="sm">Refresh</Button>}
            description="Review KYC/KYB cases routed to Garanta manual review. Click a row to load it into the AML decision panel below. Sanctions and fraud blocks remain non-overridable server-side."
            title="KYC manual review"
          />
          {cases.length ? (
            <>
              <div className="table-wrap admin-table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Reference</th>
                      <th>Status</th>
                      <th>Risk</th>
                      <th>Flags</th>
                      <th>Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pageCases.map((item) => (
                      <tr
                        className={selectedCaseId === item.id ? "admin-selected-row" : ""}
                        key={item.id}
                        onClick={() => setSelectedCaseId(item.id)}
                      >
                        <td>
                          <strong>{item.user_full_name || labelize(item.subject_type)}</strong>
                          <span className="muted mono">{item.subject_reference || item.user_id || "-"}</span>
                        </td>
                        <td className="mono">{item.user_email || "-"}</td>
                        <td className="mono">{item.investor_reference || "-"}</td>
                        <td><Chip tone={statusTone(item.status)}>{labelize(item.status)}</Chip></td>
                        <td>{labelize(item.risk_classification)}</td>
                        <td>
                          <div className="row gap-4 wrap">
                            {item.detected_flags.length
                              ? item.detected_flags.map((flag) => <Chip key={flag} tone="warn">{labelize(flag)}</Chip>)
                              : "-"}
                          </div>
                        </td>
                        <td>{formatDateTime(item.updated_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {cases.length > pageSize ? (
                <div className="admin-pager">
                  <span className="muted">
                    Showing {page * pageSize + 1}&ndash;{Math.min(cases.length, (page + 1) * pageSize)} of {cases.length}
                  </span>
                  <div className="row gap-8">
                    <Button disabled={page === 0} onClick={() => setPage((current) => Math.max(0, current - 1))} size="sm">Previous</Button>
                    <span className="muted">Page {page + 1} of {pageCount}</span>
                    <Button disabled={page >= pageCount - 1} onClick={() => setPage((current) => Math.min(pageCount - 1, current + 1))} size="sm">Next</Button>
                  </div>
                </div>
              ) : null}
            </>
          ) : (
            <Empty icon="shield" title="No manual-review cases">
              KYC/KYB review items will appear when Didit routes a case to Garanta.
            </Empty>
          )}
        </Card>
        <ManualKycDecisionForm cases={cases} defaultCaseId={selectedCaseId} />
      </section>

    </div>
  );
}

type KycCaseDetail = {
  name: string;
  email: string;
  reference: string;
  subjectReference: string;
  subjectType: string;
  status: string;
  risk: string;
  flags: string[];
  blockingReason: string;
  providerSession: string;
  providerVerification: string;
  providerReport: string;
  amlScreening: string;
};

function buildKycCaseDetail(source: Record<string, unknown> | null | undefined): KycCaseDetail | null {
  if (!source) return null;
  const str = (key: string) => {
    const value = source[key];
    return typeof value === "string" ? value : value == null ? "" : String(value);
  };
  const flags = Array.isArray(source.detected_flags)
    ? source.detected_flags.filter((flag): flag is string => typeof flag === "string")
    : [];
  return {
    name: str("user_full_name"),
    email: str("user_email"),
    reference: str("investor_reference"),
    subjectReference: str("subject_reference"),
    subjectType: str("subject_type"),
    status: str("status"),
    risk: str("risk_classification"),
    flags,
    blockingReason: str("blocking_reason"),
    providerSession: str("provider_session_id"),
    providerVerification: str("provider_verification_id"),
    providerReport: str("provider_report_id"),
    amlScreening: str("aml_screening_id")
  };
}

function KycCaseDetailCard({ detail }: { detail: KycCaseDetail }) {
  const refs: Array<[string, string]> = [
    ["Reference", detail.reference],
    ["Subject", detail.subjectReference],
    ["Risk", detail.risk ? labelize(detail.risk) : ""],
    ["Report", detail.providerReport],
    ["AML screening", detail.amlScreening],
    ["Didit session", detail.providerSession],
    ["Verification", detail.providerVerification]
  ];
  return (
    <div className="kyc-detail">
      <div className="row spread wrap" style={{ gap: 8 }}>
        <div>
          <div className="col-strong">{detail.name || labelize(detail.subjectType) || "Selected case"}</div>
          <div className="muted mono" style={{ fontSize: 12 }}>{detail.email || detail.subjectReference || "-"}</div>
        </div>
        {detail.status ? <Chip tone={statusTone(detail.status)}>{labelize(detail.status)}</Chip> : null}
      </div>
      {detail.flags.length ? (
        <div className="row gap-4 wrap" style={{ marginTop: 8 }}>
          {detail.flags.map((flag) => <Chip key={flag} tone="warn">{labelize(flag)}</Chip>)}
        </div>
      ) : null}
      <div className="admin-context-bar" style={{ marginTop: 10 }}>
        {refs
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <span key={label}>{label} <strong className="mono">{value}</strong></span>
          ))}
      </div>
      {detail.blockingReason ? (
        <p className="muted" style={{ fontSize: 12.5, margin: "8px 0 0" }}>{detail.blockingReason}</p>
      ) : null}
    </div>
  );
}

export function ManualKycDecisionForm({ cases, defaultCaseId }: { cases: KycAdminCase[]; defaultCaseId: string }) {
  const [caseId, setCaseId] = useState(defaultCaseId);
  const [caseQuery, setCaseQuery] = useState(defaultCaseId);
  const [selectedOption, setSelectedOption] = useState<AdminLookupResult | null>(null);
  const [decision, setDecision] = useState<KycDecision>(DecisionEnum.approve);
  const [reasonCode, setReasonCode] = useState<KycReasonCode>(KycManualReviewDecisionRequestReasonCodeEnum.pep_review);
  const [note, setNote] = useState("");
  const [evidenceSummary, setEvidenceSummary] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1KycAdminCasesManualReviewCreate({
    mutation: {
      onSuccess: () => setSuccess("Manual-review decision was submitted and audited.")
    }
  });

  useEffect(() => {
    setCaseId(defaultCaseId);
    setCaseQuery(defaultCaseId);
  }, [defaultCaseId]);

  const tableCase = cases.find((item) => item.id === caseId) as unknown as Record<string, unknown> | undefined;
  const lookupPayload =
    selectedOption && selectedOption.id === caseId ? payloadRecord(selectedOption) : null;
  const detail = buildKycCaseDetail(tableCase ?? lookupPayload);

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: KycManualReviewDecisionRequest = { decision, reason_code: reasonCode, note, evidence_summary: evidenceSummary };
    if (isFixturePreview) {
      setPreview(`${labelize(decision)} recorded for ${detail?.name || caseId || "selected case"}.`);
      return;
    }
    mutation.mutate({ caseId, data });
  }

  return (
    <Card padded>
      <h2>Record AML decision</h2>
      <p>Select the case, review the person&apos;s details below, then record the decision. The backend enforces allowed status transitions.</p>
      <form className="admin-action-form" onSubmit={submit}>
        <KycCaseLookupInput
          onChange={setCaseId}
          onQueryChange={setCaseQuery}
          onSelect={setSelectedOption}
          query={caseQuery}
          required
          value={caseId}
        />
        {detail ? <KycCaseDetailCard detail={detail} /> : null}
        <FieldGrid>
          <SelectInput label="Decision" onChange={setDecision} options={Object.values(DecisionEnum)} value={decision} />
          <SelectInput label="Reason code" onChange={setReasonCode} options={Object.values(KycManualReviewDecisionRequestReasonCodeEnum)} value={reasonCode} />
        </FieldGrid>
        <TextAreaInput label="Officer note" onChange={setNote} value={note} />
        <TextAreaInput label="Evidence summary" onChange={setEvidenceSummary} value={evidenceSummary} />
        <ActionFooter mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Submit KYC decision" />
      </form>
    </Card>
  );
}

export function AccountAccessForm({
  defaultUserId = "",
  defaultUserQuery = ""
}: {
  defaultUserId?: string;
  defaultUserQuery?: string;
}) {
  const [userId, setUserId] = useState(defaultUserId);
  const [userQuery, setUserQuery] = useState(defaultUserQuery || defaultUserId);
  const [newStatus, setNewStatus] = useState<AccountNewStatus>(NewStatusEnum.restricted);
  const [reasonCode, setReasonCode] = useState<AccountAccessReasonCode>(AccountAccessChangeRequestReasonCodeEnum.compliance_hold);
  const [note, setNote] = useState("");
  const [evidenceSummary, setEvidenceSummary] = useState("");
  const [cleanAccountConfirmed, setCleanAccountConfirmed] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1AuthAdminUsersAccessCreate({
    mutation: { onSuccess: () => setSuccess("Account access change was saved and audit-logged.") }
  });

  useEffect(() => {
    setUserId(defaultUserId);
    setUserQuery(defaultUserQuery || defaultUserId);
  }, [defaultUserId, defaultUserQuery]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: AccountAccessChangeRequest = {
      new_status: newStatus,
      reason_code: reasonCode,
      note,
      evidence_summary: evidenceSummary,
      clean_account_confirmed: cleanAccountConfirmed
    };
    if (isFixturePreview) {
      setPreview(`${labelize(newStatus)} status prepared for ${userId || "user"}.`);
      return;
    }
    mutation.mutate({ userId, data });
  }

  return (
    <Card padded>
      <SectionHeader
        description="Restrict, lock, reactivate or close a user account. Clean-account confirmation is an admin attestation until balance/holding checks are wired into this endpoint."
        title="Account access controls"
      />
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <UserLookupInput
            label="User account"
            onChange={setUserId}
            onQueryChange={setUserQuery}
            query={userQuery}
            required
            value={userId}
          />
          <SelectInput label="New account status" onChange={setNewStatus} options={Object.values(NewStatusEnum)} value={newStatus} />
          <SelectInput label="Reason code" onChange={setReasonCode} options={Object.values(AccountAccessChangeRequestReasonCodeEnum)} value={reasonCode} />
        </FieldGrid>
        <TextAreaInput label="Admin note" onChange={setNote} value={note} />
        <TextAreaInput label="Evidence summary" onChange={setEvidenceSummary} value={evidenceSummary} />
        <label className="check-row">
          <input checked={cleanAccountConfirmed} onChange={(event) => setCleanAccountConfirmed(event.target.checked)} type="checkbox" />
          Clean/empty account checked where required for closure.
        </label>
        <ActionFooter mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Apply access change" />
      </form>
    </Card>
  );
}

function FinancePendingTasksTable({
  onSelectWithdrawal
}: {
  onSelectWithdrawal: (withdrawalId: string) => void;
}) {
  const taskQuery = useAdminTasksData({ pending_only: true, workstream: "finance", limit: 100 });
  const dashboardQuery = useAdminOperationsDashboardData({ due_window_days: 7, limit: 50 });
  const tasks = taskQuery.data ?? [];
  const queues = dashboardQuery.data?.queues;
  // Forced withdrawals appear in both withdrawal queues; list each one once.
  const queueItems: AdminDashboardQueueItem[] = queues
    ? uniqueQueueItems([
        ...queues.bank_operations_pending,
        ...queues.withdrawals_requested,
        ...queues.forced_withdrawals_requested,
        ...queues.fx_settlement_deltas,
        ...queues.reconciliation_breaks
      ])
    : [];

  function selectWithdrawal(item: AdminDashboardQueueItem) {
    onSelectWithdrawal(item.object_id);
    window.setTimeout(() => {
      document.getElementById("admin-withdrawal-execution")?.scrollIntoView({
        behavior: "smooth",
        block: "start"
      });
    }, 0);
  }

  return (
    <Card padded>
      <div className="admin-panel-head">
        <div>
          <h2>Pending finance operations</h2>
          <p>Verification tasks and live bank, withdrawal, FX, and reconciliation queues requiring action.</p>
        </div>
        <Button
          icon="refresh"
          onClick={() => {
            refetchLive(taskQuery.refetch);
            refetchLive(dashboardQuery.refetch);
          }}
          size="sm"
        >
          Refresh
        </Button>
      </div>
      {taskQuery.error || dashboardQuery.error ? (
        <Banner tone="bad" title="Could not load pending finance work">
          {errorMessage(taskQuery.error || dashboardQuery.error)}
        </Banner>
      ) : null}
      {tasks.length || queueItems.length ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table admin-finance-work-table">
            <thead>
              <tr>
                <th>Work item</th>
                <th>Status</th>
                <th>Priority</th>
                <th>Due</th>
                <th>Amount</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((task: AdminTask) => (
                <tr key={`task-${task.id}`}>
                  <td>
                    <strong>{task.title}</strong>
                    <span className="mono muted">{taskTypeLabel(task.task_type)}</span>
                  </td>
                  <td><Chip status={task.status}>{labelize(task.status)}</Chip></td>
                  <td><Chip dot={false} tone={task.priority === "high" || task.priority === "urgent" ? "warn" : "neutral"}>{labelize(task.priority)}</Chip></td>
                  <td className="mono">{task.due_at ? formatDateTime(task.due_at) : "-"}</td>
                  <td className="muted">-</td>
                  <td><span className="muted">Review in Tasks</span></td>
                </tr>
              ))}
              {queueItems.map((item) => (
                <tr key={`queue-${item.kind}-${item.id}`}>
                  <td>
                    <strong>{item.title}</strong>
                    <span className="mono muted">{labelize(item.kind)}</span>
                    {(item.metadata as { is_forced?: unknown } | null)?.is_forced === true ? (
                      <Chip dot={false} tone="warn">Forced return (day 57 rule)</Chip>
                    ) : null}
                  </td>
                  <td><Chip status={item.status}>{labelize(item.status)}</Chip></td>
                  <td><Chip dot={false} tone={item.priority === "high" || item.priority === "urgent" ? "warn" : "neutral"}>{labelize(item.priority)}</Chip></td>
                  <td className="mono">{item.due_at ? formatDateTime(item.due_at) : item.due_date ? formatDate(item.due_date) : "-"}</td>
                  <td>{item.amount_minor === null ? <span className="muted">-</span> : <Money amountMinor={item.amount_minor} currency={item.currency} />}</td>
                  <td>
                    {isWithdrawalQueueItem(item) ? (
                      <Button onClick={() => selectWithdrawal(item)} size="sm">Resolve</Button>
                    ) : (
                      <span className="muted">Open from dashboard</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty icon="checkCircle" title="No pending finance operations">
          No finance task or operational queue currently requires action.
        </Empty>
      )}
    </Card>
  );
}

export function FinanceOpsPanel() {
  const queryClient = useQueryClient();
  const [selectedWithdrawalId, setSelectedWithdrawalId] = useAdminParam("withdrawal");
  return (
    <div className="admin-content">
      <PreviewNotice>Finance forms use dummy IDs in preview. Live submissions post to the ledger, FX and reconciliation services.</PreviewNotice>
      <FinancePendingTasksTable onSelectWithdrawal={setSelectedWithdrawalId} />
      <WithdrawalHistoryCard />
      <ReturnFailuresCard />
      <OriginatorSettlementQueue />
      <section className="admin-module-grid">
        <DepositForm />
        <PayoutIbanQueue />
        <ReturnedTransferForm />
        <DepositAccountVerificationCard />
        <SettlementCalendarsCard />
        <BalanceSummaryLookup />
        <BalanceAgeingScanForm />
        <ReconciliationSnapshotForm />
        <WithdrawalOpsForm
          initialWithdrawalId={selectedWithdrawalId}
          onSelected={setSelectedWithdrawalId}
          onCompleted={(withdrawalId) => {
            if (new URLSearchParams(window.location.search).get("withdrawal") === withdrawalId) setSelectedWithdrawalId("");
            void queryClient.invalidateQueries();
          }}
        />
        <BorrowerDisbursementForm />
        <FxAdminOps />
      </section>
    </div>
  );
}

function OriginatorSettlementQueue() {
  const queueQuery = useOriginatorClaimsAdminSettlementsOutstandingList({
    query: { enabled: !isFixturePreview, retry: false }
  });
  const rows: OriginatorSettlementQueueRow[] = queueQuery.data ?? [];
  const [selectedKey, setSelectedKey] = useAdminParam("settlement");
  const selected = selectedKey
    ? rows.find((row) => `${row.originator_id}:${row.currency}` === selectedKey)
    : rows[0];
  const [success, setSuccess] = useState("");

  return (
    <Card padded>
      <div className="row spread wrap gap-12">
        <div><h2>Loan Originator settlement queue</h2><p>Purchase proceeds and servicing proceeds accrue separately, then settle in an evidenced batch within five calendar days.</p></div>
        <Button icon="refresh" onClick={() => refetchLive(queueQuery.refetch)} size="sm">Refresh</Button>
      </div>
      {queueQuery.error ? <Banner tone="bad" title="Could not load originator payables">{errorMessage(queueQuery.error)}</Banner> : null}
      {rows.length ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead><tr><th>Originator</th><th>Currency</th><th>Total payable</th><th>Purchase proceeds</th><th>Servicing proceeds</th><th>Items</th><th>Settlement due</th><th /></tr></thead>
            <tbody>{rows.map((row) => {
              const key = `${row.originator_id}:${row.currency}`;
              return <tr className={selected && key === `${selected.originator_id}:${selected.currency}` ? "admin-selected-row" : ""} key={key} onClick={() => setSelectedKey(key)}><td><strong>{row.originator_name}</strong></td><td>{row.currency}</td><td><Money amountMinor={row.amount_minor} currency={row.currency} /></td><td><Money amountMinor={row.purchase_amount_minor} currency={row.currency} /></td><td><Money amountMinor={row.servicing_amount_minor} currency={row.currency} /></td><td>{row.purchase_count} purchases · {row.repayment_count} repayments</td><td>{formatDateTime(row.settlement_due_at)}</td><td><Button size="sm" onClick={(event) => { event.stopPropagation(); setSelectedKey(key); }}>Select</Button></td></tr>;
            })}</tbody>
          </table>
        </div>
      ) : (
        <Empty icon="checkCircle" title="No Loan Originator payables">Purchase and servicing payables awaiting batch settlement appear here.</Empty>
      )}
      {selected ? (
        <OriginatorSettlementForm
          key={`${selected.originator_id}:${selected.currency}`}
          selected={selected}
          onSettled={(message) => { setSuccess(message); void queueQuery.refetch(); }}
        />
      ) : selectedKey && queueQuery.isSuccess ? (
        <Banner tone="info" title="Settlement batch unavailable">This batch is no longer in the outstanding queue.</Banner>
      ) : null}
      {success ? <Banner tone="ok" title="Settlement finalized">{success}</Banner> : null}
    </Card>
  );
}

function OriginatorSettlementForm({ selected, onSettled }: {
  selected: OriginatorSettlementQueueRow; onSettled: (message: string) => void;
}) {
  const businessDate = useAdminBusinessDate();
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [collectionAccount, setCollectionAccount] = useState(defaultCollectionAccount);
  const [bankReference, setBankReference] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const mutation = useOriginatorClaimsAdminSettlementsCreate({
    mutation: {
      onSuccess: (response) => onSettled(`Settled ${response.currency} ${formatMoneyMinor(response.amount_minor, response.currency)} to ${selected.originator_name}.`)
    }
  });

  function settle() {
    const data: OriginatorSettlementRequest = withIdempotencyKey("originator-settlement", {
      originator_id: selected.originator_id,
      currency: selected.currency,
      purchase_ids: selected.purchase_ids,
      repayment_ids: selected.repayment_ids,
      booking_date: bookingDate,
      value_date: valueDate,
      collection_account_identifier: collectionAccount,
      bank_reference: bankReference,
      payment_reference: paymentReference,
      evidence_reference: evidenceReference,
      notes
    });
    if (isFixturePreview) {
      setPreview("The selected originator purchase and servicing payables would be settled as one bank batch.");
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <div className="admin-form-panel" style={{ marginTop: 16 }}>
      <div className="admin-context-bar"><strong>{selected.originator_name}</strong><span>{selected.currency}</span><Money amountMinor={selected.amount_minor} currency={selected.currency} /><span>Due {formatDateTime(selected.settlement_due_at)}</span></div>
      {selected.annex_missing_loan_ids?.length ? (
        <Banner tone="warn" title="Claim Purchase Annex not confirmed">
          {/* Register 04.19: no payout to the Loan Originator before the confirmation. */}
          {selected.annex_missing_loan_ids.length} loan(s) in this batch have no confirmation &quot;Claim Purchase Annex signed, formalities done&quot;. Record it in the loan&apos;s Manage view (reference and date) before you pay the Loan Originator; the settlement is refused until then.
        </Banner>
      ) : null}
      <FieldGrid>
        <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
        <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
        <TextInput label="Collection account" onChange={setCollectionAccount} required value={collectionAccount} />
        <TextInput label="Bank reference" onChange={setBankReference} value={bankReference} />
        <TextInput label="Payment reference" onChange={setPaymentReference} value={paymentReference} />
        <TextInput label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} />
      </FieldGrid>
      <TextAreaInput label="Settlement notes" onChange={setNotes} value={notes} />
      <Button disabled={mutation.isPending} onClick={settle} variant="primary">{mutation.isPending ? "Settling..." : "Finalize originator batch settlement"}</Button>
      {mutation.error ? <Banner tone="bad" title="Settlement failed">{errorMessage(mutation.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action">{preview}</Banner> : null}
    </div>
  );
}

type DepositMovement = Pick<
  LenderDepositDeclareRequest,
  "investor_user_id" | "amount_minor" | "currency" | "value_date" | "collection_account_identifier" | "payer_account_identifier"
>;

// Same bank-movement key the ledger uses for duplicate detection.
function depositMovementKey(movement: DepositMovement) {
  return [
    movement.investor_user_id,
    movement.amount_minor,
    movement.currency.trim().toUpperCase(),
    movement.value_date,
    // Same comparison as the ledger: letters and digits only ("Garanta CHF" = "Garanta_CHF").
    (movement.collection_account_identifier ?? "").replace(/[^0-9a-z]/gi, "").toUpperCase(),
    movement.payer_account_identifier.replace(/\s/g, "").toUpperCase()
  ].join("|");
}

function duplicateDepositConflict(error: unknown): boolean {
  if (!(error instanceof ApiClientError) || error.status !== 409) return false;
  const payload = error.payload as { code?: unknown } | null | undefined;
  return payload?.code === "duplicate_lender_deposit";
}

function duplicateBorrowerPaymentConflict(error: unknown): boolean {
  if (!(error instanceof ApiClientError) || error.status !== 409) return false;
  const payload = error.payload as { code?: unknown } | null | undefined;
  return payload?.code === "duplicate_borrower_payment";
}

type BorrowerPaymentMovement = {
  loan_id: string;
  amount_minor: number;
  value_date: string;
  payer_account_identifier?: string;
  bank_reference?: string;
};

// The bank-movement key the server uses to find a repeated borrower payment.
function borrowerPaymentMovementKey(movement: BorrowerPaymentMovement) {
  return [
    movement.loan_id,
    movement.amount_minor,
    movement.value_date,
    (movement.payer_account_identifier ?? "").replace(/\s/g, "").toUpperCase(),
    (movement.bank_reference ?? "").trim().toUpperCase()
  ].join("|");
}

function DuplicatePaymentWarning({
  error,
  checked,
  onChange
}: {
  error: unknown;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <Banner tone="warn" title="Possible duplicate payment">
      {errorMessage(error)}
      <label className="check-row" style={{ marginTop: 10 }}>
        <input checked={checked} onChange={(event) => onChange(event.target.checked)} type="checkbox" />
        The borrower sent a second, separate payment with these details. Record it again.
      </label>
    </Banner>
  );
}

export function DepositForm() {
  const businessDate = useAdminBusinessDate();
  const [investorUserId, setInvestorUserId] = useState(adminFormDefaults.investorUserId);
  const [investorQuery, setInvestorQuery] = useState(adminFormDefaults.investorUserId);
  // No pre-filled amount on live data: an untouched default could be booked by mistake.
  const [amountMinor, setAmountMinor] = useState(isFixturePreview ? "2500000" : "");
  const [currency, setCurrency] = useState("CHF");
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [collectionAccount, setCollectionAccount] = useState(defaultCollectionAccount);
  const [payerName, setPayerName] = useState("");
  const [sourceIban, setSourceIban] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  // Audit S3-1 (U33-DEC-05): a deposit never verifies its paying account. After the deposit the
  // form offers the one verification action, with both checks and the evidence.
  const [verifyInvestorId, setVerifyInvestorId] = useState<string | null>(null);
  const [duplicateMovementKey, setDuplicateMovementKey] = useState<string | null>(null);
  const [confirmRepeat, setConfirmRepeat] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LedgerAdminLenderDepositsCreate({
    mutation: {
      onSuccess: (result, variables) => {
        setDuplicateMovementKey(null);
        setConfirmRepeat(false);
        const alreadyVerified = Boolean(result.payout_instruction);
        setVerifyInvestorId(alreadyVerified ? null : variables.data.investor_user_id);
        setSuccess(
          alreadyVerified
            ? "Deposit was ledgered. Its source IBAN is already a verified bank account of the investor."
            : "Deposit was ledgered. Its source IBAN is not a return account yet: verify it below, with both checks and the evidence."
        );
      },
      onError: (error, variables) => {
        setConfirmRepeat(false);
        setDuplicateMovementKey(duplicateDepositConflict(error) ? depositMovementKey(variables.data) : null);
      }
    }
  });
  // The repeat confirmation applies only to the exact movement the ledger rejected.
  const duplicatePending =
    duplicateMovementKey !== null &&
    duplicateMovementKey ===
      depositMovementKey({
        investor_user_id: investorUserId,
        amount_minor: intValue(amountMinor),
        currency,
        value_date: valueDate,
        collection_account_identifier: collectionAccount,
        payer_account_identifier: sourceIban
      });

  function updateInvestorQuery(value: string) {
    setInvestorQuery(compactInvestorReference(value) || value);
  }

  function updatePaymentReference(value: string) {
    setPaymentReference(value);
    const compactReference = compactInvestorReference(value);
    if (compactReference && !investorUserId) setInvestorQuery(compactReference);
  }

  function updatePayerName(value: string) {
    setPayerName(value);
    if (!investorUserId && !investorQuery && value.trim().length >= 3) setInvestorQuery(value);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: LenderDepositDeclareRequest = withIdempotencyKey("deposit", {
      investor_user_id: investorUserId,
      amount_minor: intValue(amountMinor),
      currency,
      booking_date: bookingDate,
      value_date: valueDate,
      collection_account_identifier: collectionAccount,
      payer_name: payerName || undefined,
      payer_account_identifier: sourceIban,
      payment_reference: paymentReference || undefined,
      confirm_repeat_deposit: duplicatePending && confirmRepeat ? true : undefined
    });
    if (isFixturePreview) {
      setPreview(`${currency} ${formatMoneyMinor(data.amount_minor, currency)} deposit would be credited to ${investorUserId}.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <Card padded>
      <h2>Lender deposit</h2>
      <p>Declare only a transfer you have matched to the investor. Unidentified or unclear transfers stay out of the investor's balance until you have checked them by hand. A deposit does not make its source IBAN a return account: after the deposit, verify the account from the deposit (holder compared with the name from the identity check, no collecting account, evidence).</p>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <InvestorLookupInput
            hint="Paste the bank-statement reference first when available. If omitted, search by payer first name/surname or email."
            label="Investor from bank reference"
            onChange={setInvestorUserId}
            onQueryChange={updateInvestorQuery}
            query={investorQuery}
            required
            value={investorUserId}
          />
          <MoneyMinorInput currency={currency} label="Amount minor units" onChange={setAmountMinor} required value={amountMinor} />
          <TextInput label="Currency" onChange={setCurrency} required value={currency} />
          <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
          <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
          <CollectionAccountSelect currency={currency} onChange={setCollectionAccount} value={collectionAccount} />
        </FieldGrid>
        <FieldGrid>
          <TextInput label="Payer name" onChange={updatePayerName} value={payerName} />
          <TextInput
            hint="Required. Spaces are accepted; the server validates the country length and ISO 13616 checksum."
            label="Source IBAN"
            onChange={setSourceIban}
            required
            value={sourceIban}
          />
          <TextInput label="Payment reference" onChange={updatePaymentReference} value={paymentReference} />
        </FieldGrid>
        {duplicatePending ? (
          <Banner tone="warn" title="Possible duplicate deposit">
            {errorMessage(mutation.error)}
            <label className="check-row" style={{ marginTop: 10 }}>
              <input checked={confirmRepeat} onChange={(event) => setConfirmRepeat(event.target.checked)} type="checkbox" />
              The investor sent a second, separate transfer with these details. Credit it again.
            </label>
          </Banner>
        ) : null}
        <ActionFooter
          mutation={{ isPending: mutation.isPending, error: duplicatePending ? null : mutation.error }}
          previewMessage={preview}
          successMessage={success}
          submitLabel={duplicatePending && confirmRepeat ? "Declare repeat deposit" : "Declare deposit"}
        />
      </form>
      {verifyInvestorId ? <DepositAccountVerificationCard investorUserId={verifyInvestorId} key={verifyInvestorId} /> : null}
    </Card>
  );
}

function BalanceSummaryLookup() {
  const [investorUserId, setInvestorUserId] = useState(adminFormDefaults.investorUserId);
  const [investorQuery, setInvestorQuery] = useState(adminFormDefaults.investorUserId);
  const [currency, setCurrency] = useState("CHF");
  const [submitted, setSubmitted] = useState(false);
  const query = useInvestorBalanceSummaryData({ investor_user_id: investorUserId, currency }, submitted && Boolean(investorUserId && currency));
  const summary = query.data;

  return (
    <Card padded>
      <h2>Investor balance lookup</h2>
      <p>Read the ledger-derived balance buckets used for ageing and withdrawal controls.</p>
      <form className="admin-action-form" onSubmit={(event) => { event.preventDefault(); setSubmitted(true); refetchLive(query.refetch); }}>
        <FieldGrid>
          <InvestorLookupInput
            label="Investor"
            onChange={setInvestorUserId}
            onQueryChange={setInvestorQuery}
            query={investorQuery}
            required
            value={investorUserId}
          />
          <TextInput label="Currency" onChange={setCurrency} required value={currency} />
        </FieldGrid>
        <Button type="submit" variant="primary">Load balance summary</Button>
      </form>
      {query.error ? <Banner tone="bad" title="Lookup failed">{errorMessage(query.error)}</Banner> : null}
      {summary ? (
        <div className="admin-mini-grid">
          <StatLike label="Available" value={<Money amountMinor={summary.total_available_minor} currency={summary.currency} />} />
          <StatLike label="Investable" value={<Money amountMinor={summary.investable_minor} currency={summary.currency} />} />
          <StatLike label="Withdraw-only" value={<Money amountMinor={summary.withdraw_only_minor} currency={summary.currency} />} />
          <StatLike label="Overdue" value={<Money amountMinor={summary.overdue_minor} currency={summary.currency} />} />
        </div>
      ) : null}
    </Card>
  );
}

function BalanceAgeingScanForm() {
  const [asOf, setAsOf] = useState("");
  const [currency, setCurrency] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LedgerAdminBalanceAgeingScansCreate({
    mutation: { onSuccess: (response) => setSuccess(`Scan completed with ${response.reminders_due.length} reminders and ${response.forced_withdrawal_requests.length} forced withdrawals.`) }
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: BalanceAgeingScanRequest = {
      as_of: asOf || undefined,
      currency: currency || undefined,
      dry_run: dryRun
    };
    if (isFixturePreview) {
      setPreview(`${dryRun ? "Dry-run" : "Live"} ageing scan would run for ${currency || "all currencies"}.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <Card padded>
      <h2>Balance ageing scan</h2>
      <p>Find notices before the return date, automatic returns from day 57 and the 60-day holding limit.</p>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <TextInput label="As of timestamp" onChange={setAsOf} type="datetime-local" value={asOf} />
          <TextInput label="Currency filter" onChange={setCurrency} placeholder="Optional" value={currency} />
        </FieldGrid>
        <label className="check-row">
          <input checked={dryRun} onChange={(event) => setDryRun(event.target.checked)} type="checkbox" />
          Dry run only.
        </label>
        <ActionFooter mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Run ageing scan" />
      </form>
    </Card>
  );
}

function ReconciliationSnapshotForm() {
  const businessDate = useAdminBusinessDate();
  const [currency, setCurrency] = useState("CHF");
  const [asOfDate, setAsOfDate] = useState(businessDate);
  const [bankBalance, setBankBalance] = useState(isFixturePreview ? "100000000" : "");
  const [pendingException, setPendingException] = useState("0");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LedgerAdminReconciliationSnapshotsCreate({
    mutation: { onSuccess: (response) => setSuccess(`Snapshot created. Difference: ${formatMoneyMinor(response.reconciliation_difference_minor, response.currency)} ${response.currency}.`) }
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: ReconciliationSnapshotCreateRequest = {
      currency,
      as_of_date: asOfDate,
      bank_stated_balance_minor: intValue(bankBalance),
      pending_exception_balance_minor: intValue(pendingException),
      notes
    };
    if (isFixturePreview) {
      setPreview(`${currency} reconciliation snapshot would compare bank balance ${formatMoneyMinor(data.bank_stated_balance_minor, currency)}.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <Card padded>
      <h2>Reconciliation snapshot</h2>
      <p>Compare bank-stated balances with ledger-derived investor liability, Garanta revenue and pending accounts.</p>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <TextInput label="Currency" onChange={setCurrency} required value={currency} />
          <TextInput label="As-of date" onChange={setAsOfDate} required type="date" value={asOfDate} />
          <MoneyMinorInput currency={currency} label="Bank stated balance minor" onChange={setBankBalance} required value={bankBalance} />
          <MoneyMinorInput currency={currency} label="Pending exceptions minor" onChange={setPendingException} value={pendingException} />
        </FieldGrid>
        <TextAreaInput label="Notes" onChange={setNotes} value={notes} />
        <ActionFooter mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Create snapshot" />
      </form>
    </Card>
  );
}

function WithdrawalOpsForm({
  initialWithdrawalId = "",
  onSelected,
  onCompleted
}: {
  initialWithdrawalId?: string;
  onSelected: (id: string) => void;
  onCompleted?: (withdrawalId: string) => void;
}) {
  return (
    <Card id="admin-withdrawal-execution" padded>
      <h2>Withdrawal execution</h2>
      <p>Finalize executed withdrawals or cancel requested withdrawals before bank execution.</p>
      <WithdrawalExecutionForm initialWithdrawalId={initialWithdrawalId} onCompleted={onCompleted} onSelected={onSelected} />
    </Card>
  );
}

const withdrawalHistoryPageSize = 25;

/** Finalized and cancelled withdrawals: they leave the live queue but stay visible here. */
function WithdrawalHistoryCard() {
  const [status, setStatus] = useAdminParam("history_status");
  const [currency, setCurrency] = useAdminParam("history_currency");
  const [kind, setKind] = useAdminParam("history_kind");
  const [search, setSearch] = useAdminParam("history_q");
  const [pageParam, setPageParam] = useAdminParam("history_page");
  const page = Math.max(0, intValue(pageParam, 1) - 1);
  const debouncedSearch = useDebouncedValue(search);
  const historyQuery = useAdminWithdrawalHistoryData({
    status: (status || undefined) as "finalized" | "cancelled" | undefined,
    currency: currency || undefined,
    is_forced: kind === "forced" ? true : kind === "requested" ? false : undefined,
    q: debouncedSearch || undefined,
    limit: withdrawalHistoryPageSize,
    offset: page * withdrawalHistoryPageSize
  });
  const rows = historyQuery.data?.results ?? [];
  const total = historyQuery.data?.count ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / withdrawalHistoryPageSize));

  function setFilter(update: (value: string) => void) {
    return (value: string) => {
      update(value);
      setPageParam("");
    };
  }

  function goToPage(nextPage: number) {
    setPageParam(nextPage > 0 ? String(nextPage + 1) : "");
  }

  return (
    <Card padded>
      <EntityTableHeader
        action={<Button icon="refresh" onClick={() => refetchLive(historyQuery.refetch)} size="sm">Refresh</Button>}
        description="Finalized and cancelled investor withdrawals, newest first. Requested withdrawals stay in the pending list above."
        filters={
          <>
            <select aria-label="Filter withdrawal history by status" onChange={(event) => setFilter(setStatus)(event.target.value)} value={status}>
              <option value="">Finalized and cancelled</option>
              <option value="finalized">Finalized</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <select aria-label="Filter withdrawal history by currency" onChange={(event) => setFilter(setCurrency)(event.target.value)} value={currency}>
              <option value="">All currencies</option>
              <option value="CHF">CHF</option>
              <option value="EUR">EUR</option>
            </select>
            <select aria-label="Filter withdrawal history by type" onChange={(event) => setFilter(setKind)(event.target.value)} value={kind}>
              <option value="">All withdrawals</option>
              <option value="forced">Forced returns</option>
              <option value="requested">Investor requests</option>
            </select>
          </>
        }
        onSearch={setFilter(setSearch)}
        search={search}
        searchPlaceholder="Investor, reference, IBAN, withdrawal ID"
        title="Withdrawals history"
      />
      {historyQuery.error ? <Banner tone="bad" title="Could not load withdrawal history">{errorMessage(historyQuery.error)}</Banner> : null}
      {rows.length ? (
        <>
          <div className="table-wrap admin-table-wrap">
            <table aria-label="Withdrawals history" className="admin-table">
              <thead>
                <tr>
                  <th>Closed</th>
                  <th>Investor</th>
                  <th>Status</th>
                  <th>Amount</th>
                  <th>Payout IBAN</th>
                  <th>Requested</th>
                  <th>Bank reference / reason</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td className="mono">{row.closed_at ? formatDateTime(row.closed_at) : "-"}</td>
                    <td>
                      <div className="col gap-4">
                        <strong>{row.investor_name || row.investor_email || row.investor_user_id}</strong>
                        <span className="mono muted">{row.investor_reference || row.investor_email || "-"}</span>
                      </div>
                    </td>
                    <td>
                      <div className="row gap-4 wrap">
                        <Chip status={row.status} tone={row.status === "finalized" ? "ok" : "neutral"}>{labelize(row.status)}</Chip>
                        {row.is_forced ? <Chip dot={false} tone="warn">Forced return</Chip> : null}
                      </div>
                    </td>
                    <td><Money amountMinor={row.amount_minor} currency={row.currency} /></td>
                    <td>
                      <div className="col gap-4">
                        <span>{row.destination_account_name || "-"}</span>
                        <span className="mono muted">{row.destination_iban}</span>
                      </div>
                    </td>
                    <td className="mono">{formatDateTime(row.requested_at)}</td>
                    <td>
                      <div className="col gap-4">
                        <span>{row.status === "cancelled" ? row.cancellation_reason || "-" : row.bank_reference || "-"}</span>
                        <span className="mono muted">{row.id}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="admin-pager">
            <span className="muted">
              Showing {page * withdrawalHistoryPageSize + 1}&ndash;{Math.min(total, (page + 1) * withdrawalHistoryPageSize)} of {total}
            </span>
            <div className="row gap-8">
              <Button disabled={page === 0} onClick={() => goToPage(page - 1)} size="sm">Previous</Button>
              <span className="muted">Page {page + 1} of {pageCount}</span>
              <Button disabled={page >= pageCount - 1} onClick={() => goToPage(page + 1)} size="sm">Next</Button>
            </div>
          </div>
        </>
      ) : (
        <Empty icon="clock" title={status || currency || kind || search ? "No withdrawals match these filters" : "No closed withdrawals yet"}>
          Finalized and cancelled withdrawals appear here.
        </Empty>
      )}
    </Card>
  );
}

type WithdrawalExecutionProps = {
  initialWithdrawalId?: string;
  allowLookup?: boolean;
  onSelected?: (id: string) => void;
  onCompleted?: (withdrawalId: string) => void;
};

export function WithdrawalExecutionForm({ initialWithdrawalId = "", allowLookup = true, onSelected, onCompleted }: WithdrawalExecutionProps) {
  const [receipt, setReceipt] = useState<{ id: string; message: string } | null>(null);
  return <WithdrawalExecutionFields
    key={initialWithdrawalId}
    initialWithdrawalId={initialWithdrawalId}
    allowLookup={allowLookup}
    onSelected={onSelected}
    success={!initialWithdrawalId || initialWithdrawalId === receipt?.id ? receipt?.message : undefined}
    onEdit={() => setReceipt(null)}
    onDone={(id, message) => { setReceipt({ id, message }); onCompleted?.(id); }}
  />;
}

function WithdrawalExecutionFields({ initialWithdrawalId, allowLookup, onSelected, success, onEdit, onDone }: {
  initialWithdrawalId: string;
  allowLookup: boolean;
  onSelected?: (id: string) => void;
  success?: string;
  onEdit: () => void;
  onDone: (id: string, message: string) => void;
}) {
  const businessDate = useAdminBusinessDate();
  const defaultWithdrawalId = initialWithdrawalId || (isFixturePreview ? adminFormDefaults.withdrawalId : "");
  const [withdrawalId, setWithdrawalId] = useState(defaultWithdrawalId);
  const [withdrawalQuery, setWithdrawalQuery] = useState(defaultWithdrawalId);
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  // Blank: the ledger uses the configured collection account of the withdrawal currency.
  const [collectionAccount, setCollectionAccount] = useState("");
  const [bankReference, setBankReference] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const submitting = useRef(false);
  function clearBankDetails() {
    setBookingDate(businessDate);
    setValueDate(businessDate);
    setCollectionAccount("");
    setBankReference("");
    setPaymentReference("");
    setEvidenceReference("");
    setReason("");
    setPreview(null);
  }
  function completed(doneId: string, message: string) {
    setWithdrawalId("");
    setWithdrawalQuery("");
    clearBankDetails();
    onDone(doneId, `${message} Withdrawal ${doneId}.`);
  }
  const finalize = useV1LedgerAdminWithdrawalRequestsFinalizeCreate({
    mutation: { onSuccess: (_result, variables) => completed(variables.withdrawalRequestId, "Withdrawal was finalized after bank execution."), onSettled: () => { submitting.current = false; } }
  });
  const cancel = useV1LedgerAdminWithdrawalRequestsCancelCreate({
    mutation: { onSuccess: (_result, variables) => completed(variables.withdrawalRequestId, "Withdrawal was cancelled and its reserved balance was released."), onSettled: () => { submitting.current = false; } }
  });

  const lookup = useAdminWithdrawalLookupData({ q: withdrawalId, limit: 5 }, Boolean(withdrawalId));
  const status = payloadString(lookup.data?.find((option) => option.id === withdrawalId), "status");
  const closed = Boolean(status) && status !== "requested";
  const pending = finalize.isPending || cancel.isPending;
  const canAct = Boolean(withdrawalId) && !pending && (isFixturePreview || (!lookup.isFetching && !lookup.error && status === "requested"));
  function selectWithdrawal(id: string) {
    if (submitting.current || withdrawalId === id) return;
    clearBankDetails();
    finalize.reset();
    cancel.reset();
    onEdit();
    setWithdrawalId(id);
  }

  function finalizeSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canAct || submitting.current || !bankReference.trim() || !evidenceReference.trim()) return;
    const data: InvestorWithdrawalFinalizeRequest = withIdempotencyKey("withdrawal-finalize", {
      booking_date: bookingDate,
      value_date: valueDate,
      collection_account_identifier: collectionAccount.trim() || undefined,
      bank_reference: bankReference.trim() || undefined,
      payment_reference: paymentReference.trim() || undefined,
      evidence_reference: evidenceReference.trim() || undefined,
      admin_notes: reason
    }, { withdrawalRequestId: withdrawalId });
    if (isFixturePreview) {
      setPreview(`Withdrawal ${withdrawalId} would be finalized after bank execution.`);
      return;
    }
    submitting.current = true;
    finalize.mutate({ withdrawalRequestId: withdrawalId, data });
  }

  function cancelSubmit() {
    if (!canAct || submitting.current) return;
    const data: InvestorWithdrawalCancelRequest = withIdempotencyKey("withdrawal-cancel", {
      reason: reason || "Cancelled by admin before bank execution."
    }, { withdrawalRequestId: withdrawalId });
    if (isFixturePreview) {
      setPreview(`Withdrawal ${withdrawalId} would be cancelled and funds released.`);
      return;
    }
    submitting.current = true;
    cancel.mutate({ withdrawalRequestId: withdrawalId, data });
  }

  return (
      <form className="admin-action-form" onSubmit={finalizeSubmit}>
        <FieldGrid>
          {allowLookup ? (
            <WithdrawalLookupInput
              onChange={selectWithdrawal}
              onQueryChange={(query) => { if (!submitting.current) setWithdrawalQuery(query); }}
              onSelect={(option) => { if (!submitting.current) onSelected?.(option.id); }}
              query={closed ? "" : withdrawalQuery}
              required
              value={closed ? "" : withdrawalId}
            />
          ) : (
            <Field label="Withdrawal request">
              <input readOnly value={closed ? "" : withdrawalId} />
            </Field>
          )}
          <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
          <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
          <TextInput hint="Required to finalize: the bank's reference of the executed payment." label="Bank reference" onChange={setBankReference} value={bankReference} />
          <TextInput hint="Required to finalize: where the bank confirmation is kept." label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} />
          <TextInput label="Payment reference" onChange={setPaymentReference} value={paymentReference} />
          <TextInput
            hint="Leave empty to use the configured collection account of the withdrawal currency."
            label="Collection account"
            onChange={setCollectionAccount}
            placeholder="Configured account"
            value={collectionAccount}
          />
        </FieldGrid>
        <TextAreaInput label="Admin note / cancel reason" onChange={setReason} value={reason} />
        {finalize.error || cancel.error ? <Banner tone="bad" title="Withdrawal action failed">{errorMessage(finalize.error || cancel.error)}</Banner> : null}
        {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
        {success ? <Banner tone="ok" title="Withdrawal action completed">{success}</Banner> : null}
        {closed && !success ? (
          <Banner tone="info" title="This withdrawal is closed">
            Withdrawal {withdrawalId} is already {labelize(status).toLowerCase()}. {allowLookup ? "Select a requested withdrawal." : "No action is necessary."}
          </Banner>
        ) : null}
        {withdrawalId && !isFixturePreview && !closed && (!status || lookup.error) && !lookup.isFetching ? (
          <Banner tone="warn" title="Withdrawal status not verified">Refresh or select a requested withdrawal. No action was sent.</Banner>
        ) : null}
        <div className="row gap-8 wrap">
          <Button disabled={!canAct || !bankReference.trim() || !evidenceReference.trim()} type="submit" variant="primary">Finalize withdrawal</Button>
          <Button disabled={!canAct} onClick={cancelSubmit} variant="danger">Cancel before execution</Button>
        </div>
      </form>
  );
}

function BorrowerDisbursementForm() {
  const businessDate = useAdminBusinessDate();
  const [loanId, setLoanId] = useState(adminFormDefaults.loanId);
  const [loanQuery, setLoanQuery] = useState(adminFormDefaults.loanId);
  const [borrowerId, setBorrowerId] = useState(adminFormDefaults.borrowerId);
  const [borrowerQuery, setBorrowerQuery] = useState(adminFormDefaults.borrowerName);
  const [amountMinor, setAmountMinor] = useState(isFixturePreview ? "98000000" : "");
  const [feeMinor, setFeeMinor] = useState(isFixturePreview ? "2000000" : "");
  const [overrideNote, setOverrideNote] = useState("");
  const [currency, setCurrency] = useState("CHF");
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [payeeName, setPayeeName] = useState(adminFormDefaults.borrowerName);
  const [payeeAccount, setPayeeAccount] = useState(adminFormDefaults.borrowerPayeeAccount);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LedgerAdminBorrowerDisbursementsCreate({
    mutation: { onSuccess: () => setSuccess("Borrower disbursement payable was cleared against collection cash.") }
  });

  function selectLoanOption(option: AdminLookupResult) {
    const selectedBorrowerId = payloadString(option, "borrower_id");
    const selectedBorrowerName = payloadString(option, "borrower_name");
    if (selectedBorrowerId) setBorrowerId(selectedBorrowerId);
    if (selectedBorrowerName) setBorrowerQuery(selectedBorrowerName);
    const selectedCurrency = payloadString(option, "currency");
    if (selectedCurrency) setCurrency(selectedCurrency);
  }

  function updateLoanId(value: string) {
    setLoanId(value);
    if (!value) {
      setBorrowerId("");
      setBorrowerQuery("");
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: BorrowerDisbursementFinalizeRequest = withIdempotencyKey("borrower-disbursement", {
      loan_id: loanId,
      borrower_id: borrowerId,
      amount_minor: intValue(amountMinor),
      fee_minor: intValue(feeMinor),
      currency,
      booking_date: bookingDate,
      value_date: valueDate,
      collection_account_identifier: defaultCollectionAccount,
      payee_name: payeeName,
      payee_account_identifier: payeeAccount,
      override_note: overrideNote.trim() || undefined
    });
    if (isFixturePreview) {
      setPreview(`Borrower disbursement ${formatMoneyMinor(data.amount_minor, currency)} ${currency} would be finalized for ${loanId}.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <Card padded>
      <h2>Borrower disbursement</h2>
      <p>Record external payout of an accepted funded loan to the borrower.</p>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <LoanLookupInput
            onChange={updateLoanId}
            onQueryChange={setLoanQuery}
            onSelect={selectLoanOption}
            query={loanQuery}
            required
            value={loanId}
          />
          {loanId ? (
            <Field hint={borrowerId ? `Derived borrower ID: ${borrowerId}` : "The selected loan did not expose a borrower."} label="Borrower">
              <input readOnly required value={borrowerQuery || borrowerId} />
            </Field>
          ) : (
            <BorrowerLookupInput
              onChange={setBorrowerId}
              onQueryChange={setBorrowerQuery}
              query={borrowerQuery}
              required
              value={borrowerId}
            />
          )}
          <MoneyMinorInput currency={currency} label="Amount minor units" onChange={setAmountMinor} required value={amountMinor} />
          <MoneyMinorInput currency={currency} label="BANXUM fee minor units" onChange={setFeeMinor} required value={feeMinor} />
          <TextInput label="Currency" onChange={setCurrency} required value={currency} />
          <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
          <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
          <TextInput label="Payee name" onChange={setPayeeName} required value={payeeName} />
          <TextInput label="Payee account" onChange={setPayeeAccount} required value={payeeAccount} />
        </FieldGrid>
        <TextAreaInput
          hint="Contract defaults: fee = principal x success-fee bps, amount = principal - fee. A note is required when amounts differ from those defaults. Prefer Loans -> Manage -> Borrower disbursement for pre-filled defaults."
          label="Override note"
          onChange={setOverrideNote}
          value={overrideNote}
        />
        <ActionFooter mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Finalize disbursement" />
      </form>
    </Card>
  );
}

export function FxAdminOps() {
  const businessDate = useAdminBusinessDate();
  const [startDate, setStartDate] = useState(businessDate);
  const [endDate, setEndDate] = useState(businessDate);
  const [loadReports, setLoadReports] = useState(false);
  const deltaQuery = useFxDeltaReportData({ start_date: startDate, end_date: endDate }, loadReports);
  const realizedQuery = useFxRealizedSettlementReportData({ start_date: startDate, end_date: endDate }, loadReports);
  const [soldCurrency, setSoldCurrency] = useState("CHF");
  const [boughtCurrency, setBoughtCurrency] = useState("EUR");
  const [soldAmount, setSoldAmount] = useState(isFixturePreview ? "44000000" : "");
  const [boughtAmount, setBoughtAmount] = useState(isFixturePreview ? "46190000" : "");
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [bankReference, setBankReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const accountsQuery = useCollectionAccountsData();
  const soldAccount = collectionAccountFor(accountsQuery.data, soldCurrency);
  const boughtAccount = collectionAccountFor(accountsQuery.data, boughtCurrency);
  const settlementMutation = useV1FxAdminExternalSettlementsCreate({
    mutation: {
      onSuccess: () => {
        setSuccess("FX external settlement was declared and linked to internal exchanges.");
        if (loadReports) {
          refetchLive(deltaQuery.refetch);
          refetchLive(realizedQuery.refetch);
        }
      }
    }
  });

  function declareSettlement(event: FormEvent) {
    event.preventDefault();
    // No collection account is sent: each side uses the configured account of its currency.
    const data: FxExternalSettlementDeclareRequest = withIdempotencyKey("fx-settlement", {
      sold_currency: soldCurrency,
      bought_currency: boughtCurrency,
      sold_amount_minor: intValue(soldAmount),
      bought_amount_minor: intValue(boughtAmount),
      start_date: startDate,
      end_date: endDate,
      booking_date: bookingDate,
      value_date: valueDate,
      bank_reference: bankReference.trim() || undefined,
      evidence_reference: evidenceReference.trim() || undefined,
      notes: notes.trim() || "Declared from admin finance ops screen."
    });
    if (isFixturePreview) {
      setPreview(`${soldCurrency}/${boughtCurrency} settlement would declare sold ${formatMoneyMinor(data.sold_amount_minor, soldCurrency)} and bought ${formatMoneyMinor(data.bought_amount_minor, boughtCurrency)}.`);
      return;
    }
    settlementMutation.mutate({ data });
  }

  return (
    <Card padded className="admin-wide-card">
      <h2>FX settlement</h2>
      <p>Query platform FX deltas, compare realized bank execution and declare the external settlement.</p>
      <form className="admin-action-form" onSubmit={declareSettlement}>
        <FieldGrid>
          <TextInput label="Start date" onChange={setStartDate} required type="date" value={startDate} />
          <TextInput label="End date" onChange={setEndDate} required type="date" value={endDate} />
          <TextInput label="Sold currency" onChange={setSoldCurrency} required value={soldCurrency} />
          <TextInput label="Bought currency" onChange={setBoughtCurrency} required value={boughtCurrency} />
          <MoneyMinorInput currency={soldCurrency} label="Sold amount minor" onChange={setSoldAmount} required value={soldAmount} />
          <MoneyMinorInput currency={boughtCurrency} label="Bought amount minor" onChange={setBoughtAmount} required value={boughtAmount} />
          <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
          <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
          <TextInput label="Bank reference" onChange={setBankReference} value={bankReference} />
          <TextInput hint="Where the bank confirmation is kept." label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} />
        </FieldGrid>
        <p className="muted" data-testid="fx-settlement-accounts">
          Collection accounts: sold {soldCurrency} from {soldAccount?.collection_account_identifier || "the configured account"}, bought {boughtCurrency} into {boughtAccount?.collection_account_identifier || "the configured account"}.
        </p>
        <TextAreaInput label="Settlement notes" onChange={setNotes} value={notes} />
        <div className="row gap-8 wrap">
          <Button onClick={() => { setLoadReports(true); refetchLive(deltaQuery.refetch); refetchLive(realizedQuery.refetch); }} type="button">
            Load reports
          </Button>
          <Button disabled={settlementMutation.isPending} type="submit" variant="primary">
            Declare settlement
          </Button>
        </div>
        {settlementMutation.error ? <Banner tone="bad" title="FX settlement failed">{errorMessage(settlementMutation.error)}</Banner> : null}
        {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
        {success ? <Banner tone="ok" title="Settlement submitted">{success}</Banner> : null}
      </form>
      <div className="admin-result-grid">
        <div>
          <h3>Internal delta</h3>
          {deltaQuery.data ? (
            <FxCurrencyTable
              caption={`${deltaQuery.data.exchange_count} unsettled exchange(s)`}
              columns={[
                ["Sold by investors", deltaQuery.data.source_sold_by_currency_minor],
                ["Gross bought", deltaQuery.data.gross_target_bought_by_currency_minor],
                ["Credited", deltaQuery.data.target_credited_by_currency_minor],
                ["Fees", deltaQuery.data.fees_by_currency_minor],
                ["Net to settle", deltaQuery.data.net_external_settlement_by_currency_minor]
              ]}
            />
          ) : <p className="muted">Load reports to view internal FX deltas.</p>}
        </div>
        <div>
          <h3>Realized settlement</h3>
          {realizedQuery.data ? (
            <FxCurrencyTable
              caption={`${realizedQuery.data.settlement_count} settlement(s)`}
              columns={[
                ["Expected sold", realizedQuery.data.expected_sold_by_currency_minor],
                ["Actual sold", realizedQuery.data.actual_sold_by_currency_minor],
                ["Expected bought", realizedQuery.data.expected_bought_by_currency_minor],
                ["Actual bought", realizedQuery.data.actual_bought_by_currency_minor],
                ["Residual", realizedQuery.data.residual_by_currency_minor]
              ]}
            />
          ) : <p className="muted">Load reports to view realized settlement residuals.</p>}
        </div>
      </div>
    </Card>
  );
}

function fxAmountsByCurrency(value: unknown): Record<string, number> {
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  return Object.fromEntries(
    Object.entries(value as Record<string, unknown>).filter((entry): entry is [string, number] => typeof entry[1] === "number")
  );
}

/** FX report amounts as a small table: one row per measure, one column per currency. */
function FxCurrencyTable({ caption, columns }: { caption: string; columns: Array<[string, unknown]> }) {
  const parsed = columns.map(([label, value]) => [label, fxAmountsByCurrency(value)] as const);
  const currencies = Array.from(new Set(parsed.flatMap(([, amounts]) => Object.keys(amounts)))).sort();
  if (!currencies.length) return <p className="muted">{caption}. No amounts in this period.</p>;
  return (
    <>
      <p className="muted">{caption}</p>
      <div className="table-wrap admin-table-wrap">
        <table aria-label={caption} className="admin-table">
          <thead>
            <tr>
              <th>Amount</th>
              {currencies.map((currency) => <th key={currency}>{currency}</th>)}
            </tr>
          </thead>
          <tbody>
            {parsed.map(([label, amounts]) => (
              <tr key={label}>
                <td>{label}</td>
                {currencies.map((currency) => (
                  <td className="mono" key={currency}>
                    {amounts[currency] === undefined ? "-" : <Money amountMinor={amounts[currency]} currency={currency} />}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** Lines under a loan's status in the admin list: Coming soon, contract days, termination. */
function loanStatusNotes(loan: Loan): string[] {
  const lines: string[] = [];
  if (loan.coming_soon_at && loan.planned_opening_date) {
    const waiting = loan.opening_alert_count === 1 ? "1 investor waits for the email" : `${loan.opening_alert_count} investors wait for the email`;
    lines.push(`Coming soon · opens ${formatDate(loan.planned_opening_date)} · ${waiting}`);
  }
  if (loan.late_threshold_days !== null && loan.default_threshold_days !== null) {
    lines.push(`Contract days: Late from day ${loan.late_threshold_days}, Default from day ${loan.default_threshold_days}`);
  }
  if (loan.contract_terminated_on) lines.push(`Contract terminated ${formatDate(loan.contract_terminated_on)}`);
  return lines;
}

export function LoansPanel() {
  // Filters, the selected rows and the open Manage view live in the URL:
  // /admin/loans/<loanId>/manage/<action>?q=...&status=...&borrower=...
  const [borrowerSearch, setBorrowerSearch] = useAdminParam("borrower_q");
  const [originatorSearch, setOriginatorSearch] = useAdminParam("originator_q");
  const [borrowerKybParam, setBorrowerKybStatus] = useAdminParam("kyb");
  const borrowerKybStatus = (Object.values(BorrowerKybStatusEnum) as string[]).includes(borrowerKybParam)
    ? (borrowerKybParam as BorrowerListKybStatus)
    : "";
  const [loanSearch, setLoanSearch] = useAdminParam("q");
  const [loanStatusParam, setLoanStatus] = useAdminParam("status");
  const loanStatus = (loanStatusParam || "") as LoanListStatus | "";
  const debouncedBorrowerSearch = useDebouncedValue(borrowerSearch);
  const debouncedOriginatorSearch = useDebouncedValue(originatorSearch);
  const debouncedLoanSearch = useDebouncedValue(loanSearch);
  const borrowersQuery = useBorrowersData({
    limit: 100,
    q: debouncedBorrowerSearch || undefined,
    kyb_status: borrowerKybStatus || undefined
  });
  const loansQuery = useLoansData({
    limit: 100,
    q: debouncedLoanSearch || undefined,
    status: loanStatus || undefined
  });
  const originatorsQuery = useOriginatorClaimsAdminOriginatorsList(
    { query: debouncedOriginatorSearch || undefined },
    { query: { enabled: !isFixturePreview, retry: false } }
  );
  const borrowers = useMemo(() => borrowersQuery.data ?? [], [borrowersQuery.data]);
  const loans = useMemo(() => loansQuery.data ?? [], [loansQuery.data]);
  const originators = useMemo(() => originatorsQuery.data ?? [], [originatorsQuery.data]);
  const filteredOriginators = originators;
  const [borrowerParam, setSelectedBorrowerId] = useAdminParam("borrower");
  const [loanParam, setSelectedLoanId] = useAdminParam("loan");
  const selectedBorrowerId = borrowerParam || borrowers[0]?.id || "";
  const selectedLoanId = loanParam || loans[0]?.id || "";
  const [loanSegments, setLoanSegments] = useAdminSegments("loans");
  const managingLoanId = loanSegments[1] === "manage" ? loanSegments[0] ?? "" : "";
  const manageAction = (loanSegments[2] ?? null) as ManageLoanActionId | null;
  // A reloaded Manage link may point at a loan outside the current filters.
  const managedLoanLookup = useAdminLoanData(
    managingLoanId,
    Boolean(managingLoanId) && !loans.some((loan) => loan.id === managingLoanId) && !loansQuery.isFetching
  );
  const managingLoan =
    loans.find((loan) => loan.id === managingLoanId)
    ?? (managedLoanLookup.data?.id === managingLoanId ? managedLoanLookup.data : null);
  const openManage = (loanId: string | null, action: ManageLoanActionId | null = null) =>
    setLoanSegments(loanId ? [loanId, "manage", ...(action ? [action] : [])] : []);
  const refetchManagedLoan = () => {
    refetchLive(loansQuery.refetch);
    if (managingLoanId && !loans.some((loan) => loan.id === managingLoanId)) refetchLive(managedLoanLookup.refetch);
  };
  const [showBorrowerCreate, setShowBorrowerCreate] = useState(false);
  const [showLoanCreate, setShowLoanCreate] = useState(false);
  const [showOriginatorCreate, setShowOriginatorCreate] = useState(false);
  const [showOriginatorLoanCreate, setShowOriginatorLoanCreate] = useState(false);
  const [editingBorrower, setEditingBorrower] = useState<BorrowerEntity | null>(null);
  // QA 2026-12-04: what investors see of a borrower, from the list and from the Edit form.
  const [previewBorrower, setPreviewBorrower] = useState<BorrowerEntity | null>(null);
  const [creditFileBorrower, setCreditFileBorrower] = useState<BorrowerEntity | null>(null);
  const [editingOriginator, setEditingOriginator] = useState<LoanOriginator | null>(null);
  const [editingLoan, setEditingLoan] = useState<Loan | null>(null);
  const selectedDirectLoan =
    loans.find((loan) => loan.id === selectedLoanId && loan.product_type === "direct")
    ?? loans.find((loan) => loan.product_type === "direct");
  const committedByCurrency = useMemo(() => {
    const totals = new Map<string, number>();
    for (const loan of loans) {
      totals.set(loan.currency, (totals.get(loan.currency) ?? 0) + loan.committed_principal_minor);
    }
    return [...totals.entries()];
  }, [loans]);

  return (
    <div className="admin-content">
      <PreviewNotice>Borrower and loan records are dummy setup data. Live actions call the backend entity, loan, marketplace and servicing modules.</PreviewNotice>
      <section className="admin-kpi-grid">
        {/* A failed load shows "-", never a misleading 0. */}
        <StatLike label="Borrowers" value={borrowersQuery.isError && !borrowersQuery.data ? "-" : borrowers.length} sub={borrowersQuery.isError && !borrowersQuery.data ? "Could not load" : `${borrowers.filter((item) => item.can_transact).length} can transact`} />
        <StatLike label="Loan Originators" value={originatorsQuery.isError && !originatorsQuery.data ? "-" : originators.length} sub={originatorsQuery.isError && !originatorsQuery.data ? "Could not load" : `${originators.filter((item) => item.status === "active").length} active`} />
        <StatLike label="Loans" value={loansQuery.isError && !loansQuery.data ? "-" : loans.length} sub={loansQuery.isError && !loansQuery.data ? "Could not load" : `${loans.filter((item) => item.status === "published").length} published`} />
        <StatLike
          label="Committed"
          value={
            loansQuery.isError && !loansQuery.data ? "-" : committedByCurrency.length ? (
              <span className="col gap-4">
                {committedByCurrency.map(([currency, amountMinor]) => (
                  <Money amountMinor={amountMinor} currency={currency} key={currency} />
                ))}
              </span>
            ) : (
              <Money amountMinor={0} currency="CHF" />
            )
          }
          sub="Committed principal across listed loans"
        />
        <StatLike label="Risk items" value={loans.filter((item) => ["late", "defaulted"].includes(item.status)).length} sub="Servicing attention" />
      </section>

      <section className="admin-stack">
        <Card padded>
          <EntityTableHeader
            action={(
              <div className="row gap-8 wrap">
                <Button icon="refresh" onClick={() => refetchLive(originatorsQuery.refetch)} size="sm">Refresh</Button>
                <Button icon="plus" onClick={() => setShowOriginatorCreate(true)} size="sm" variant="primary">Create Loan Originator</Button>
              </div>
            )}
            description="Offline-KYB accounting entities that own and sell final-borrower loan claims. They do not have portal login accounts."
            onSearch={setOriginatorSearch}
            search={originatorSearch}
            searchPlaceholder="Search public or legal name, or registration number"
            title="Loan Originators"
          />
          {originatorsQuery.error ? <Banner tone="bad" title="Could not load Loan Originators">{errorMessage(originatorsQuery.error)}</Banner> : null}
          {filteredOriginators.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table">
                <thead><tr><th>Originator</th><th>Registration</th><th>Jurisdiction</th><th>Status</th><th>Settlement account</th><th>Premium fee share</th><th>Actions</th></tr></thead>
                <tbody>
                  {filteredOriginators.map((originator) => (
                    <tr key={originator.id}>
                      <td><div className="col gap-4"><strong>{originator.public_name}</strong><span className="muted">{originator.legal_name}</span><AdminCopyIdButton id={originator.id} label="Copy Loan Originator ID" /></div></td>
                      <td>{originator.registration_number}</td>
                      <td>{originator.jurisdiction}</td>
                      <td><Chip tone={statusTone(originator.status ?? "inactive")}>{labelize(originator.status)}</Chip></td>
                      <td><div className="col gap-4"><span>{originator.settlement_account_name}</span><span className="mono muted">{originator.settlement_iban}</span></div></td>
                      <td>{formatRateBps(originator.default_premium_fee_bps ?? 5000)}</td>
                      <td><Button onClick={() => setEditingOriginator(originator)} size="sm">Edit</Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="market" title={originators.length ? "No matching Loan Originators" : "No Loan Originators"}>
              {originators.length ? "Adjust the search terms." : "Create and complete offline KYB for an originator before importing a claim loan."}
            </Empty>
          )}
        </Card>
        <Card padded>
          <EntityTableHeader
            action={
              <div className="row gap-8 wrap">
                <Button icon="refresh" onClick={() => refetchLive(borrowersQuery.refetch)} size="sm">Refresh</Button>
                <Button icon="plus" onClick={() => setShowBorrowerCreate(true)} size="sm" variant="primary">Create borrower</Button>
              </div>
            }
            description="Entity data is admin-entered. Borrower portal accounts do not exist."
            filters={
              <select
                aria-label="Filter borrowers by KYB status"
                onChange={(event) => setBorrowerKybStatus(event.target.value as BorrowerListKybStatus | "")}
                value={borrowerKybStatus}
              >
                <option value="">All KYB statuses</option>
                {Object.values(BorrowerKybStatusEnum).map((status) => (
                  <option key={status} value={status}>{labelize(status)}</option>
                ))}
              </select>
            }
            onSearch={setBorrowerSearch}
            search={borrowerSearch}
            searchPlaceholder="Search legal name, registration, classification, address, contact, country, UUID"
            title="Borrowers"
          />
          {borrowersQuery.error ? <Banner tone="bad" title="Could not load borrowers">{errorMessage(borrowersQuery.error)}</Banner> : null}
          {borrowers.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Entity</th>
                    <th>Classification</th>
                    <th>KYB</th>
                    <th>Country</th>
                    <th>Financials</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {borrowers.map((borrower) => (
                    <tr
                      className={selectedBorrowerId === borrower.id ? "admin-selected-row" : ""}
                      key={borrower.id}
                      onClick={() => setSelectedBorrowerId(borrower.id)}
                    >
                      <td><strong>{borrower.legal_name}</strong><span className="mono muted">{borrower.id}</span></td>
                      <td>
                        {borrower.business_classification ? (
                          <div className="col gap-4">
                            <span>{borrower.business_classification}</span>
                            {borrower.business_classification_public ? <Chip tone="ok">Public</Chip> : <Chip tone="neutral">Internal</Chip>}
                          </div>
                        ) : "-"}
                      </td>
                      <td><Chip tone={statusTone(borrower.kyb_status)}>{labelize(borrower.kyb_status)}</Chip></td>
                      <td>{borrower.country || "-"}</td>
                      <td>
                        <div className="col gap-4">
                          <span>Assets <Money amountMinor={borrower.assets_minor} currency={borrower.financials_currency} /></span>
                          <span>Revenue <Money amountMinor={borrower.revenue_last_year_minor} currency={borrower.financials_currency} /></span>
                        </div>
                      </td>
                      <td>
                        <div className="row gap-8 wrap" onClick={(event) => event.stopPropagation()}>
                          <Button onClick={() => setEditingBorrower(borrower)} size="sm">Edit</Button>
                          <Button onClick={() => setCreditFileBorrower(borrower)} size="sm">Credit file</Button>
                          <Button onClick={() => setPreviewBorrower(borrower)} size="sm" variant="ghost">Preview as investor</Button>
                          <UnsupportedRemoveNote label="Borrower" />
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="market" title="No borrowers">
              Create a borrower entity before drafting loans.
            </Empty>
          )}
        </Card>
        <Card padded>
          <EntityTableHeader
            action={
              <div className="row gap-8 wrap">
                <Button icon="refresh" onClick={() => refetchLive(loansQuery.refetch)} size="sm">Refresh</Button>
                <Button icon="plus" onClick={() => setShowLoanCreate(true)} size="sm" variant="primary">Create direct loan</Button>
                <Button icon="plus" onClick={() => setShowOriginatorLoanCreate(true)} size="sm">Import originator claim loan</Button>
              </div>
            }
            description="Direct loans and current Loan Originator claims both use finite funding rounds. Originator subscriptions reserve investor balances at par, then activate automatically when funding closes. The boundary installment belongs entirely to the LO."
            filters={
              <select
                aria-label="Filter loans by status"
                onChange={(event) => setLoanStatus(event.target.value as LoanListStatus | "")}
                value={loanStatus}
              >
                <option value="">All loan statuses</option>
                {["draft", "published", "funded", "active", "late", "defaulted", "repaid", "written_off", "cancelled"].map((status) => (
                  <option key={status} value={status}>{labelize(status)}</option>
                ))}
              </select>
            }
            onSearch={setLoanSearch}
            search={loanSearch}
            searchPlaceholder="Search title, borrower, originator, product, status, UUID"
            title="Loans"
          />
          {loansQuery.error ? <Banner tone="bad" title="Could not load loans">{errorMessage(loansQuery.error)}</Banner> : null}
          {loans.length ? (
            <div className="table-wrap admin-table-wrap">
              <table aria-label="Admin loans" className="admin-table">
                <thead>
                  <tr>
                    <th>Loan / counterparty</th>
                    <th>Product</th>
                    <th>Status</th>
                    <th>Progress</th>
                    <th>Loan interest rate</th>
                    <th>Investor yield</th>
                    <th>LTV</th>
                    <th>Funding / maturity</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {loans.map((loan) => (
                    <tr
                      className={selectedLoanId === loan.id ? "admin-selected-row" : ""}
                      key={loan.id}
                      onClick={() => {
                        setSelectedLoanId(loan.id);
                        setSelectedBorrowerId(loan.borrower_id ?? "");
                      }}
                    >
                      <td>
                        <div className="col gap-4 admin-loan-name-cell">
                          <strong>{loan.title}</strong>
                          <span className="muted">
                            {loan.product_type === "originator_claim"
                              ? `Originator: ${loan.originator_name ?? "-"} · Borrower: ${loan.borrower_name ?? "Anonymized"}`
                              : `Borrower: ${loan.borrower_name ?? "-"}`}
                          </span>
                          <span className="mono muted">{loan.id}</span>
                          {loan.security_overview.length ? (
                            <span className="muted">
                              Securities: {loan.security_overview.map((item) => `${securityTypeLabel(item.security_type)}${item.status === "released" ? " (released)" : ""}`).join(", ")}
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td><Chip tone={loan.product_type === "originator_claim" ? "info" : "neutral"}>{loan.product_type === "originator_claim" ? "Originator claim" : "Direct"}</Chip></td>
                      <td>
                        <div className="col gap-4">
                          <Chip tone={statusTone(loan.opportunity_status ?? loan.status)}>{labelize(loan.opportunity_status ?? loan.status)}</Chip>
                          {loanStatusNotes(loan).map((line) => <span className="muted" key={line}>{line}</span>)}
                        </div>
                      </td>
                      <td><LoanFundingProgress loan={loan} /></td>
                      <td className="admin-loan-rate">{(loan.interest_rate_bps / 100).toFixed(2)}% p.a.</td>
                      <td className="admin-loan-rate">{(loan.yield_bps / 100).toFixed(2)}% p.a.</td>
                      <td>{loan.ltv_bps === null ? "-" : formatRateBps(loan.ltv_bps)}</td>
                      <td>{formatDate(loan.funding_deadline ?? loan.maturity_date)}</td>
                      <td>
                        <div className="row gap-8 wrap" onClick={(event) => event.stopPropagation()}>
                          {loan.product_type === "direct" ? <Button onClick={() => setEditingLoan(loan)} size="sm">Edit</Button> : null}
                          <Button
                            size="sm"
                            variant="primary"
                            onClick={() => {
                              setSelectedLoanId(loan.id);
                              openManage(loan.id);
                            }}
                          >
                            Manage
                          </Button>
                          {loan.status !== "published" ? <UnsupportedRemoveNote label="Loan" /> : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="docs" title="No loans">
              Draft loans will appear here once created.
            </Empty>
          )}
        </Card>
      </section>

      <section className="admin-stack">
        <SecondaryMarketListingsTable />
        <ServicingOpsForm
          defaultLoanId={selectedDirectLoan?.id ?? ""}
          defaultLoanTitle={selectedDirectLoan?.title ?? ""}
        />
      </section>
      {managingLoan ? (
        managingLoan.product_type === "originator_claim" ? (
          <OriginatorLoanManageModal
            loan={managingLoan}
            originators={originators}
            onChanged={refetchManagedLoan}
            onClose={() => openManage(null)}
          />
        ) : (
          <ManageLoanModal
            action={manageAction}
            loan={managingLoan}
            onActionChange={(action) => openManage(managingLoan.id, action)}
            onChanged={refetchManagedLoan}
            onClose={() => openManage(null)}
          />
        )
      ) : null}
      {showOriginatorCreate ? (
        <Modal title="Create Loan Originator" onClose={() => setShowOriginatorCreate(false)} wide>
          <LoanOriginatorForm onSaved={() => { setShowOriginatorCreate(false); refetchLive(originatorsQuery.refetch); }} />
        </Modal>
      ) : null}
      {editingOriginator ? (
        <Modal title={`Edit Loan Originator - ${editingOriginator.public_name}`} onClose={() => setEditingOriginator(null)} wide>
          <LoanOriginatorForm originator={editingOriginator} onSaved={() => { setEditingOriginator(null); refetchLive(originatorsQuery.refetch); }} />
        </Modal>
      ) : null}
      {showOriginatorLoanCreate ? (
        <Modal title="Import originator claim loan" onClose={() => setShowOriginatorLoanCreate(false)} wide>
          <OriginatorLoanCreateForm originators={originators} onCreated={() => { setShowOriginatorLoanCreate(false); refetchLive(loansQuery.refetch); }} />
        </Modal>
      ) : null}
      {showBorrowerCreate ? (
        <Modal title="Create borrower" onClose={() => setShowBorrowerCreate(false)}>
          <BorrowerCreateForm
            onCreated={() => {
              setShowBorrowerCreate(false);
              refetchLive(borrowersQuery.refetch);
            }}
          />
        </Modal>
      ) : null}
      {showLoanCreate ? (
        <Modal title="Create loan draft" onClose={() => setShowLoanCreate(false)}>
          <LoanCreateForm
            defaultBorrowerId={selectedBorrowerId}
            onCreated={() => {
              setShowLoanCreate(false);
              refetchLive(loansQuery.refetch);
            }}
          />
        </Modal>
      ) : null}
      {editingBorrower ? (
        <Modal title={`Edit borrower - ${editingBorrower.legal_name}`} onClose={() => setEditingBorrower(null)}>
          <BorrowerEditForm
            borrower={editingBorrower}
            onPreview={() => setPreviewBorrower(editingBorrower)}
            onSaved={() => {
              setEditingBorrower(null);
              refetchLive(borrowersQuery.refetch);
            }}
          />
        </Modal>
      ) : null}
      {previewBorrower ? <BorrowerInvestorPreviewModal borrower={previewBorrower} onClose={() => setPreviewBorrower(null)} /> : null}
      {creditFileBorrower ? (
        <Modal title={`Credit file - ${creditFileBorrower.legal_name}`} onClose={() => setCreditFileBorrower(null)} wide>
          <BorrowerCreditFileEditor borrower={creditFileBorrower} />
        </Modal>
      ) : null}
      {editingLoan ? (
        <Modal title={`Edit loan - ${editingLoan.title}`} onClose={() => setEditingLoan(null)}>
          <LoanEditForm
            loan={editingLoan}
            onSaved={() => {
              setEditingLoan(null);
              refetchLive(loansQuery.refetch);
            }}
          />
        </Modal>
      ) : null}
    </div>
  );
}

function LoanOriginatorForm({
  originator,
  onSaved
}: {
  originator?: LoanOriginator;
  onSaved?: () => void;
}) {
  const [legalName, setLegalName] = useState(originator?.legal_name ?? "");
  const [publicName, setPublicName] = useState(originator?.public_name ?? "");
  const [registrationNumber, setRegistrationNumber] = useState(originator?.registration_number ?? "");
  const [jurisdiction, setJurisdiction] = useState(originator?.jurisdiction ?? "CH");
  const [registeredAddress, setRegisteredAddress] = useState(originator?.registered_address ?? "");
  const [foundedYear, setFoundedYear] = useState(originator?.founded_year == null ? "" : String(originator.founded_year));
  const [city, setCity] = useState(originator?.city ?? "");
  const [sector, setSector] = useState(originator?.sector ?? "");
  const [about, setAbout] = useState(originator?.about ?? "");
  const [contactInfo, setContactInfo] = useState(originator?.contact_info ?? "");
  const [accountName, setAccountName] = useState(originator?.settlement_account_name ?? "");
  const [iban, setIban] = useState(originator?.settlement_iban ?? "");
  const [bic, setBic] = useState(originator?.settlement_bic ?? "");
  const [kybEvidence, setKybEvidence] = useState(originator?.kyb_evidence_reference ?? "");
  const [kybNotes, setKybNotes] = useState(originator?.kyb_aml_observations ?? "");
  const [riskNotes, setRiskNotes] = useState(originator?.risk_observations ?? "");
  const [story, setStory] = useState<StoryDocument>(emptyStory);
  const [storyReady, setStoryReady] = useState(true);
  const [status, setStatus] = useState<LoanOriginatorCreate["status"]>(originator?.status ?? "inactive");
  const [feeBps, setFeeBps] = useState(String(originator?.default_premium_fee_bps ?? 5000));
  const [preview, setPreview] = useState<string | null>(null);
  const createMutation = useOriginatorClaimsAdminOriginatorsCreate({ mutation: { onSuccess: onSaved } });
  const updateMutation = useOriginatorClaimsAdminOriginatorsUpdate({ mutation: { onSuccess: onSaved } });
  const mutation = originator ? updateMutation : createMutation;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!storyReady) return;
    const data: LoanOriginatorCreate = {
      legal_name: legalName,
      public_name: publicName,
      registration_number: registrationNumber,
      jurisdiction,
      registered_address: registeredAddress,
      founded_year: optionalMinorValue(foundedYear),
      about,
      city,
      sector,
      contact_info: contactInfo,
      settlement_account_name: accountName,
      settlement_iban: iban,
      settlement_bic: bic,
      kyb_evidence_reference: kybEvidence,
      kyb_aml_observations: kybNotes,
      risk_observations: riskNotes,
      status,
      default_premium_fee_bps: intValue(feeBps, 5000),
      investor_story: story
    };
    if (isFixturePreview) {
      setPreview(`${publicName || legalName} would be ${originator ? "updated" : "created"}.`);
      return;
    }
    if (originator) {
      const patchData: PatchedLoanOriginatorUpdate = data;
      updateMutation.mutate({ originatorId: originator.id, data: patchData });
    } else {
      createMutation.mutate({ data });
    }
  }

  return (
    <form className="admin-action-form" onSubmit={submit}>
      <Banner tone="neutral" title="Accounting entity, not a portal user">
        Complete KYB offline and retain the evidence reference. Activating the originator permits its reviewed claim loans to publish; it does not create login credentials.
      </Banner>
      <FieldGrid>
        <TextInput label="Legal name" onChange={setLegalName} required value={legalName} />
        <TextInput label="Public name" onChange={setPublicName} required value={publicName} />
        <TextInput label="Registration number" onChange={setRegistrationNumber} required value={registrationNumber} />
        <TextInput label="Jurisdiction" onChange={setJurisdiction} required value={jurisdiction} />
        <TextInput hint="Investor-facing. Leave empty when unknown." integer label="Founded (year)" onChange={setFoundedYear} value={foundedYear} />
        <TextInput hint="Investor-facing, for example Zug." label="City" onChange={setCity} value={city} />
        <TextInput hint="Investor-facing, one line, for example Equipment leasing for Swiss SMEs." label="Sector" onChange={setSector} value={sector} />
        <SelectInput label="Status" onChange={(value) => setStatus(value as LoanOriginatorCreate["status"])} options={["inactive", "active", "blocked"]} value={status ?? "inactive"} />
        <TextInput integer hint="Default 5000 = BANXUM receives 50% of the originator premium. Never investor-facing." label="BANXUM premium share bps" onChange={setFeeBps} required value={feeBps} />
        <TextInput label="Settlement account name" onChange={setAccountName} required value={accountName} />
        <TextInput label="Settlement IBAN" onChange={setIban} required value={iban} />
        <TextInput label="Settlement BIC" onChange={setBic} value={bic} />
        <TextInput label="Offline KYB reference (optional)" onChange={setKybEvidence} value={kybEvidence} />
      </FieldGrid>
      <TextAreaInput label="Registered address" onChange={setRegisteredAddress} required value={registeredAddress} />
      <TextAreaInput label="About the originator (investor-facing, up to 1200 characters)" onChange={setAbout} value={about} />
      <TextAreaInput label="Contact information" onChange={setContactInfo} value={contactInfo} />
      <TextAreaInput hint="Internal only." label="KYB / AML observations" onChange={setKybNotes} value={kybNotes} />
      <TextAreaInput hint="Internal only." label="Risk observations" onChange={setRiskNotes} value={riskNotes} />
      <StoryEditor
        hint="Investor-facing. Shown on “Meet the originator” for every loan this originator lists: who they are, how they lend, track record. Never the end borrower's private data."
        label="Originator story (shown to investors)"
        onReadyChange={setStoryReady}
        onChange={setStory}
        value={originator?.investor_story}
      />
      <ActionFooter disabled={!storyReady} mutation={mutation} previewMessage={preview} submitLabel={originator ? "Save Loan Originator" : "Create Loan Originator"} />
    </form>
  );
}

function OriginatorLoanCreateForm({
  originators,
  onCreated,
  loanId,
  detail
}: {
  originators: LoanOriginator[];
  onCreated?: () => void;
  loanId?: string;
  detail?: OriginatorAdminLoanDetailResponse;
}) {
  const businessDate = useAdminBusinessDate();
  const activeOriginators = originators.filter((originator) => originator.status === "active");
  const snapshot = recordValue(detail?.borrower_snapshot);
  const [originatorId, setOriginatorId] = useState(detail?.originator_id ?? activeOriginators[0]?.id ?? "");
  const [title, setTitle] = useState(detail?.title ?? "");
  const [summary, setSummary] = useState(detail?.investor_summary ?? "");
  const [purpose, setPurpose] = useState<OriginatorLoanCreate["purpose"]>((detail?.purpose as OriginatorLoanCreate["purpose"] | undefined) ?? PurposeEnum.working_capital);
  const [purposeDescription, setPurposeDescription] = useState(detail?.purpose_description ?? "");
  const [currency, setCurrency] = useState(detail?.currency ?? "CHF");
  const [originalPrincipal, setOriginalPrincipal] = useState(detail ? String(detail.original_principal_minor) : "");
  const [couponBps, setCouponBps] = useState(detail ? String(detail.interest_rate_bps) : "");
  const [minimumInvestment, setMinimumInvestment] = useState(detail ? String(detail.minimum_investment_minor) : "100000");
  const [fundingDeadline, setFundingDeadline] = useState(detail?.funding_deadline ?? "");
  // 18.7: new offers are priced as principal + accrued interest (no boundary installment).
  const [pricingRule, setPricingRule] = useState<"accrued_interest" | "boundary_installment">(
    detail?.pricing_rule === "boundary_installment" ? "boundary_installment" : "accrued_interest"
  );
  const [interestConvention, setInterestConvention] = useState(detail?.interest_convention || "act_365_fixed");
  const [entitlementStartDate, setEntitlementStartDate] = useState(detail?.entitlement_start_date ?? "");
  const [activationOutstandingPrincipal, setActivationOutstandingPrincipal] = useState(
    detail?.activation_outstanding_principal_minor == null
      ? ""
      : String(detail.activation_outstanding_principal_minor)
  );
  const [interestParticipationBps, setInterestParticipationBps] = useState(
    detail ? String(detail.investor_interest_participation_bps) : ""
  );
  const [penaltyParticipationBps, setPenaltyParticipationBps] = useState(
    detail ? String(detail.investor_penalty_participation_bps) : ""
  );
  const [repaymentType, setRepaymentType] = useState<OriginatorLoanCreate["repayment_type"]>((detail?.repayment_type as OriginatorLoanCreate["repayment_type"] | undefined) ?? RepaymentTypeEnum.equal_installments);
  const [interestOnlyMonths, setInterestOnlyMonths] = useState(detail ? String(detail.interest_only_months) : "0");
  const [collateralType, setCollateralType] = useState<OriginatorLoanCreate["collateral_type"]>((detail?.collateral_type as OriginatorLoanCreate["collateral_type"] | undefined) ?? CollateralTypeEnum.real_estate);
  const [collateralValue, setCollateralValue] = useState(detail ? String(detail.collateral_value_minor) : "0");
  const [collateralDescription, setCollateralDescription] = useState(detail?.collateral_description ?? "");
  const [riskRating, setRiskRating] = useState<OriginatorLoanCreate["risk_rating"]>((detail?.risk_rating as OriginatorLoanCreate["risk_rating"] | undefined) ?? RiskRatingEnum.B);
  const [asOfDate, setAsOfDate] = useState(detail?.import_as_of_date ?? businessDate);
  const [csvContent, setCsvContent] = useState("");
  const [sourceFilename, setSourceFilename] = useState("");
  const [skinBps, setSkinBps] = useState(detail ? String(detail.skin_in_the_game_bps ?? 0) : "0");
  // Register 07.18: the creditor solidarity particulars, "No" by default and chosen for each loan.
  const [solidarityOriginatorGaranta, setSolidarityOriginatorGaranta] = useState(Boolean(detail?.solidarity_originator_garanta));
  const [solidarityOriginatorInvestors, setSolidarityOriginatorInvestors] = useState(Boolean(detail?.solidarity_originator_investors));
  const [borrowerLegalName, setBorrowerLegalName] = useState(String(snapshot.borrower_legal_name ?? ""));
  const [borrowerLegalNamePublic, setBorrowerLegalNamePublic] = useState(snapshot.borrower_legal_name_public === true);
  const [borrowerDisplayName, setBorrowerDisplayName] = useState(String(snapshot.borrower_display_name ?? "Anonymized borrower"));
  const [borrowerYearFounded, setBorrowerYearFounded] = useState(snapshot.year_founded == null ? "" : String(snapshot.year_founded));
  const [borrowerEntityType, setBorrowerEntityType] = useState(String(snapshot.entity_type ?? "company"));
  const [borrowerCountry, setBorrowerCountry] = useState(String(snapshot.country ?? "CH"));
  const [borrowerCity, setBorrowerCity] = useState(String(snapshot.city ?? ""));
  const [borrowerEmployees, setBorrowerEmployees] = useState(snapshot.employees == null ? "" : String(snapshot.employees));
  const [borrowerEmployeesYear, setBorrowerEmployeesYear] = useState(snapshot.employees_year == null ? "" : String(snapshot.employees_year));
  const [borrowerRegistration, setBorrowerRegistration] = useState(String(snapshot.registration_number ?? ""));
  const [borrowerUid, setBorrowerUid] = useState(String(snapshot.uid ?? ""));
  const [underlyingFinancingId, setUnderlyingFinancingId] = useState(String(snapshot.underlying_financing_id ?? ""));
  const [businessClassification, setBusinessClassification] = useState(String(snapshot.business_classification ?? ""));
  const [businessClassificationPublic, setBusinessClassificationPublic] = useState(Boolean(snapshot.business_classification_public));
  const [registeredAddress, setRegisteredAddress] = useState(String(snapshot.registered_address ?? ""));
  const [registeredAddressPublic, setRegisteredAddressPublic] = useState(Boolean(snapshot.registered_address_public));
  const [operatingAddress, setOperatingAddress] = useState(String(snapshot.operating_address ?? ""));
  const [borrowerContact, setBorrowerContact] = useState(String(snapshot.contact_info ?? ""));
  const [borrowerContactPublic, setBorrowerContactPublic] = useState(Boolean(snapshot.contact_info_public));
  const [industryActivity, setIndustryActivity] = useState(String(snapshot.industry_activity ?? ""));
  const [ownershipStructure, setOwnershipStructure] = useState(String(snapshot.ownership_structure ?? ""));
  const [beneficialOwners, setBeneficialOwners] = useState(JSON.stringify(snapshot.beneficial_owners ?? [], null, 2));
  const [directorsOfficers, setDirectorsOfficers] = useState(JSON.stringify(snapshot.directors_officers ?? [], null, 2));
  const [authorizedSignatories, setAuthorizedSignatories] = useState(JSON.stringify(snapshot.authorized_signatories ?? [], null, 2));
  const [bankAccountDetails, setBankAccountDetails] = useState(JSON.stringify(snapshot.bank_account_details ?? {}, null, 2));
  const [kybAmlObservations, setKybAmlObservations] = useState(String(snapshot.kyb_aml_observations ?? ""));
  const [financialRisk, setFinancialRisk] = useState(String(snapshot.financial_risk ?? ""));
  const [financialsCurrency, setFinancialsCurrency] = useState(String(snapshot.financials_currency ?? currency));
  const [assetsMinor, setAssetsMinor] = useState(snapshot.assets_minor == null ? "" : String(snapshot.assets_minor));
  const [liabilitiesMinor, setLiabilitiesMinor] = useState(snapshot.liabilities_minor == null ? "" : String(snapshot.liabilities_minor));
  const [revenueMinor, setRevenueMinor] = useState(snapshot.revenue_last_year_minor == null ? "" : String(snapshot.revenue_last_year_minor));
  const [profitMinor, setProfitMinor] = useState(snapshot.profit_last_year_minor == null ? "" : String(snapshot.profit_last_year_minor));
  const [localError, setLocalError] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const createMutation = useOriginatorClaimsAdminLoansCreate({ mutation: { onSuccess: onCreated } });
  const updateMutation = useOriginatorClaimsAdminLoansUpdate({ mutation: { onSuccess: onCreated } });
  const mutation = loanId ? updateMutation : createMutation;

  async function chooseCsv(file: File | undefined) {
    setSourceFilename(file?.name ?? "");
    setCsvContent(await readTextFile(file));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setLocalError("");
    try {
      if (!csvContent || !sourceFilename) throw new Error("Select the complete schedule and historical-payments CSV.");
      const boundaryRule = pricingRule === "boundary_installment";
      if (!fundingDeadline || (boundaryRule && !entitlementStartDate)) {
        throw new Error(boundaryRule ? "Funding deadline and investor entitlement start date are required." : "Funding deadline is required.");
      }
      const parsedInterestParticipation = intValue(interestParticipationBps);
      const parsedPenaltyParticipation = intValue(penaltyParticipationBps);
      if (parsedInterestParticipation < 0 || parsedInterestParticipation > 10_000) {
        throw new Error("Investor interest participation must be between 0 and 10,000 basis points.");
      }
      if (parsedPenaltyParticipation < 0 || parsedPenaltyParticipation > 10_000) {
        throw new Error("Investor penalty participation must be between 0 and 10,000 basis points.");
      }
      const normalizedSkinBps = skinBps.trim();
      if (!/^\d+$/.test(normalizedSkinBps)) {
        throw new Error("Skin in the game must be a whole number of basis points.");
      }
      const parsedSkinBps = Number(normalizedSkinBps);
      if (!Number.isSafeInteger(parsedSkinBps) || parsedSkinBps < 0 || parsedSkinBps > 9_999) {
        throw new Error("Skin in the game must be between 0 and 9,999 basis points.");
      }
      const data: OriginatorLoanCreate = {
        originator_id: originatorId,
        title,
        investor_summary: summary,
        purpose,
        purpose_description: purposeDescription,
        currency,
        original_principal_minor: intValue(originalPrincipal),
        interest_rate_bps: intValue(couponBps),
        minimum_investment_minor: intValue(minimumInvestment),
        funding_deadline: fundingDeadline,
        pricing_rule: "accrued_interest",
        interest_convention: (boundaryRule ? "" : interestConvention) as OriginatorLoanCreate["interest_convention"],
        entitlement_start_date: boundaryRule ? entitlementStartDate : null,
        activation_outstanding_principal_minor: boundaryRule ? intValue(activationOutstandingPrincipal) : null,
        investor_interest_participation_bps: parsedInterestParticipation,
        investor_penalty_participation_bps: parsedPenaltyParticipation,
        repayment_type: repaymentType,
        interest_only_months: intValue(interestOnlyMonths),
        collateral_type: collateralType,
        collateral_value_minor: intValue(collateralValue),
        collateral_description: collateralDescription,
        risk_rating: riskRating,
        csv_content: csvContent,
        source_filename: sourceFilename,
        as_of_date: asOfDate,
        borrower_snapshot: {
          borrower_legal_name: borrowerLegalName,
          borrower_legal_name_public: borrowerLegalNamePublic,
          borrower_display_name: borrowerDisplayName,
          year_founded: optionalMinorValue(borrowerYearFounded),
          entity_type: borrowerEntityType,
          country: borrowerCountry,
          city: borrowerCity,
          employees: optionalMinorValue(borrowerEmployees),
          employees_year: optionalMinorValue(borrowerEmployeesYear),
          registration_number: borrowerRegistration,
          uid: borrowerUid,
          underlying_financing_id: underlyingFinancingId,
          business_classification: businessClassification,
          business_classification_public: businessClassificationPublic,
          registered_address: registeredAddress,
          registered_address_public: registeredAddressPublic,
          operating_address: operatingAddress,
          contact_info: borrowerContact,
          contact_info_public: borrowerContactPublic,
          industry_activity: industryActivity,
          ownership_structure: ownershipStructure,
          beneficial_owners: parseJsonArray(beneficialOwners, "Beneficial owners"),
          directors_officers: parseJsonArray(directorsOfficers, "Directors and officers"),
          authorized_signatories: parseJsonArray(authorizedSignatories, "Authorized signatories"),
          bank_account_details: parseJsonObject(bankAccountDetails || "{}", "Bank account details"),
          kyb_aml_observations: kybAmlObservations,
          financial_risk: financialRisk,
          financials_currency: financialsCurrency.trim().toUpperCase(),
          assets_minor: optionalMinorValue(assetsMinor),
          liabilities_minor: optionalMinorValue(liabilitiesMinor),
          revenue_last_year_minor: optionalMinorValue(revenueMinor),
          profit_last_year_minor: optionalMinorValue(profitMinor)
        },
        premium_fee_bps: 0,
        skin_in_the_game_bps: parsedSkinBps,
        solidarity_originator_garanta: solidarityOriginatorGaranta,
        solidarity_originator_investors: solidarityOriginatorInvestors
      };
      if (isFixturePreview) {
        setPreview(`${title || "Originator claim loan"} would be ${loanId ? "replaced with a new immutable draft revision" : "imported as a draft"} after strict schedule/payment validation.`);
        return;
      }
      if (loanId) {
        updateMutation.mutate({ loanId, data: { ...data, pricing_rule: pricingRule } as PatchedOriginatorLoanReplace });
      } else {
        createMutation.mutate({ data });
      }
    } catch (error) {
      setLocalError(errorMessage(error));
    }
  }

  return (
    <form className="admin-action-form" onSubmit={submit}>
      <Banner tone="warn" title="Full schedule replacement evidence">
        Upload the complete contractual schedule and all historical payments through the as-of date. The server validates principal conservation, dates, payment types, prepayments, maturity, and consistency with the selected repayment type. {loanId ? "Saving creates a new immutable import revision; the prior draft evidence remains retained." : "Examples are maintained in imports_examples/."}
      </Banner>
      {!activeOriginators.length ? <Banner tone="bad" title="No active Loan Originator">Activate an originator after offline KYB before creating or replacing a claim loan.</Banner> : null}
      <FieldGrid>
        <SelectInput
          label="Loan Originator"
          onChange={setOriginatorId}
          optionLabel={(id) => {
            const originator = originators.find((item) => item.id === id);
            return originator ? `${originator.public_name} (${originator.registration_number})` : id;
          }}
          options={activeOriginators.map((originator) => originator.id)}
          value={originatorId}
        />
        <TextInput label="Title" onChange={setTitle} required value={title} />
        <SelectInput label="Purpose" onChange={setPurpose} options={Object.values(PurposeEnum)} value={purpose} />
        <SelectInput label="Currency" onChange={setCurrency} options={["CHF", "EUR"]} value={currency} />
        <MoneyMinorInput currency={currency} label="Original final-borrower principal minor units" onChange={setOriginalPrincipal} required value={originalPrincipal} />
        <TextInput integer label="Underlying borrower coupon bps" onChange={setCouponBps} required value={couponBps} />
        <MoneyMinorInput currency={currency} label="Minimum investment minor units" onChange={setMinimumInvestment} required value={minimumInvestment} />
        <TextInput hint="Last inclusive subscription date. Maximum 50 days including the opening date. Reserved sources must cover the remaining window. A full subscription closes earlier automatically." label="Funding deadline" onChange={setFundingDeadline} required type="date" value={fundingDeadline} />
        {/* Audit S6-4: a new offer is priced with accrued interest; the boundary rule shows only
            for a draft that was created with it before 18.7. */}
        {detail?.pricing_rule === "boundary_installment" ? (
          <SelectInput
            optionLabel={(value) => (value === "accrued_interest" ? "Principal + accrued interest (18.7)" : "Boundary installment (before 18.7)")}
            hint="This draft was prepared before 18.7 with the boundary rule. It can keep it or move to the accrued-interest price; a new offer always uses the accrued-interest price."
            label="Price rule"
            onChange={(value) => setPricingRule(value as "accrued_interest" | "boundary_installment")}
            options={["accrued_interest", "boundary_installment"]}
            value={pricingRule}
          />
        ) : null}
        {pricingRule === "accrued_interest" ? (
          <SelectInput
            optionLabel={(value) => DAY_COUNT_LABELS[value] ?? value}
            hint="F03: the exact convention of the claim contract. Another convention is not supported yet."
            label="Day-count convention of the claim"
            onChange={setInterestConvention}
            options={Object.keys(DAY_COUNT_LABELS)}
            value={interestConvention}
          />
        ) : (
          <>
            <TextInput hint="Due date of the first installment after the funding round. Holdings activate at funding close, but this boundary installment belongs entirely to the Loan Originator." label="Investor entitlement starts after installment due" onChange={setEntitlementStartDate} required type="date" value={entitlementStartDate} />
            <MoneyMinorInput currency={currency} label="Expected outstanding principal after boundary payment" onChange={setActivationOutstandingPrincipal} required value={activationOutstandingPrincipal} />
          </>
        )}
        <TextInput integer hint="0-10,000 bps. Applied after the investor's pro-rata principal share; 7,000 means investors receive 70% of their proportional contractual interest." label="Investor interest participation bps" onChange={setInterestParticipationBps} required type="number" value={interestParticipationBps} />
        <TextInput integer hint="0-10,000 bps. Applied after the investor's pro-rata principal share; 5,000 means investors receive 50% of their proportional penalty." label="Investor penalty participation bps" onChange={setPenaltyParticipationBps} required type="number" value={penaltyParticipationBps} />
        <SelectInput label="Repayment type" onChange={setRepaymentType} options={Object.values(RepaymentTypeEnum)} value={repaymentType} />
        <TextInput integer label="Interest-only months" onChange={setInterestOnlyMonths} value={interestOnlyMonths} />
        <SelectInput label="Collateral type" onChange={setCollateralType} optionLabel={securityTypeLabel} options={securityTypeOptions(detail?.collateral_type)} value={collateralType} />
        <MoneyMinorInput currency={currency} label="Collateral value minor units" onChange={setCollateralValue} required value={collateralValue} />
        <SelectInput label="Risk rating" onChange={setRiskRating} options={Object.values(RiskRatingEnum)} value={riskRating} />
        <TextInput label="Import as-of date" onChange={setAsOfDate} required type="date" value={asOfDate} />
        <TextInput integer hint="Optional. Enter 0 to disable it, or 1-9,999 basis points. The required retained amount is rounded up to the nearest minor unit and cannot be sold." label="Skin in the game bps" onChange={setSkinBps} required type="number" value={skinBps} />
        <Field label="Schedule and payment CSV"><input accept=".csv,text/csv" onChange={(event) => void chooseCsv(event.target.files?.[0])} required type="file" /></Field>
      </FieldGrid>
      <fieldset className="check-group" aria-label="Creditor solidarity (particulars)">
        <legend>Creditor solidarity (particulars of the claim, register 07.18)</legend>
        <label className="check-row">
          <input checked={solidarityOriginatorGaranta} onChange={(event) => setSolidarityOriginatorGaranta(event.target.checked)} type="checkbox" />
          Creditor solidarity between the Loan Originator and Garanta. Default: No.
        </label>
        <label className="check-row">
          <input checked={solidarityOriginatorInvestors} onChange={(event) => setSolidarityOriginatorInvestors(event.target.checked)} type="checkbox" />
          Direct creditor solidarity between the Loan Originator and the investors. Default: No. The selection is recorded in the loan particulars.
        </label>
      </fieldset>
      <TextAreaInput label="Investor summary" onChange={setSummary} required value={summary} />
      {pricingRule === "boundary_installment" ? (
        <Banner tone="neutral" title="Par subscription and delayed entitlement (before 18.7)">
          Investor reservations buy post-boundary outstanding principal at par: one currency unit buys one unit of principal. Holdings activate automatically when funding closes. No primary purchase fee applies and no investor interest accrues during funding. The boundary installment belongs entirely to the LO and is recorded through borrower repayments.
        </Banner>
      ) : (
        <Banner tone="neutral" title="Principal plus accrued interest">
          Investors pay the principal at the planned settlement day (1 settlement day after the funding deadline) plus the accrued interest of the rights they buy, and receive the whole next payment. The accrued interest they paid is not income. A due date or a borrower payment before the settlement makes the offer fail and releases every reservation.
        </Banner>
      )}
      <TextAreaInput label="Purpose description" onChange={setPurposeDescription} value={purposeDescription} />
      <TextAreaInput label="Collateral description" onChange={setCollateralDescription} value={collateralDescription} />
      <h3>Final borrower snapshot</h3>
      <Banner tone="neutral" title="Private identity, controlled disclosure">Investors receive the public display name. The legal name is disclosed only when explicitly selected below. Ownership, bank, KYB and risk fields remain internal.</Banner>
      <FieldGrid>
        <TextInput label="Legal business name" onChange={setBorrowerLegalName} required value={borrowerLegalName} />
        <TextInput label="Anonymized borrower name (public)" onChange={setBorrowerDisplayName} required value={borrowerDisplayName} />
        <TextInput label="Year founded" onChange={setBorrowerYearFounded} value={borrowerYearFounded} />
        <TextInput label="Entity type" onChange={setBorrowerEntityType} value={borrowerEntityType} />
        <TextInput label="Country" onChange={setBorrowerCountry} value={borrowerCountry} />
        <TextInput hint="Investor-facing. Leave empty when unknown." label="City" onChange={setBorrowerCity} value={borrowerCity} />
        <TextInput hint="Investor-facing. Give it together with its year, or leave both empty." integer label="Employees" onChange={setBorrowerEmployees} value={borrowerEmployees} />
        <TextInput integer label="Employees year" onChange={setBorrowerEmployeesYear} value={borrowerEmployeesYear} />
        <TextInput label="Registration number (internal)" onChange={setBorrowerRegistration} value={borrowerRegistration} />
        <TextInput hint="18.9: required for a Swiss borrower before publication. Creditor modes count per UID across direct loans and Loan Originator claims." label="Borrower Swiss UID (CHE-123.456.789)" onChange={setBorrowerUid} value={borrowerUid} />
        <TextInput hint="The Loan Originator's own loan or contract number of the underlying financing. Required for a Swiss borrower before publication: one underlying financing counts once, and it cannot be offered twice at the same time." label="Underlying financing ID" onChange={setUnderlyingFinancingId} value={underlyingFinancingId} />
        <TextInput label="Business classification" onChange={setBusinessClassification} value={businessClassification} />
        <TextInput label="Industry / activity" onChange={setIndustryActivity} value={industryActivity} />
        <TextInput label="Financials currency" onChange={setFinancialsCurrency} value={financialsCurrency} />
        <MoneyMinorInput currency={financialsCurrency || currency} label="Assets minor units" onChange={setAssetsMinor} value={assetsMinor} />
        <MoneyMinorInput currency={financialsCurrency || currency} label="Liabilities minor units" onChange={setLiabilitiesMinor} value={liabilitiesMinor} />
        <MoneyMinorInput currency={financialsCurrency || currency} label="Revenue last year minor units" onChange={setRevenueMinor} value={revenueMinor} />
        <MoneyMinorInput currency={financialsCurrency || currency} label="Profit last year minor units" onChange={setProfitMinor} value={profitMinor} />
      </FieldGrid>
      <label className="check-row"><input checked={businessClassificationPublic} onChange={(event) => setBusinessClassificationPublic(event.target.checked)} type="checkbox" />Show business classification to investors.</label>
      <label className="check-row"><input checked={borrowerLegalNamePublic} onChange={(event) => setBorrowerLegalNamePublic(event.target.checked)} type="checkbox" />Publish the legal borrower name to investors and in their investment documents.</label>
      <TextAreaInput label="Registered address" onChange={setRegisteredAddress} value={registeredAddress} />
      <label className="check-row"><input checked={registeredAddressPublic} onChange={(event) => setRegisteredAddressPublic(event.target.checked)} type="checkbox" />Show registered address to investors.</label>
      <TextAreaInput label="Operating address (internal)" onChange={setOperatingAddress} value={operatingAddress} />
      <TextAreaInput label="Contact information" onChange={setBorrowerContact} value={borrowerContact} />
      <label className="check-row"><input checked={borrowerContactPublic} onChange={(event) => setBorrowerContactPublic(event.target.checked)} type="checkbox" />Show contact information to investors.</label>
      <TextAreaInput hint="Internal only." label="Ownership structure" onChange={setOwnershipStructure} value={ownershipStructure} />
      <FieldGrid>
        <TextAreaInput hint="JSON list; internal only." label="Beneficial owners" onChange={setBeneficialOwners} value={beneficialOwners} />
        <TextAreaInput hint="JSON list; internal only." label="Directors and officers" onChange={setDirectorsOfficers} value={directorsOfficers} />
        <TextAreaInput hint="JSON list; internal only." label="Authorized signatories" onChange={setAuthorizedSignatories} value={authorizedSignatories} />
        <TextAreaInput hint="JSON object; internal only." label="Bank account details" onChange={setBankAccountDetails} value={bankAccountDetails} />
      </FieldGrid>
      <TextAreaInput hint="Internal only." label="KYB / AML observations" onChange={setKybAmlObservations} value={kybAmlObservations} />
      <TextAreaInput hint="Internal only." label="Financial risk" onChange={setFinancialRisk} value={financialRisk} />
      {sourceFilename ? <Banner tone="info" title="CSV selected">{sourceFilename} · {csvContent.length.toLocaleString()} characters</Banner> : null}
      {localError ? <Banner tone="bad" title="Import not ready">{localError}</Banner> : null}
      <ActionFooter mutation={mutation} previewMessage={preview} submitLabel={loanId ? "Validate and replace draft" : "Validate and create draft"} />
    </form>
  );
}

function OriginatorLoanEvidenceReview({ detail }: { detail: OriginatorAdminLoanDetailResponse }) {
  const scheduleTotals = detail.schedule.reduce(
    (totals, row) => ({
      principal: totals.principal + row.principal_minor,
      interest: totals.interest + row.interest_minor,
      penalty: totals.penalty + row.penalty_minor,
      fee: totals.fee + row.fee_minor,
      total: totals.total + row.total_minor,
      investor: totals.investor + (row.projected_investor_minor ?? 0),
      originator: totals.originator + (row.projected_originator_minor ?? 0)
    }),
    { principal: 0, interest: 0, penalty: 0, fee: 0, total: 0, investor: 0, originator: 0 }
  );
  const hasProjection = detail.schedule.some((row) => row.projected_investor_minor != null);
  const splitValue = (amount: number | null | undefined) => amount == null
    ? "-" : <Money amountMinor={amount} currency={detail.currency} />;
  return (
    <div className="admin-stack admin-originator-evidence">
      <div className="admin-context-bar">
        <span>Import revision {detail.schedule_revision}</span>
        <span>{detail.source_filename}</span>
        <span>As of {formatDate(detail.import_as_of_date)}</span>
        <span className="mono">SHA-256 {detail.source_sha256.slice(0, 12)}...</span>
      </div>
      <div>
        <h3>Imported contractual schedule</h3>
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table admin-schedule-table">
            <thead><tr><th>#</th><th>Accrual start</th><th>Due</th><th>Opening</th><th>Principal</th><th>Interest</th><th>Penalty</th><th>Legal / recovery costs</th><th>Total</th><th>Closing</th><th>Projected investors</th><th>Projected LO</th></tr></thead>
            <tbody>
              {detail.schedule.map((row) => (
                <tr key={row.installment_number}><td>{row.installment_number}{row.is_originator_boundary ? <Chip tone="info">LO boundary</Chip> : null}</td><td>{formatDate(row.accrual_start_date)}</td><td>{formatDate(row.due_date)}</td><td><Money amountMinor={row.opening_principal_minor} currency={detail.currency} /></td><td><Money amountMinor={row.principal_minor} currency={detail.currency} /></td><td><Money amountMinor={row.interest_minor} currency={detail.currency} /></td><td><Money amountMinor={row.penalty_minor} currency={detail.currency} /></td><td><Money amountMinor={row.fee_minor} currency={detail.currency} /></td><td><Money amountMinor={row.total_minor} currency={detail.currency} /></td><td><Money amountMinor={row.closing_principal_minor} currency={detail.currency} /></td><td>{splitValue(row.projected_investor_minor)}</td><td>{splitValue(row.projected_originator_minor)}</td></tr>
              ))}
              <tr className="admin-schedule-total-row"><td colSpan={4}><strong>Totals</strong></td><td><strong><Money amountMinor={scheduleTotals.principal} currency={detail.currency} /></strong></td><td><strong><Money amountMinor={scheduleTotals.interest} currency={detail.currency} /></strong></td><td><strong><Money amountMinor={scheduleTotals.penalty} currency={detail.currency} /></strong></td><td><strong><Money amountMinor={scheduleTotals.fee} currency={detail.currency} /></strong></td><td><strong><Money amountMinor={scheduleTotals.total} currency={detail.currency} /></strong></td><td>-</td><td><strong>{hasProjection ? splitValue(scheduleTotals.investor) : "-"}</strong></td><td><strong>{hasProjection ? splitValue(scheduleTotals.originator) : "-"}</strong></td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <div>
        <h3>Historical payments</h3>
        {detail.payment_history.length ? (
          <div className="table-wrap admin-table-wrap">
            <table className="admin-table"><thead><tr><th>Reference</th><th>Value date</th><th>Type</th><th>Principal</th><th>Interest</th><th>Penalty</th><th>Legal / recovery costs</th><th>Total</th><th>Principal after</th><th>Investors credited</th><th>LO payable</th></tr></thead><tbody>{detail.payment_history.map((row) => <tr key={row.reference}><td className="mono">{row.reference}</td><td>{formatDate(row.value_date)}</td><td>{labelize(row.payment_type)}</td><td><Money amountMinor={row.principal_minor} currency={detail.currency} /></td><td><Money amountMinor={row.interest_minor} currency={detail.currency} /></td><td><Money amountMinor={row.penalty_minor} currency={detail.currency} /></td><td><Money amountMinor={row.fee_minor} currency={detail.currency} /></td><td><Money amountMinor={row.total_minor} currency={detail.currency} /></td><td><Money amountMinor={row.resulting_principal_minor} currency={detail.currency} /></td><td>{splitValue(row.investor_distributed_minor)}</td><td><strong>{splitValue(row.originator_payable_minor)}</strong></td></tr>)}</tbody></table>
          </div>
        ) : <Empty icon="docs" title="No historical payments">The imported loan had no borrower payments before this revision's as-of date.</Empty>}
      </div>
    </div>
  );
}

// Public / email / both loan note for a Loan Originator loan (audit A-29). It uses the
// same server rules as the Direct loan note: a note is audit evidence and cannot be
// edited; emails go to the current holders of the loan.
function LoanNoteForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const [channel, setChannel] = useState<LoanNoteChannel>("public");
  const [noteType, setNoteType] = useState<(typeof loanNoteTypes)[number]>(
    loan.status === "defaulted" || loan.status === "written_off" ? NoteTypeEnum.default_update : NoteTypeEnum.public_update
  );
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [evidence, setEvidence] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const riskNote = useV1ServicingAdminRiskNotesCreate({
    mutation: {
      onSuccess: (note) => {
        const recipients = Number((note.metadata as Record<string, unknown> | null)?.email_recipient_count ?? 0);
        const emailed = recipients > 0 ? `Update email queued for ${recipients} current lender${recipients === 1 ? "" : "s"}.` : "";
        const published = note.visibility === "public" ? "The note is published on the loan page." : "";
        setSuccess([published, emailed].filter(Boolean).join(" "));
        setTitle("");
        setBody("");
        setEvidence("");
        onDone();
      }
    }
  });

  function publishNote() {
    const data: LoanRiskNoteCreateRequest = withIdempotencyKey("loan-note", {
      loan_id: loan.id,
      visibility: channel === "email" ? VisibilityEnum.internal : VisibilityEnum.public,
      note_type: noteType,
      title,
      body,
      evidence_reference: evidence,
      email_affected_investors: channel !== "public"
    });
    if (isFixturePreview) {
      setPreview(`A loan note would be sent for ${loan.title} (${channel}).`);
      return;
    }
    riskNote.mutate({ data });
  }

  return (
    <div className="admin-form-panel">
      <p className="muted admin-manage-hint">
        Public notes appear on the loan page for lenders who hold or held this loan. Emails go to its current
        lenders. Each note is kept as audit evidence and cannot be edited later.
      </p>
      <Field label="Send as">
        <div className="col gap-4" role="radiogroup" aria-label="Send as">
          {loanNoteChannels.map((option) => (
            <label className="check-row" key={option.id}>
              <input
                checked={channel === option.id}
                name={`lo-loan-note-channel-${loan.id}`}
                onChange={() => setChannel(option.id)}
                type="radio"
              />
              {option.label}
            </label>
          ))}
        </div>
      </Field>
      <FieldGrid>
        <SelectInput label="Note type" onChange={setNoteType} options={loanNoteTypes} value={noteType} />
        <TextInput label="Title" onChange={setTitle} placeholder="e.g. Update from the Loan Originator" value={title} />
      </FieldGrid>
      <TextAreaInput label="Message to lenders" onChange={setBody} required rows={5} value={body} />
      <TextInput hint="Internal only. Never shown to lenders." label="Evidence reference" onChange={setEvidence} value={evidence} />
      <OperationConfirmButton
        confirmLabel={channel === "public" ? "Publish note" : "Publish and send"}
        description={
          channel === "public"
            ? "The note is shown on the loan page to lenders who hold or held this loan. It cannot be edited or removed later."
            : "The message is emailed to every current lender of this loan now. Sent emails cannot be recalled."
        }
        details={[
          { label: "Loan", value: loan.title },
          { label: "Send as", value: loanNoteChannels.find((option) => option.id === channel)?.label ?? channel },
          { label: "Note type", value: labelize(noteType) },
          { label: "Title", value: title || "-" }
        ]}
        disabled={riskNote.isPending || !body.trim()}
        onConfirm={publishNote}
        title="Confirm loan note"
        variant="primary"
      >
        {channel === "email" ? "Send email to lenders" : "Publish loan note"}
      </OperationConfirmButton>
      {riskNote.error ? <Banner tone="bad" title="Loan note failed">{errorMessage(riskNote.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Loan note sent">{success}</Banner> : null}
    </div>
  );
}

const LOAN_NOTE_STATUSES = ["funded", "active", "late", "defaulted", "repaid", "written_off"];

function OriginatorLoanManageModal({
  loan,
  originators,
  onChanged,
  onClose
}: {
  loan: Loan;
  originators: LoanOriginator[];
  onChanged: () => void;
  onClose: () => void;
}) {
  const businessDate = useAdminBusinessDate();
  const [action, setAction] = useState<
    "menu" | "edit" | "securities" | "publish" | "close_round" | "cancel" | "hold" | "resume" | "repayment" | "note" | "offer_failed" | "coming_soon"
  >("menu");
  const [resumeReason, setResumeReason] = useState("");
  const [asOfDate, setAsOfDate] = useState(businessDate);
  const [closeReason, setCloseReason] = useState("funding_deadline_reached");
  const [holdReason, setHoldReason] = useState("");
  const [csvContent, setCsvContent] = useState("");
  const [sourceFilename, setSourceFilename] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [collectionAccount, setCollectionAccount] = useState(defaultCollectionAccount);
  const [payerName, setPayerName] = useState("");
  const [payerAccount, setPayerAccount] = useState("");
  const [bankReference, setBankReference] = useState("");
  const [bankPaymentReference, setBankPaymentReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [notes, setNotes] = useState("");
  const [cancellationReason, setCancellationReason] = useState("");
  const [investorMessage, setInvestorMessage] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const detailQuery = useOriginatorClaimsAdminLoansRetrieve(loan.id, {
    query: { enabled: !isFixturePreview, retry: false }
  });
  const detail = detailQuery.data;
  const publishMutation = useOriginatorClaimsAdminLoansPublish({ mutation: { onSuccess: () => { onChanged(); onClose(); } } });
  // Register 04.19: "Claim Purchase Annex signed, formalities done" (reference and date).
  const annexMutation = useOriginatorClaimsAdminLoansClaimPurchaseAnnex({ mutation: { onSuccess: () => { void detailQuery.refetch(); onChanged(); } } });
  const [annexReference, setAnnexReference] = useState("");
  const [annexSignedOn, setAnnexSignedOn] = useState("");
  const closeRoundMutation = useOriginatorClaimsAdminLoansFundingClose({ mutation: { onSuccess: () => { onChanged(); onClose(); } } });
  const cancellationMutation = useOriginatorClaimsAdminLoansSubscriptionCancel({ mutation: { onSuccess: () => { onChanged(); onClose(); } } });
  // 18.7 (F04): the borrower paid on the claim during the offer; the offer fails.
  const offerFailedMutation = useOriginatorClaimsAdminLoansOfferFailed({ mutation: { onSuccess: () => { onChanged(); onClose(); } } });
  // Audit step 6 (D3): the bank evidence of the borrower payment that fails the offer.
  const [failedPaymentReference, setFailedPaymentReference] = useState("");
  const [failedValueDate, setFailedValueDate] = useState(businessDate);
  const [failedAmount, setFailedAmount] = useState("");
  const [failedEvidence, setFailedEvidence] = useState("");
  const holdMutation = useOriginatorClaimsAdminLoansHold({ mutation: { onSuccess: () => { onChanged(); onClose(); } } });
  const resumeMutation = useOriginatorClaimsAdminLoansSubscriptionResume({ mutation: { onSuccess: () => { onChanged(); onClose(); } } });
  const repaymentMutation = useOriginatorClaimsAdminLoanRepaymentsCreate({
    mutation: { onSuccess: () => {
      onChanged();
      void detailQuery.refetch();
      setAction("menu");
      setCsvContent("");
      setSourceFilename("");
      setPaymentReference("");
    } }
  });

  async function chooseCsv(file: File | undefined) {
    setSourceFilename(file?.name ?? "");
    setCsvContent(await readTextFile(file));
  }

  function publish() {
    if (isFixturePreview) { setPreview("The reviewed originator claim would open a finite at-par subscription round."); return; }
    publishMutation.mutate({ loanId: loan.id, data: { as_of_date: asOfDate } });
  }

  function closeRound() {
    // Audit S6-2: the server closes on its own business date; the form sends no date.
    const data: OriginatorFundingRoundCloseRequest = withIdempotencyKey("originator-funding-close", {
      close_reason: closeReason
    }, { loanId: loan.id });
    if (isFixturePreview) { setPreview("The round would close, create active holdings, and record the LO payable automatically. The boundary installment remains entirely payable to the LO."); return; }
    closeRoundMutation.mutate({ loanId: loan.id, data });
  }

  function cancelSubscription() {
    const data: OriginatorSubscriptionCancellationRequest = withIdempotencyKey("originator-subscription-cancellation", {
      reason: cancellationReason,
      investor_message: investorMessage
    }, { loanId: loan.id });
    if (isFixturePreview) { setPreview("Every reservation would be released to its original balance lots and investors would receive the cancellation notice."); return; }
    cancellationMutation.mutate({ loanId: loan.id, data });
  }

  function hold() {
    if (isFixturePreview) {
      setPreview(
        isParSubscription
          ? "The subscription would leave the marketplace while every existing reservation remains unchanged until cancellation or close resolution."
          : "The opportunity would close immediately and existing investor claims would remain serviced."
      );
      return;
    }
    holdMutation.mutate({ loanId: loan.id, data: { reason: holdReason } });
  }

  function resume() {
    if (isFixturePreview) { setPreview("The subscription would leave its pause. After the deadline the daily job closes the round at its published result."); return; }
    resumeMutation.mutate({ loanId: loan.id, data: { reason: resumeReason } });
  }

  function repayment() {
    const data: OriginatorBorrowerRepaymentRequest = withIdempotencyKey("originator-borrower-repayment", {
      csv_content: csvContent,
      source_filename: sourceFilename,
      as_of_date: asOfDate,
      payment_reference: paymentReference,
      booking_date: bookingDate,
      value_date: valueDate,
      collection_account_identifier: collectionAccount,
      payer_name: payerName,
      payer_account_identifier: payerAccount,
      bank_reference: bankReference,
      bank_payment_reference: bankPaymentReference,
      evidence_reference: evidenceReference,
      notes
    }, { loanId: loan.id });
    if (isFixturePreview) { setPreview("The full revised schedule/payment CSV would be validated, distributed by dated entitlement, and stored as a new immutable revision."); return; }
    repaymentMutation.mutate({ loanId: loan.id, data });
  }

  if (!isFixturePreview && !detail) {
    return (
      <Modal title={`Manage originator claim - ${loan.title}`} onClose={onClose} xwide>
        {detailQuery.error ? (
          <Banner tone="bad" title="Could not load imported loan evidence">
            {errorMessage(detailQuery.error)}
            <Button onClick={() => void detailQuery.refetch()} size="sm">Retry</Button>
          </Banner>
        ) : <Empty icon="clock" title="Loading loan evidence">Fetching the current schedule and subscription terms.</Empty>}
      </Modal>
    );
  }

  const mutationError = publishMutation.error || closeRoundMutation.error || cancellationMutation.error || offerFailedMutation.error || holdMutation.error || resumeMutation.error || repaymentMutation.error;
  const isParSubscription = detail?.distribution_model === "par_component_v2";
  const accruedPrice = detail?.pricing_rule === "accrued_interest" ? detail.price : null;
  const failedClose = loan.status === "funding_close_failed";
  const held = Boolean(detail?.is_on_hold);
  // Paused by an admin, not an automatic close-failure hold.
  const paused = Boolean(detail?.is_subscription_paused);
  const deadlineReached = Boolean(detail?.funding_deadline && detail.funding_deadline <= businessDate);
  const mandatoryClose = isParSubscription && loan.committed_principal_minor > 0 && (
    failedClose || !detail?.funding_deadline || isPastBusinessDate(detail.funding_deadline, businessDate)
  );
  return (
    <Modal title={`Manage originator claim - ${loan.title}`} onClose={onClose} xwide>
      <div className="admin-context-bar">
        <Chip tone="info">Originator claim</Chip>
        <span>{loan.originator_name}</span>
        <Chip tone={statusTone(loan.opportunity_status ?? loan.status)}>{labelize(loan.opportunity_status ?? loan.status)}</Chip>
        {loan.status !== loan.opportunity_status ? <Chip tone={statusTone(loan.status)}>{labelize(loan.status)}</Chip> : null}
        {held ? <Chip tone="warn">On hold</Chip> : null}
        <span>Outstanding <Money amountMinor={loan.current_outstanding_principal_minor} currency={loan.currency} /></span>
        <span>Originator owned <Money amountMinor={detail?.unsold_principal_minor ?? loan.unsold_principal_minor ?? 0} currency={loan.currency} /></span>
        {detail?.annex_confirmed_at ? <Chip tone="ok">{`Annex ${detail.annex_reference} signed ${formatDate(detail.annex_signed_on ?? "")}`}</Chip> : null}
        {/* Register 07.12: the Assignment Register of this loan, as CSV (same-origin admin session). */}
        <a className="admin-link" download href={`/api/v1/originator-claims/admin/loans/${loan.id}/assignment-register.csv`}>Assignment Register (CSV)</a>
        <a className="admin-link" download href={`/api/v1/marketplace/primary/admin/loans/${loan.id}/sandbox-confirmations.csv`}>Sandbox confirmations (CSV)</a>
        {detail ? <><span>Required retained <Money amountMinor={detail.retained_principal_minor} currency={loan.currency} /></span><span>Available <Money amountMinor={detail.sellable_principal_minor} currency={loan.currency} /></span></> : null}
        {isParSubscription && detail && accruedPrice ? <><span>Funding closes {formatDate(detail.funding_deadline)}</span><span>Planned settlement {formatDate(accruedPrice.price_reference_date)}</span><span>Next due date {formatDate(accruedPrice.next_due_date)}</span><span>Price: principal + accrued interest ({accruedPrice.interest_convention_label})</span><span>Interest rights {formatRateBps(detail.investor_interest_participation_bps)}</span><span>Penalty rights {formatRateBps(detail.investor_penalty_participation_bps)}</span></> : isParSubscription && detail ? <><span>Funding closes {formatDate(detail.funding_deadline)}</span><span>Entitlement after {formatDate(detail.entitlement_start_date)}</span><span>Interest rights {formatRateBps(detail.investor_interest_participation_bps)}</span><span>Penalty rights {formatRateBps(detail.investor_penalty_participation_bps)}</span></> : <span>Legacy yield {formatRateBps(loan.yield_bps)}</span>}
      </div>
      {action === "menu" && isParSubscription && detail && detail.opportunity_status !== "draft" && !detail.annex_confirmed_at ? (
        <form
          aria-label="Claim Purchase Annex"
          className="admin-form-panel"
          onSubmit={(event) => {
            event.preventDefault();
            annexMutation.mutate({ loanId: loan.id, data: { annex_reference: annexReference.trim(), annex_signed_on: annexSignedOn } });
          }}
        >
          {/* Register 04.19 (owner, 10 December 2026): recorded before the Loan Originator is paid. */}
          <Banner tone="neutral" title="Claim Purchase Annex signed, formalities done">
            Record the signed Annex for this published loan revision. Until then, investor funds stay reserved and the round cannot create holdings or pay the Loan Originator.
          </Banner>
          <FieldGrid>
            <TextInput label="Annex reference" onChange={setAnnexReference} required value={annexReference} />
            <TextInput label="Annex signature date" onChange={setAnnexSignedOn} required type="date" value={annexSignedOn} />
          </FieldGrid>
          {annexMutation.error ? <Banner tone="bad" title="Not recorded">{errorMessage(annexMutation.error)}</Banner> : null}
          <Button disabled={annexMutation.isPending || !annexReference.trim() || !annexSignedOn} type="submit">Confirm: Annex signed, formalities done</Button>
        </form>
      ) : null}
      {action === "menu" && paused ? (
        <Banner tone="warn" title="Subscription is paused">
          {detail?.hold_reason || "This opportunity is hidden and cannot accept or activate subscriptions."} Investor money stays reserved. The daily job does not close a paused round. Resume the subscription, or on or after the funding deadline close the round or cancel and refund it.
        </Banner>
      ) : action === "menu" && held ? (
        <Banner tone={failedClose ? "bad" : "warn"} title={failedClose ? "Funding close failed" : "Subscription is on hold"}>
          {detail?.hold_reason || "This opportunity is hidden and cannot accept or activate subscriptions."} {failedClose ? "Investor reservations remain unchanged. Automatic funding resolution will retry; investigate and repair the reported cause." : "Investor reservations remain unchanged until the round is cancelled or the hold is otherwise resolved."}
        </Banner>
      ) : null}
      {action !== "menu" ? <Button onClick={() => setAction("menu")} size="sm">All actions</Button> : null}
      {action === "menu" ? (
        <div className="admin-action-choice-grid">
          {loan.opportunity_status === "draft" ? <button disabled={!detail} onClick={() => setAction("edit")} type="button"><strong>Edit draft and replace import</strong><span>Correct loan, private borrower, component participation, collateral, boundary terms, or CSV data by creating a new immutable draft revision.</span></button> : null}
          {loan.opportunity_status === "draft" && isParSubscription ? <button onClick={() => setAction("coming_soon")} type="button"><strong>{loan.coming_soon_at ? "Coming soon: change or withdraw" : "Show as Coming soon"}</strong><span>Q17: investors see the offer with its planned opening date and can ask for an email at the real opening (publication). Nothing can be reserved before.</span></button> : null}
          {/* Regression S10: a claim needs its securities proven and verified before publication (Q13), as a direct loan. */}
          <button onClick={() => setAction("securities")} type="button"><strong>Securities and proof</strong><span>Each security of the claim on its own, the proof files (upload and check), the links to the securities and the verification by a security verifier. Publication needs a verification of every security that is not released (Q13).</span></button>
          {loan.opportunity_status === "draft" ? <button disabled={!detail} onClick={() => setAction("publish")} type="button"><strong>Publish funding round</strong><span>Revalidate the active originator, imported schedule, finite deadline, boundary installment and post-payment principal before accepting reservations.</span></button> : null}
          {loan.opportunity_status === "open" && isParSubscription && paused ? <button onClick={() => setAction("resume")} type="button"><strong>Resume subscription</strong><span>End the pause. Before the deadline the round is public again. After the deadline the daily job closes it at its published result.</span></button> : null}
          {loan.opportunity_status === "open" && isParSubscription && (paused ? deadlineReached : !held || failedClose) ? <button onClick={() => setAction("close_round")} type="button"><strong>{paused ? "Close paused round" : failedClose ? "Retry funding close" : "Close funding round"}</strong><span>{paused ? "End the pause and close the round now at the subscribed amount. Holdings activate and the funding escrow becomes payable to the LO." : failedClose ? "Retry the deterministic close after resolving the reported cause. Existing reservations have remained locked and unchanged." : "Close a fully subscribed round now, or a partially subscribed round after its deadline. Holdings activate and the funding escrow becomes payable to the LO."}</span></button> : null}
          {["open", "awaiting_activation"].includes(loan.opportunity_status ?? "") && isParSubscription && (!mandatoryClose || paused) ? <button onClick={() => setAction("cancel")} type="button"><strong>Cancel and refund reservations</strong><span>{paused ? "Release every reservation of this paused round to the investors. Original balance-lot dates are preserved." : "Withdraw a campaign before its deadline, or resolve an empty round. Original balance-lot dates are preserved; qualified expired or failed rounds must close automatically."}</span></button> : null}
          {["open", "awaiting_activation"].includes(loan.opportunity_status ?? "") && isParSubscription && !held ? <button onClick={() => setAction("hold")} type="button"><strong>Pause subscription</strong><span>Hide the opportunity and block close or activation while preserving every investor reservation for investigation.</span></button> : null}
          {loan.opportunity_status === "open" && detail && !isParSubscription ? <button onClick={() => setAction("hold")} type="button"><strong>Place legacy opportunity on hold</strong><span>Close new immediate claim sales while continuing to service claims already sold.</span></button> : null}
          {["open", "awaiting_activation"].includes(loan.opportunity_status ?? "") && accruedPrice ? <button onClick={() => setAction("offer_failed")} type="button"><strong>Borrower paid during the offer</strong><span>F04: any payment on the claim before the settlement makes the offer fail. Every participation is cancelled and the reserved money goes back to the investors. The offer never reopens.</span></button> : null}
          {["active", "late", "defaulted"].includes(loan.status) ? <button onClick={() => { repaymentMutation.reset(); setAction("repayment"); }} type="button"><strong>Record borrower repayment / schedule revision</strong><span>Upload the complete revised schedule and payment history. Distribute the banked cash using dated claim ownership.</span></button> : null}
          {LOAN_NOTE_STATUSES.includes(loan.status) ? <button onClick={() => setAction("note")} type="button"><strong>Publish loan note</strong><span>Add a public note on the loan page, email the current lenders, or both.</span></button> : null}
        </div>
      ) : null}
      {action === "note" ? <LoanNoteForm loan={loan} onDone={onChanged} /> : null}
      {action === "securities" ? (
        <>
          <LoanSecuritiesForm loan={loan} onDone={onChanged} />
          <SecurityProofsPanel currency={loan.currency} loanId={loan.id} />
        </>
      ) : null}
      {action === "coming_soon" ? <LoanComingSoonForm loan={loan} onDone={onChanged} /> : null}
      {action === "resume" ? (
        <div className="admin-form-panel">
          <Banner tone="neutral" title="Resume the paused subscription">
            {deadlineReached
              ? "The funding deadline has passed. After you resume, the next daily run closes the round at its published result (or cancels it when nothing is subscribed). You can also close it now."
              : "The round becomes public again and accepts subscriptions until its funding deadline."}
          </Banner>
          <TextAreaInput label="Resume reason" onChange={setResumeReason} required value={resumeReason} />
          <OperationConfirmButton confirmLabel="Resume subscription" description="The pause ends. Reservations stay as they are." details={[{ label: "Loan", value: loan.title }, { label: "Reserved", value: <Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /> }, { label: "Funding deadline", value: formatDate(detail?.funding_deadline) }, { label: "Reason", value: resumeReason || "Required" }]} disabled={!resumeReason.trim() || resumeMutation.isPending} onConfirm={resume} title="Resume Loan Originator subscription" variant="primary">Review and resume</OperationConfirmButton>
        </div>
      ) : null}
      {action === "edit" && detail ? <OriginatorLoanCreateForm detail={detail} loanId={loan.id} originators={originators} onCreated={() => { void detailQuery.refetch(); onChanged(); setAction("menu"); }} /> : null}
      {action === "offer_failed" ? (
        <div className="admin-form-panel">
          <FieldGrid>
            <TextInput label="Payment reference" onChange={setFailedPaymentReference} required value={failedPaymentReference} />
            <TextInput label="Value date" onChange={setFailedValueDate} required type="date" value={failedValueDate} />
            <MoneyMinorInput currency={loan.currency} label="Amount paid" onChange={setFailedAmount} required value={failedAmount} />
            <TextInput hint="The originator's report or the bank statement line." label="Evidence reference" onChange={setFailedEvidence} required value={failedEvidence} />
          </FieldGrid>
          <OperationConfirmButton confirmLabel="The offer failed" description="Record that the borrower paid on the claim before the settlement (F04). All participations are cancelled, the reservations are released and the investors get an email. This cannot be undone." details={[{ label: "Loan", value: loan.title }, { label: "Reserved principal", value: <Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /> }]} onConfirm={() => { if (isFixturePreview) { setPreview("The offer would fail and every reservation would be released."); return; } offerFailedMutation.mutate({ loanId: loan.id, data: { cause: "payment", payment_reference: failedPaymentReference, value_date: failedValueDate, amount_minor: intValue(failedAmount), evidence_reference: failedEvidence } }); }} title="Borrower paid during the offer" variant="danger">Review and record</OperationConfirmButton>
        </div>
      ) : null}
      {action === "publish" && accruedPrice ? <div className="admin-form-panel"><TextInput label="Review as-of date" onChange={setAsOfDate} required type="date" value={asOfDate} /><OperationConfirmButton confirmLabel="Publish funding round" description="Publishing accepts reservations of the principal plus its accrued interest until the deadline. The price is fixed for the planned settlement day; investors receive the next payment. A due date or a borrower payment before the settlement makes the offer fail." details={[{ label: "Loan", value: loan.title }, { label: "Originator", value: loan.originator_name ?? "-" }, { label: "Funding deadline", value: formatDate(detail?.funding_deadline) }, { label: "Planned settlement", value: formatDate(accruedPrice.price_reference_date) }, { label: "Next due date", value: formatDate(accruedPrice.next_due_date) }, { label: "Convention", value: accruedPrice.interest_convention_label }]} onConfirm={publish} title="Publish Loan Originator funding round" variant="primary">Review and publish</OperationConfirmButton></div> : null}
      {action === "publish" && !accruedPrice ? <div className="admin-form-panel"><TextInput label="Review as-of date" onChange={setAsOfDate} required type="date" value={asOfDate} /><OperationConfirmButton confirmLabel="Publish funding round" description="Publishing accepts balance reservations at par until the finite deadline. Holdings activate automatically at funding close. No investor interest accrues during funding, and the boundary installment belongs entirely to the LO." details={[{ label: "Loan", value: loan.title }, { label: "Originator", value: loan.originator_name ?? "-" }, { label: "Funding deadline", value: formatDate(detail?.funding_deadline) }, { label: "Boundary installment", value: formatDate(detail?.entitlement_start_date) }, { label: "Post-boundary principal", value: <Money amountMinor={detail?.activation_outstanding_principal_minor ?? 0} currency={loan.currency} /> }]} onConfirm={publish} title="Publish Loan Originator funding round" variant="primary">Review and publish</OperationConfirmButton></div> : null}
      {action === "close_round" ? (
        <div className="admin-form-panel">
          {paused ? <Banner tone="warn" title="This round is paused">Closing it ends the pause and closes the round at the subscribed amount.</Banner> : null}
          <Banner tone="neutral" title="No minimum subscription threshold">A full round closes automatically. After the deadline, this action closes at whatever principal was actually subscribed; zero-subscription rounds must be cancelled.</Banner>
          <p className="muted admin-manage-hint">The round closes on today&apos;s business date ({formatDate(businessDate)}). If an installment fell due before the settlement, the offer fails instead: every participation is cancelled and the money is released.</p>
          <FieldGrid><TextInput hint="Short audit reason, maximum 64 characters." label="Close reason" onChange={setCloseReason} required value={closeReason} /></FieldGrid>
          <OperationConfirmButton confirmLabel="Close funding round" description="Pending unallocated orders close without investment. Allocated balances become active holdings and are recorded as payable to the LO in the same transaction." details={[{ label: "Loan", value: loan.title }, { label: "Committed", value: <Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /> }, { label: "Funding deadline", value: formatDate(detail?.funding_deadline) }, { label: "Reason", value: closeReason || "Required" }]} disabled={!closeReason.trim() || closeRoundMutation.isPending} onConfirm={closeRound} title="Close originator funding round" variant="primary">Review and close round</OperationConfirmButton>
        </div>
      ) : null}
      {action === "cancel" ? (
        <div className="admin-form-panel">
          <Banner tone="warn" title="Investor reservations will be released">Cancellation returns allocated balances to their original lots with their original ageing deadlines. It does not activate holdings or transfer cash to the Loan Originator.</Banner>
          <TextAreaInput label="Cancellation reason" onChange={setCancellationReason} required value={cancellationReason} />
          <TextAreaInput label="Investor message" onChange={setInvestorMessage} required value={investorMessage} />
          <OperationConfirmButton confirmLabel="Cancel and refund" description="This is irreversible for the funding round. All allocated reservations are released and every pending order is closed without investment." details={[{ label: "Loan", value: loan.title }, { label: "Committed", value: <Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /> }, { label: "Reason", value: cancellationReason || "Required" }, { label: "Investor notice", value: investorMessage || "Required" }]} disabled={!cancellationReason.trim() || !investorMessage.trim() || cancellationMutation.isPending} onConfirm={cancelSubscription} title="Cancel Loan Originator subscription" variant="danger">Review cancellation</OperationConfirmButton>
        </div>
      ) : null}
      {action === "hold" ? <div className="admin-form-panel"><TextAreaInput label="Hold reason" onChange={setHoldReason} required value={holdReason} /><OperationConfirmButton confirmLabel={isParSubscription ? "Pause subscription" : "Close opportunity"} description={isParSubscription ? "The opportunity leaves the marketplace. Reservations remain locked while the cause is investigated; a hold does not authorize overriding the published funding outcome after the deadline." : "No further primary-market claim sales will be allowed. Existing investors continue to be serviced."} details={[{ label: "Loan", value: loan.title }, { label: isParSubscription ? "Reserved" : "Unsold principal", value: <Money amountMinor={isParSubscription ? loan.committed_principal_minor : (loan.unsold_principal_minor ?? 0)} currency={loan.currency} /> }, { label: "Reason", value: holdReason || "Required" }]} disabled={!holdReason.trim()} onConfirm={hold} title={isParSubscription ? "Pause Loan Originator subscription" : "Place originator claim on hold"} variant="danger">{isParSubscription ? "Review and pause" : "Review and close"}</OperationConfirmButton></div> : null}
      {action === "repayment" ? (
        <div className="admin-form-panel">
          <Banner tone="warn" title="Bank cash and full replacement evidence required">The payment amount and components come from the imported payment row. The new CSV must contain the complete current schedule plus complete historical payments, including this unique reference.</Banner>
          <FieldGrid><TextInput label="Import as-of date" onChange={setAsOfDate} required type="date" value={asOfDate} /><TextInput label="Unique payment reference" onChange={setPaymentReference} required value={paymentReference} /><TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} /><TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} /><TextInput label="Collection account" onChange={setCollectionAccount} required value={collectionAccount} /><TextInput label="Payer name" onChange={setPayerName} required value={payerName} /><TextInput label="Payer account" onChange={setPayerAccount} value={payerAccount} /><TextInput label="Bank reference" onChange={setBankReference} value={bankReference} /><TextInput label="Bank payment reference" onChange={setBankPaymentReference} value={bankPaymentReference} /><TextInput label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} /><Field label="Revised full CSV"><input accept=".csv,text/csv" onChange={(event) => void chooseCsv(event.target.files?.[0])} required type="file" /></Field></FieldGrid>
          <TextAreaInput label="Admin notes" onChange={setNotes} value={notes} />
          <OperationConfirmButton confirmLabel="Record repayment" description="This posts borrower cash, distributes investor entitlements, records the LO's remaining contractual share as payable, reduces holdings, reprices open secondary listings, and replaces the current schedule revision atomically." details={[{ label: "Loan", value: loan.title }, { label: "Payment reference", value: paymentReference || "Required" }, { label: "CSV", value: sourceFilename || "Required" }, { label: "Value date", value: valueDate }]} disabled={!csvContent || !paymentReference || !payerName || repaymentMutation.isPending} onConfirm={repayment} title="Record originator-loan borrower repayment" variant="primary">Review repayment</OperationConfirmButton>
        </div>
      ) : null}
      {repaymentMutation.data ? (
        <Banner tone="ok" title="Repayment recorded">
          <div className="admin-context-bar">
            <span>Received by Garanta <Money amountMinor={repaymentMutation.data.amount_minor} currency={repaymentMutation.data.currency} /></span>
            <span>Credited to investors <Money amountMinor={repaymentMutation.data.investor_distributed_minor} currency={repaymentMutation.data.currency} /></span>
            <span><strong>Payable to Loan Originator <Money amountMinor={repaymentMutation.data.originator_payable_minor} currency={repaymentMutation.data.currency} /></strong></span>
            <span>Garanta legal / recovery costs <Money amountMinor={repaymentMutation.data.platform_costs_minor} currency={repaymentMutation.data.currency} /></span>
          </div>
          Record the external LO transfer in Finance operations. The payment split remains in the loan's payment history.
        </Banner>
      ) : null}
      {mutationError ? <Banner tone="bad" title="Originator claim action failed">{errorMessage(mutationError)}</Banner> : null}
      {detailQuery.error ? <Banner tone="bad" title="Could not load imported loan evidence">{errorMessage(detailQuery.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action">{preview}</Banner> : null}
      {action === "menu" && detail ? <OriginatorLoanEvidenceReview detail={detail} /> : null}
    </Modal>
  );
}

function BorrowerCreateForm({ onCreated }: { onCreated?: () => void }) {
  const [legalName, setLegalName] = useState(adminFormDefaults.borrowerLegalName);
  const [yearFounded, setYearFounded] = useState("2016");
  const [entityType, setEntityType] = useState<BorrowerEntityType>(BorrowerEntityTypeEnum.swiss_company);
  const [kybStatus, setKybStatus] = useState<BorrowerKybStatus>(BorrowerKybStatusEnum.pending);
  const [country, setCountry] = useState("CH");
  const [city, setCity] = useState("");
  const [employees, setEmployees] = useState("");
  const [employeesYear, setEmployeesYear] = useState("");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [uid, setUid] = useState("");
  const [businessClassification, setBusinessClassification] = useState("");
  const [businessClassificationPublic, setBusinessClassificationPublic] = useState(false);
  const [registeredAddress, setRegisteredAddress] = useState("");
  const [registeredAddressPublic, setRegisteredAddressPublic] = useState(false);
  const [contactInfo, setContactInfo] = useState("");
  const [contactInfoPublic, setContactInfoPublic] = useState(false);
  const [ownershipStructure, setOwnershipStructure] = useState("");
  const [bankAccounts, setBankAccounts] = useState("");
  const [kybAmlObservations, setKybAmlObservations] = useState("");
  const [financialRisk, setFinancialRisk] = useState("");
  const [financialsCurrency, setFinancialsCurrency] = useState("CHF");
  const [assets, setAssets] = useState("");
  const [story, setStory] = useState<StoryDocument>(emptyStory);
  const [storyReady, setStoryReady] = useState(true);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1EntitiesAdminBorrowersCreate({
    mutation: {
      onSuccess: () => {
        setSuccess("Borrower entity was created.");
        onCreated?.();
      }
    }
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!storyReady) return;
    const data: BorrowerEntityCreateRequest = {
      legal_name: legalName,
      year_founded: intValue(yearFounded, 2000),
      entity_type: entityType,
      kyb_status: kybStatus,
      country,
      city,
      employees: optionalMinorValue(employees),
      employees_year: optionalMinorValue(employeesYear),
      registration_number: registrationNumber,
      uid,
      business_classification: businessClassification,
      business_classification_public: businessClassificationPublic,
      registered_address: registeredAddress,
      registered_address_public: registeredAddressPublic,
      contact_info: contactInfo,
      contact_info_public: contactInfoPublic,
      ownership_structure: ownershipStructure,
      bank_account_details: bankAccountDetailsPayload(bankAccounts),
      kyb_aml_observations: kybAmlObservations,
      financial_risk: financialRisk,
      financials_currency: financialsCurrency,
      assets_minor: assets ? intValue(assets) : null,
      investor_story: story,
      note
    };
    if (isFixturePreview) {
      setPreview(`${legalName} borrower record would be created.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <div className="admin-form-panel">
      <h2>Create borrower</h2>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <TextInput label="Legal name" onChange={setLegalName} required value={legalName} />
          <TextInput integer label="Year founded" onChange={setYearFounded} required value={yearFounded} />
          <SelectInput label="Entity type" onChange={setEntityType} options={Object.values(BorrowerEntityTypeEnum)} value={entityType} />
          <SelectInput label="KYB status" onChange={setKybStatus} options={Object.values(BorrowerKybStatusEnum)} value={kybStatus} />
          <TextInput label="Country" onChange={setCountry} value={country} />
          <TextInput hint="Investor-facing. Leave empty when unknown." label="City" onChange={setCity} value={city} />
          <TextInput hint="Investor-facing. Give it together with its year, or leave both empty." integer label="Employees" onChange={setEmployees} value={employees} />
          <TextInput integer label="Employees year" onChange={setEmployeesYear} value={employeesYear} />
          <TextInput label="Registration number" onChange={setRegistrationNumber} value={registrationNumber} />
          <TextInput hint="18.9: required for a Swiss borrower before publication." label="Swiss UID (CHE-123.456.789)" onChange={setUid} value={uid} />
          <TextInput label="Business classification" onChange={setBusinessClassification} value={businessClassification} />
          <TextInput label="Financials currency" onChange={setFinancialsCurrency} value={financialsCurrency} />
          <MoneyMinorInput currency={financialsCurrency} label="Assets minor units" onChange={setAssets} value={assets} />
        </FieldGrid>
        <label className="check-row">
          <input checked={businessClassificationPublic} onChange={(event) => setBusinessClassificationPublic(event.target.checked)} type="checkbox" />
          Show business classification to lenders.
        </label>
        <TextAreaInput label="Registered address" onChange={setRegisteredAddress} value={registeredAddress} />
        <label className="check-row">
          <input checked={registeredAddressPublic} onChange={(event) => setRegisteredAddressPublic(event.target.checked)} type="checkbox" />
          Show registered address to lenders.
        </label>
        <TextAreaInput label="Contact info" onChange={setContactInfo} value={contactInfo} />
        <label className="check-row">
          <input checked={contactInfoPublic} onChange={(event) => setContactInfoPublic(event.target.checked)} type="checkbox" />
          Show contact info to lenders.
        </label>
        <TextAreaInput hint="Internal only." label="Ownership" onChange={setOwnershipStructure} value={ownershipStructure} />
        <TextAreaInput hint="Internal only. Plain notes are stored under bank_account_details.notes; JSON objects are accepted for structured details." label="Bank accounts" onChange={setBankAccounts} value={bankAccounts} />
        <TextAreaInput hint="Internal only." label="KYB/AML observations" onChange={setKybAmlObservations} value={kybAmlObservations} />
        <TextAreaInput hint="Internal only." label="Financial risk" onChange={setFinancialRisk} value={financialRisk} />
        <StoryEditor
          hint="Investor-facing. Shown on “Meet the borrower” for every loan of this borrower. Write it like an article: who they are, what they do, why they borrow."
          label="Borrower story (shown to investors)"
          onChange={setStory}
          value={undefined}
          onReadyChange={setStoryReady}
        />
        <TextAreaInput label="Admin note" onChange={setNote} value={note} />
        <ActionFooter disabled={!storyReady} mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Create borrower" />
      </form>
    </div>
  );
}

function BorrowerEditForm({ borrower, onPreview, onSaved }: { borrower: BorrowerEntity; onPreview: () => void; onSaved?: () => void }) {
  const [legalName, setLegalName] = useState(borrower.legal_name);
  const [yearFounded, setYearFounded] = useState(String(borrower.year_founded));
  const [entityType, setEntityType] = useState<BorrowerEntityType>(borrower.entity_type as BorrowerEntityType);
  const [kybStatus, setKybStatus] = useState<BorrowerKybStatus>(borrower.kyb_status as BorrowerKybStatus);
  const [complianceHold, setComplianceHold] = useState(borrower.compliance_hold);
  const [country, setCountry] = useState(borrower.country || "");
  const [city, setCity] = useState(borrower.city || "");
  const [employees, setEmployees] = useState(borrower.employees == null ? "" : String(borrower.employees));
  const [employeesYear, setEmployeesYear] = useState(borrower.employees_year == null ? "" : String(borrower.employees_year));
  const [registrationNumber, setRegistrationNumber] = useState(borrower.registration_number || "");
  const [uid, setUid] = useState(borrower.uid || "");
  const [businessClassification, setBusinessClassification] = useState(borrower.business_classification || "");
  const [businessClassificationPublic, setBusinessClassificationPublic] = useState(borrower.business_classification_public);
  const [registeredAddress, setRegisteredAddress] = useState(borrower.registered_address || "");
  const [registeredAddressPublic, setRegisteredAddressPublic] = useState(borrower.registered_address_public);
  const [contactInfo, setContactInfo] = useState(borrower.contact_info || "");
  const [contactInfoPublic, setContactInfoPublic] = useState(borrower.contact_info_public);
  const [ownershipStructure, setOwnershipStructure] = useState(borrower.ownership_structure || "");
  const [bankAccounts, setBankAccounts] = useState(bankAccountDetailsText(borrower.bank_account_details));
  const [kybAmlObservations, setKybAmlObservations] = useState(borrower.kyb_aml_observations || "");
  const [financialRisk, setFinancialRisk] = useState(borrower.financial_risk || "");
  const [financialsCurrency, setFinancialsCurrency] = useState(borrower.financials_currency || "");
  const [assets, setAssets] = useState(borrower.assets_minor === null ? "" : String(borrower.assets_minor));
  const [liabilities, setLiabilities] = useState(borrower.liabilities_minor === null ? "" : String(borrower.liabilities_minor));
  const [revenue, setRevenue] = useState(borrower.revenue_last_year_minor === null ? "" : String(borrower.revenue_last_year_minor));
  const [profit, setProfit] = useState(borrower.profit_last_year_minor === null ? "" : String(borrower.profit_last_year_minor));
  const [story, setStory] = useState<StoryDocument>(emptyStory);
  const [storyReady, setStoryReady] = useState(true);
  const [note, setNote] = useState("");
  const [evidenceSummary, setEvidenceSummary] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1EntitiesAdminBorrowersPartialUpdate({
    mutation: {
      onSuccess: () => {
        setSuccess("Borrower entity was updated.");
        onSaved?.();
      }
    }
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!storyReady) return;
    const data: PatchedBorrowerEntityUpdateRequest = {
      legal_name: legalName,
      year_founded: intValue(yearFounded, borrower.year_founded),
      entity_type: entityType,
      kyb_status: kybStatus,
      compliance_hold: complianceHold,
      country,
      city,
      // Both fields empty clears the head count; the backend keeps a stored value it is not sent.
      ...(employees.trim() || employeesYear.trim()
        ? { employees: optionalMinorValue(employees), employees_year: optionalMinorValue(employeesYear) }
        : { clear_employees: true }),
      registration_number: registrationNumber,
      uid,
      business_classification: businessClassification,
      business_classification_public: businessClassificationPublic,
      registered_address: registeredAddress,
      registered_address_public: registeredAddressPublic,
      contact_info: contactInfo,
      contact_info_public: contactInfoPublic,
      ownership_structure: ownershipStructure,
      bank_account_details: bankAccountDetailsPayload(bankAccounts),
      kyb_aml_observations: kybAmlObservations,
      financial_risk: financialRisk,
      financials_currency: financialsCurrency,
      assets_minor: assets ? intValue(assets) : null,
      liabilities_minor: liabilities ? intValue(liabilities) : null,
      revenue_last_year_minor: revenue ? intValue(revenue) : null,
      profit_last_year_minor: profit ? intValue(profit) : null,
      clear_assets: !assets,
      clear_liabilities: !liabilities,
      clear_revenue_last_year: !revenue,
      clear_profit_last_year: !profit,
      investor_story: story,
      note,
      evidence_summary: evidenceSummary
    };
    if (isFixturePreview) {
      setPreview(`${legalName} borrower record would be updated.`);
      return;
    }
    mutation.mutate({ borrowerId: borrower.id, data });
  }

  return (
    <div className="admin-form-panel">
      <form className="admin-action-form" onSubmit={submit}>
        <div className="admin-context-bar">
          <span>Borrower ID</span>
          <code>{borrower.id}</code>
          <Chip tone={statusTone(borrower.kyb_status)}>{labelize(borrower.kyb_status)}</Chip>
          {/* QA 2026-12-04: the saved record as investors see it (changes in this form show after "Save"). */}
          <Button onClick={onPreview} size="sm" variant="ghost">Preview as investor</Button>
        </div>
        <FieldGrid>
          <TextInput label="Legal name" onChange={setLegalName} required value={legalName} />
          <TextInput integer label="Year founded" onChange={setYearFounded} required value={yearFounded} />
          <SelectInput label="Entity type" onChange={setEntityType} options={Object.values(BorrowerEntityTypeEnum)} value={entityType} />
          <SelectInput label="KYB status" onChange={setKybStatus} options={Object.values(BorrowerKybStatusEnum)} value={kybStatus} />
          <TextInput label="Country" onChange={setCountry} value={country} />
          <TextInput hint="Investor-facing. Leave empty when unknown." label="City" onChange={setCity} value={city} />
          <TextInput hint="Investor-facing. Give it together with its year, or leave both empty." integer label="Employees" onChange={setEmployees} value={employees} />
          <TextInput integer label="Employees year" onChange={setEmployeesYear} value={employeesYear} />
          <TextInput label="Registration number" onChange={setRegistrationNumber} value={registrationNumber} />
          <TextInput hint="You can add a missing UID. While a financing or external debt is open, you cannot replace or remove an existing UID or change the country from Switzerland." label="Swiss UID (CHE-123.456.789)" onChange={setUid} value={uid} />
          <TextInput label="Business classification" onChange={setBusinessClassification} value={businessClassification} />
          <TextInput label="Financials currency" onChange={setFinancialsCurrency} value={financialsCurrency} />
          <MoneyMinorInput currency={financialsCurrency} label="Assets minor units" onChange={setAssets} value={assets} />
          <MoneyMinorInput currency={financialsCurrency} label="Liabilities minor units" onChange={setLiabilities} value={liabilities} />
          <MoneyMinorInput currency={financialsCurrency} label="Revenue last year minor" onChange={setRevenue} value={revenue} />
          <MoneyMinorInput currency={financialsCurrency} label="Profit last year minor" onChange={setProfit} value={profit} />
        </FieldGrid>
        <label className="check-row">
          <input checked={businessClassificationPublic} onChange={(event) => setBusinessClassificationPublic(event.target.checked)} type="checkbox" />
          Show business classification to lenders.
        </label>
        <TextAreaInput label="Registered address" onChange={setRegisteredAddress} value={registeredAddress} />
        <label className="check-row">
          <input checked={registeredAddressPublic} onChange={(event) => setRegisteredAddressPublic(event.target.checked)} type="checkbox" />
          Show registered address to lenders.
        </label>
        <TextAreaInput label="Contact info" onChange={setContactInfo} value={contactInfo} />
        <label className="check-row">
          <input checked={contactInfoPublic} onChange={(event) => setContactInfoPublic(event.target.checked)} type="checkbox" />
          Show contact info to lenders.
        </label>
        <TextAreaInput hint="Internal only." label="Ownership" onChange={setOwnershipStructure} value={ownershipStructure} />
        <TextAreaInput hint="Internal only. Plain notes are stored under bank_account_details.notes; JSON objects are accepted for structured details." label="Bank accounts" onChange={setBankAccounts} value={bankAccounts} />
        <TextAreaInput hint="Internal only." label="KYB/AML observations" onChange={setKybAmlObservations} value={kybAmlObservations} />
        <TextAreaInput hint="Internal only." label="Financial risk" onChange={setFinancialRisk} value={financialRisk} />
        <StoryEditor
          hint="Investor-facing. Shown on “Meet the borrower” for every loan of this borrower. Write it like an article: who they are, what they do, why they borrow."
          label="Borrower story (shown to investors)"
          onChange={setStory}
          value={borrower.investor_story}
          onReadyChange={setStoryReady}
        />
        <label className="check-row">
          <input checked={complianceHold} onChange={(event) => setComplianceHold(event.target.checked)} type="checkbox" />
          Compliance hold is active.
        </label>
        <TextAreaInput label="Admin note" onChange={setNote} value={note} />
        <TextAreaInput label="Evidence summary" onChange={setEvidenceSummary} value={evidenceSummary} />
        <ActionFooter disabled={!storyReady} mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Save borrower changes" />
      </form>
      {borrower.uid ? <SwissCreditorModePanel uid={borrower.uid} /> : null}
    </div>
  );
}

/**
 * 18.9 (Q03, E-02, F09): the creditor mode of a Swiss borrower UID (sandbox: total below CHF
 * 500,000, no creditor limit; 10/20: 10 creditors per financing, 20 per borrower), its external
 * debts and the SNB reference rate used to count EUR amounts in CHF.
 */
export function SwissCreditorModePanel({ uid }: { uid: string }) {
  const businessDate = useAdminBusinessDate();
  const queryClient = useQueryClient();
  const overview = useEntitiesAdminCreditorModeRetrieve(uid, { query: { enabled: !isFixturePreview, retry: false } });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: getEntitiesAdminCreditorModeRetrieveQueryKey(uid) });
  const modeMutation = useEntitiesAdminCreditorModeUpdate({ mutation: { onSuccess: refresh } });
  const debtMutation = useEntitiesAdminExternalDebtsCreate({ mutation: { onSuccess: () => { refresh(); setDebt(emptyDebt); } } });
  const endMutation = useEntitiesAdminExternalDebtsEnd({ mutation: { onSuccess: refresh } });
  const rateMutation = useEntitiesAdminSnbRatesCreate({ mutation: { onSuccess: () => { refresh(); setRate(""); } } });
  const [mode, setMode] = useState<"sandbox" | "ten_twenty">("sandbox");
  const [note, setNote] = useState("");
  const emptyDebt = { creditor_name: "", creditor_identification: "", creditor_is_bank: false, financing_id: "", identical_terms_group: "", principal: "", currency: "CHF", start_date: businessDate, declaration_reference: "" };
  const [debt, setDebt] = useState(emptyDebt);
  const [rate, setRate] = useState("");
  const [rateSource, setRateSource] = useState("SNB reference rate (snb.ch)");
  const data = overview.data;
  const error = overview.error || modeMutation.error || debtMutation.error || endMutation.error || rateMutation.error;
  if (isFixturePreview) return <Banner tone="neutral" title="Swiss creditor mode">Shown with live data only.</Banner>;
  if (!data) return overview.error ? <Banner tone="bad" title="Could not load the creditor mode">{errorMessage(overview.error)}</Banner> : <p className="muted">Loading the creditor mode…</p>;
  return (
    <section className="admin-form-panel" aria-label="Swiss creditor mode">
      <h3>Swiss creditor mode · {data.uid}</h3>
      {error ? <Banner tone="bad" title="Action refused">{errorMessage(error)}</Banner> : null}
      <div className="admin-detail-grid">
        <div className="admin-review-row"><span>Mode</span><strong><Chip tone={data.mode === "sandbox" ? "info" : "warn"}>{data.mode === "sandbox" ? "Sandbox" : "10/20"}</Chip> {data.confirmed ? `confirmed ${formatDate(data.confirmed_at)}` : "pre-selected, not confirmed (confirmed at the first publication)"}</strong></div>
        <div className="admin-review-row"><span>Total T (CHF)</span><strong>{data.total_chf_minor == null ? data.total_error : <><Money amountMinor={data.total_chf_minor} currency="CHF" /> of <Money amountMinor={data.sandbox_limit_chf_minor} currency="CHF" /> in sandbox mode</>}</strong></div>
        <div className="admin-review-row"><span>Creditors of the borrower</span><strong>{data.borrower_creditors} (10/20 mode: at most {data.borrower_creditor_limit})</strong></div>
        {data.financings.map((row) => (
          <div className="admin-review-row" key={row.loan_id}><span>{row.title} ({labelize(row.status)})</span><strong>{row.creditors} creditors (10/20 mode: at most {data.financing_creditor_limit})</strong></div>
        ))}
      </div>
      <FieldGrid>
        <SelectInput label="Mode" onChange={(value) => setMode(value as "sandbox" | "ten_twenty")} optionLabel={(value) => (value === "sandbox" ? "Sandbox (total below CHF 500,000)" : "10/20 (10 per financing, 20 per borrower)")} options={["sandbox", "ten_twenty"]} value={mode} />
        <TextInput label="Note (who confirmed, on what basis)" onChange={setNote} value={note} />
      </FieldGrid>
      <Button disabled={modeMutation.isPending} onClick={() => modeMutation.mutate({ uid: data.uid, data: { mode, note } })} variant="primary">{data.confirmed ? "Change the mode" : "Confirm the mode"}</Button>
      <p className="muted admin-manage-hint">Switching: to 10/20 only with at most 20 creditors and 10 per open financing; to sandbox only below CHF 500,000; never while a project of this borrower is in funding.</p>

      <h4>External debts (signed borrower declaration, F09)</h4>
      {data.external_debts.length ? (
        <table className="admin-table">
          <thead><tr><th>Creditor</th><th>Financing</th><th>Amount</th><th>Since</th><th>Status</th><th /></tr></thead>
          <tbody>
            {data.external_debts.map((row) => (
              <tr key={row.id}>
                <td>{row.creditor_name} · {row.creditor_identification}{row.creditor_is_bank ? " (bank)" : ""}</td>
                <td>{row.financing_id}{row.identical_terms_group ? ` · ${row.identical_terms_group}` : ""}</td>
                <td><Money amountMinor={row.principal_minor} currency={row.currency} /></td>
                <td>{formatDate(row.start_date)}</td>
                <td>{row.ended_on ? `Ended ${formatDate(row.ended_on)}` : "Open"}</td>
                <td>{row.ended_on ? null : <Button onClick={() => endMutation.mutate({ debtId: row.id, data: { ended_on: businessDate } })} size="sm">End today</Button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <p className="muted">No external debt recorded.</p>}
      <FieldGrid>
        <TextInput label="Creditor name" onChange={(value) => setDebt({ ...debt, creditor_name: value })} value={debt.creditor_name} />
        <TextInput label="Creditor identification (UID, LEI or register number)" onChange={(value) => setDebt({ ...debt, creditor_identification: value })} value={debt.creditor_identification} />
        <TextInput label="Financing ID" onChange={(value) => setDebt({ ...debt, financing_id: value })} value={debt.financing_id} />
        <TextInput label="Identical-terms group (optional)" onChange={(value) => setDebt({ ...debt, identical_terms_group: value })} value={debt.identical_terms_group} />
        <MoneyMinorInput currency={debt.currency} label="Principal" onChange={(value) => setDebt({ ...debt, principal: value })} value={debt.principal} />
        <SelectInput label="Currency" onChange={(value) => setDebt({ ...debt, currency: value })} options={["CHF", "EUR"]} value={debt.currency} />
        <TextInput label="Start date" onChange={(value) => setDebt({ ...debt, start_date: value })} type="date" value={debt.start_date} />
        <TextInput label="Signed declaration (reference)" onChange={(value) => setDebt({ ...debt, declaration_reference: value })} value={debt.declaration_reference} />
      </FieldGrid>
      <label className="check-row"><input checked={debt.creditor_is_bank} onChange={(event) => setDebt({ ...debt, creditor_is_bank: event.target.checked })} type="checkbox" /> The creditor is a bank (counts in the total, not in the creditor counts).</label>
      <Button disabled={debtMutation.isPending || !debt.creditor_name.trim() || !debt.financing_id.trim() || intValue(debt.principal) <= 0} onClick={() => debtMutation.mutate({ uid: data.uid, data: { creditor_name: debt.creditor_name, creditor_identification: debt.creditor_identification, creditor_is_bank: debt.creditor_is_bank, financing_id: debt.financing_id, identical_terms_group: debt.identical_terms_group, principal_minor: intValue(debt.principal), currency: debt.currency as "CHF" | "EUR", start_date: debt.start_date, declaration_reference: debt.declaration_reference } })}>Record external debt</Button>

      <h4>SNB reference rate (EUR in CHF)</h4>
      <FieldGrid>
        <TextInput hint="CHF for 1 EUR, as published by the SNB for today." label="Rate" onChange={setRate} value={rate} />
        <TextInput label="Source" onChange={setRateSource} value={rateSource} />
      </FieldGrid>
      <Button disabled={rateMutation.isPending || !rate.trim()} onClick={() => rateMutation.mutate({ data: { currency: "EUR", rate_date: businessDate, chf_per_unit: rate.trim(), source: rateSource } })}>Record today's rate</Button>
    </section>
  );
}

function OriginalScheduleInformationalViewer({
  currency,
  principalMinor,
  interestRateBps,
  termMonths,
  startDate,
  repaymentType,
  interestOnlyMonths
}: {
  currency: string;
  principalMinor: number;
  interestRateBps: number;
  termMonths: number;
  startDate: string;
  repaymentType: LoanRepaymentType;
  interestOnlyMonths: number;
}) {
  const businessDate = useAdminBusinessDate();
  const rows = useMemo(
    () => originalPreviewScheduleRows(
      principalMinor,
      interestRateBps,
      termMonths,
      startDate,
      repaymentType,
      interestOnlyMonths
    ),
    [interestOnlyMonths, interestRateBps, principalMinor, repaymentType, startDate, termMonths]
  );
  const totals = rows.reduce(
    (acc, row) => {
      acc.principal += row.principal_minor;
      acc.interest += row.interest_minor;
      acc.total += row.total_minor;
      return acc;
    },
    { principal: 0, interest: 0, total: 0 }
  );
  if (!rows.length) return null;
  return (
    <div className="admin-schedule-review">
      <div className="admin-subsection-header">
        <div>
          <h4>Original loan schedule (informational)</h4>
          <p className="muted">
            Client-side preview of the original loan contract. The backend computes the authoritative original
            schedule from the original payment type; installments due before today are tagged.
          </p>
        </div>
        <div className="admin-schedule-summary">
          <Chip tone="neutral">{termMonths} instalments</Chip>
          <Chip tone="neutral">{formatRateBps(interestRateBps)}</Chip>
          <Chip tone="neutral">{labelize(repaymentType)}</Chip>
          {interestOnlyMonths > 0 ? <Chip tone="neutral">{interestOnlyMonths} IO months</Chip> : null}
        </div>
      </div>
      <div className="table-wrap admin-table-wrap">
        <table className="admin-table admin-schedule-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Due date</th>
              <th className="num">Principal</th>
              <th className="num">Interest</th>
              <th className="num">Instalment</th>
              <th className="num">Outstanding after</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.installment_number}>
                <td>
                  {row.installment_number}
                  {isPastBusinessDate(row.due_date, businessDate) ? <> <Chip tone="warn">Due</Chip></> : null}
                </td>
                <td>{formatDate(row.due_date)}</td>
                <td className="num"><Money amountMinor={row.principal_minor} currency={currency} /></td>
                <td className="num"><Money amountMinor={row.interest_minor} currency={currency} /></td>
                <td className="num"><Money amountMinor={row.total_minor} currency={currency} /></td>
                <td className="num"><Money amountMinor={row.outstanding_after_minor} currency={currency} /></td>
              </tr>
            ))}
          </tbody>
          <tfoot className="schedule-totals">
            <tr>
              <th colSpan={2}>Totals</th>
              <th className="num"><Money amountMinor={totals.principal} currency={currency} /></th>
              <th className="num"><Money amountMinor={totals.interest} currency={currency} /></th>
              <th className="num"><Money amountMinor={totals.total} currency={currency} /></th>
              <th className="num">-</th>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}

function RefinancingFields({
  currency,
  isRefinancing,
  onIsRefinancingChange,
  originalPrincipal,
  onOriginalPrincipalChange,
  originalRateBps,
  onOriginalRateBpsChange,
  originalTermMonths,
  onOriginalTermMonthsChange,
  originalRepaymentType,
  onOriginalRepaymentTypeChange,
  originalInterestOnlyMonths,
  onOriginalInterestOnlyMonthsChange,
  originalStartDate,
  onOriginalStartDateChange
}: {
  currency: string;
  isRefinancing: boolean;
  onIsRefinancingChange: (value: boolean) => void;
  originalPrincipal: string;
  onOriginalPrincipalChange: (value: string) => void;
  originalRateBps: string;
  onOriginalRateBpsChange: (value: string) => void;
  originalTermMonths: string;
  onOriginalTermMonthsChange: (value: string) => void;
  originalRepaymentType: LoanRepaymentType;
  onOriginalRepaymentTypeChange: (value: LoanRepaymentType) => void;
  originalInterestOnlyMonths: string;
  onOriginalInterestOnlyMonthsChange: (value: string) => void;
  originalStartDate: string;
  onOriginalStartDateChange: (value: string) => void;
}) {
  const originalInputsComplete =
    isRefinancing &&
    intValue(originalPrincipal) > 0 &&
    intValue(originalTermMonths) > 0 &&
    Boolean(originalStartDate);
  return (
    <>
      <label className="check-row">
        <input checked={isRefinancing} onChange={(event) => onIsRefinancingChange(event.target.checked)} type="checkbox" />
        Refinancing loan (takes over an ongoing loan contract).
      </label>
      {isRefinancing ? (
        <>
          <FieldGrid>
            <MoneyMinorInput
              currency={currency}
              label="Original contractual principal minor units"
              onChange={onOriginalPrincipalChange}
              required
              value={originalPrincipal}
            />
            <TextInput integer label="Original interest bps" onChange={onOriginalRateBpsChange} required value={originalRateBps} />
            <TextInput integer label="Original term months" onChange={onOriginalTermMonthsChange} required value={originalTermMonths} />
            <SelectInput
              label="Original repayment type"
              onChange={onOriginalRepaymentTypeChange}
              options={Object.values(RepaymentTypeEnum)}
              value={originalRepaymentType}
            />
            <TextInput
              integer
              hint="Use 0 except for interest-only then amortizing. Bullet interest-only months are inferred from term."
              label="Original interest-only months"
              onChange={onOriginalInterestOnlyMonthsChange}
              required
              value={originalInterestOnlyMonths}
            />
            <TextInput label="Original loan start date" onChange={onOriginalStartDateChange} required type="date" value={originalStartDate} />
          </FieldGrid>
          {originalInputsComplete ? (
            <OriginalScheduleInformationalViewer
              currency={currency}
              interestRateBps={intValue(originalRateBps)}
              principalMinor={intValue(originalPrincipal)}
              repaymentType={originalRepaymentType}
              startDate={originalStartDate}
              interestOnlyMonths={intValue(originalInterestOnlyMonths)}
              termMonths={intValue(originalTermMonths)}
            />
          ) : null}
        </>
      ) : null}
    </>
  );
}

/** Interest-only months sent with a direct loan: only "interest only then amortizing" uses a chosen value. */
function interestOnlyMonthsPayload(repaymentType: LoanRepaymentType, value: string) {
  return repaymentType === RepaymentTypeEnum.interest_only_then_amortizing ? intValue(value) : 0;
}

function InterestOnlyMonthsInput({
  repaymentType,
  termMonths,
  value,
  onChange
}: {
  repaymentType: LoanRepaymentType;
  termMonths: string;
  value: string;
  onChange: (value: string) => void;
}) {
  if (repaymentType !== RepaymentTypeEnum.interest_only_then_amortizing) return null;
  const term = intValue(termMonths);
  return (
    <TextInput
      integer
      hint={term > 1 ? `Months with interest only before amortizing: 1 to ${term - 1}.` : "Months with interest only before amortizing: at least 1 and less than the term."}
      label="Interest-only months"
      onChange={onChange}
      required
      type="number"
      value={value}
    />
  );
}

// F14 (2026-11-16): equal principal ("Amortizing principal and interest") is closed for new direct
// loans; a loan that already has it keeps it. Originator imports keep their contract's type.
const NEW_DIRECT_REPAYMENT_TYPES = Object.values(RepaymentTypeEnum).filter((value) => value !== RepaymentTypeEnum.amortizing_principal_interest);

// 18.6 (Q08): the four frequencies; a custom schedule is imported as "due date;principal" rows.
type PaymentFrequencyValue = "monthly" | "quarterly" | "half_yearly" | "annual";
const PAYMENT_FREQUENCIES: readonly PaymentFrequencyValue[] = ["monthly", "quarterly", "half_yearly", "annual"];

function penaltyShareBps(value: string): number | undefined {
  const parts = /^(\d{1,3})(?:\.(\d{1,2}))?$/.exec(value.trim());
  if (!parts) return undefined;
  const bps = Number(parts[1] + (parts[2] ?? "").padEnd(2, "0"));
  return bps <= 10_000 ? bps : undefined;
}

// QA 2026-12-07 (owner decision): the borrower success fee of a direct loan (PAY-DEC-006), set in
// the console from 0% to 10% (the limit of the payout), at most 2 decimals; default 2%.
const SUCCESS_FEE_MAX_BPS = 1_000;

function successFeeBps(value: string): number | undefined {
  const parts = /^(\d{1,2})(?:[.,](\d{1,2}))?$/.exec(value.trim());
  if (!parts) return undefined;
  const bps = Number(parts[1] + (parts[2] ?? "").padEnd(2, "0"));
  return bps <= SUCCESS_FEE_MAX_BPS ? bps : undefined;
}

const SUCCESS_FEE_ERROR = "The borrower success fee must be between 0% and 10%, with at most 2 decimals (for example 2 or 2.5).";

function loanEngineTermsError(grace: string, rate: string, shareBps: number | undefined) {
  if (!/^\d+$/.test(grace.trim()) || Number(grace) > 30) return "Grace must be between 0 and 30 business days.";
  if (!/^\d+(\.\d{1,4})?$/.test(rate.trim())) return "Penalty X must be a number with at most 4 decimals, for example 0.05.";
  if (Number(rate) > 1) return "Penalty X must be between 0% and 1% per day.";
  if (shareBps === undefined) return "The investors' share of penalty X must be between 0% and 100%, with at most 2 decimals.";
  return "";
}

function parseCustomScheduleRows(text: string) {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [dueDate = "", principal = ""] = line.split(/[;,\t]/).map((part) => part.trim());
      return { due_date: dueDate, principal_minor: Number.parseInt(principal.replace(/[' ]/g, ""), 10) || 0 };
    });
}

function LoanCreateForm({ defaultBorrowerId, onCreated }: { defaultBorrowerId: string; onCreated?: () => void }) {
  const [borrowerId, setBorrowerId] = useState(defaultBorrowerId);
  const [borrowerQuery, setBorrowerQuery] = useState(defaultBorrowerId);
  const [title, setTitle] = useState("New real-estate backed facility");
  const [summary, setSummary] = useState("Admin-entered investor summary for the loan.");
  const [principal, setPrincipal] = useState(isFixturePreview ? "100000000" : "");
  const [currency, setCurrency] = useState("CHF");
  const [rateBps, setRateBps] = useState("950");
  const [termMonths, setTermMonths] = useState("12");
  const [purpose, setPurpose] = useState<LoanPurpose>(PurposeEnum.bridge_financing);
  const [repaymentType, setRepaymentType] = useState<LoanRepaymentType>(RepaymentTypeEnum.equal_installments);
  const [interestOnlyMonths, setInterestOnlyMonths] = useState("");
  const [collateralType, setCollateralType] = useState<LoanCollateralType>(CollateralTypeEnum.real_estate);
  const [collateralValue, setCollateralValue] = useState(isFixturePreview ? "160000000" : "");
  const [riskRating, setRiskRating] = useState<LoanRiskRating>(RiskRatingEnum.BBB);
  const [loanStartDate, setLoanStartDate] = useState("");
  const [fundingDeadline, setFundingDeadline] = useState("");
  const [minimumSubscriptionBps, setMinimumSubscriptionBps] = useState("5000");
  // 18.6 interest engine: frequency, grace, penalty X and a custom schedule import.
  const [frequency, setFrequency] = useState<PaymentFrequencyValue>("monthly");
  const [graceDays, setGraceDays] = useState("0");
  const [penaltyRate, setPenaltyRate] = useState("0.05");
  const [penaltyInvestorSharePercent, setPenaltyInvestorSharePercent] = useState("100");
  const shareBps = penaltyShareBps(penaltyInvestorSharePercent);
  const [successFeePercent, setSuccessFeePercent] = useState("2");
  const feeBps = successFeeBps(successFeePercent);
  const engineTermsError = loanEngineTermsError(graceDays, penaltyRate, shareBps) || (feeBps === undefined ? SUCCESS_FEE_ERROR : "");
  const [customRows, setCustomRows] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LoansAdminLoansCreate({
    mutation: {
      onSuccess: () => {
        setSuccess("Loan draft was created and schedule validations ran server-side.");
        onCreated?.();
      }
    }
  });

  useEffect(() => {
    setBorrowerId(defaultBorrowerId);
    setBorrowerQuery(defaultBorrowerId);
  }, [defaultBorrowerId]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (engineTermsError || shareBps === undefined || feeBps === undefined) return;
    const data: LoanCreateRequest = {
      borrower_id: borrowerId,
      title,
      investor_summary: summary,
      purpose,
      is_refinancing: false,
      principal_minor: intValue(principal),
      currency,
      interest_rate_bps: intValue(rateBps),
      term_months: intValue(termMonths),
      repayment_type: repaymentType,
      interest_only_months: interestOnlyMonthsPayload(repaymentType, interestOnlyMonths),
      loan_start_date: loanStartDate || undefined,
      funding_deadline: fundingDeadline || undefined,
      collateral_type: collateralType,
      collateral_value_minor: intValue(collateralValue),
      risk_rating: riskRating,
      minimum_subscription_bps: minimumSubscriptionBps ? intValue(minimumSubscriptionBps) : 5000,
      payment_frequency: frequency,
      grace_business_days: intValue(graceDays),
      penalty_daily_rate_percent: penaltyRate.trim(),
      penalty_investor_share_bps: shareBps,
      borrower_success_fee_bps: feeBps,
      ...(repaymentType === RepaymentTypeEnum.custom_schedule
        ? { manual_schedule_rows: parseCustomScheduleRows(customRows) }
        : {})
    };
    if (isFixturePreview) {
      setPreview(`${title} loan draft would be created for ${borrowerId}.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <div className="admin-form-panel">
      <h2>Create loan draft</h2>
      <div className="admin-context-bar">
        <span>Selected borrower</span>
        <strong className="mono">{borrowerId || "No borrower selected"}</strong>
      </div>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <BorrowerLookupInput
            onChange={setBorrowerId}
            onQueryChange={setBorrowerQuery}
            query={borrowerQuery}
            required
            value={borrowerId}
          />
          <TextInput label="Title" onChange={setTitle} required value={title} />
          <MoneyMinorInput currency={currency} label="Financeable principal minor units" onChange={setPrincipal} required value={principal} />
          <TextInput label="Currency" onChange={setCurrency} required value={currency} />
          <TextInput integer label="Interest bps" onChange={setRateBps} required value={rateBps} />
          <TextInput integer label="Term months" onChange={setTermMonths} required value={termMonths} />
          <SelectInput label="Purpose" onChange={setPurpose} options={Object.values(PurposeEnum)} value={purpose} />
          <SelectInput label="Repayment type" onChange={setRepaymentType} options={NEW_DIRECT_REPAYMENT_TYPES} value={repaymentType} />
          <InterestOnlyMonthsInput onChange={setInterestOnlyMonths} repaymentType={repaymentType} termMonths={termMonths} value={interestOnlyMonths} />
          <SelectInput label="Collateral type" onChange={setCollateralType} optionLabel={securityTypeLabel} options={securityTypeOptions()} value={collateralType} />
          <MoneyMinorInput currency={currency} label="Collateral value minor" onChange={setCollateralValue} required value={collateralValue} />
          <SelectInput label="Risk rating" onChange={setRiskRating} options={Object.values(RiskRatingEnum)} value={riskRating} />
          <SelectInput label="Payment frequency" onChange={setFrequency} options={PAYMENT_FREQUENCIES} value={frequency} />
          <TextInput
            hint="Interest starts on the payout day; due dates follow it by the frequency. The schedule is calculated again from the real payout day."
            label="Planned payout day"
            onChange={setLoanStartDate}
            type="date"
            value={loanStartDate}
          />
          <TextInput integer hint="Moves every due date forward by this many business days (standard 0)." label="Grace business days" onChange={setGraceDays} value={graceDays} />
          <TextInput hint="Daily rate from the contract, for example 0.05 (% per day)." label="Penalty X (% per day)" onChange={setPenaltyRate} value={penaltyRate} />
          <TextInput hint="The rest of penalty X goes to Garanta." label="Investors' share of penalty X (%)" onChange={setPenaltyInvestorSharePercent} value={penaltyInvestorSharePercent} />
          <TextInput hint="Taken from the payout to the borrower and booked as revenue (PAY-DEC-006). 0% to 10%; standard 2%." label="Borrower success fee (%)" onChange={setSuccessFeePercent} value={successFeePercent} />
          <TextInput hint="Last inclusive subscription date; at most 50 days including today. Funding resolves automatically using the published minimum." label="Funding deadline" onChange={setFundingDeadline} type="date" value={fundingDeadline} />
          <TextInput
            integer
            hint="If subscriptions reach this share of the principal by the deadline, the loan closes at the subscribed amount; below it, the campaign is cancelled and refunded."
            label="Minimum subscription bps"
            onChange={setMinimumSubscriptionBps}
            value={minimumSubscriptionBps}
          />
        </FieldGrid>
        <Banner tone="neutral" title="Existing-loan acquisitions use Loan Originator claims">
          New refinancing products are disabled. Import an existing performing final-borrower claim through the Loan Originator workflow instead.
        </Banner>
        {repaymentType === RepaymentTypeEnum.custom_schedule ? (
          <TextAreaInput
            hint="One row per installment: due date and principal in minor units, separated by a semicolon (2027-01-15;90000). The server calculates the interest and checks the rows."
            label="Custom schedule rows"
            onChange={setCustomRows}
            required
            rows={6}
            value={customRows}
          />
        ) : null}
        <TextAreaInput label="Investor summary" onChange={setSummary} required value={summary} />
        {engineTermsError ? <Banner tone="bad" title="Check the loan terms">{engineTermsError}</Banner> : null}
        <ActionFooter disabled={Boolean(engineTermsError)} mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Create loan draft" />
      </form>
    </div>
  );
}

function LoanEditForm({ loan, onSaved }: { loan: Loan; onSaved?: () => void }) {
  const [title, setTitle] = useState(loan.title);
  const [summary, setSummary] = useState(loan.investor_summary);
  const [principal, setPrincipal] = useState(String(loan.principal_minor));
  const [isRefinancing, setIsRefinancing] = useState(loan.is_refinancing);
  const [originalPrincipal, setOriginalPrincipal] = useState(
    loan.is_refinancing ? String(loan.original_principal_minor) : ""
  );
  const [originalRateBps, setOriginalRateBps] = useState(
    loan.original_interest_rate_bps === null ? "" : String(loan.original_interest_rate_bps)
  );
  const [originalTermMonths, setOriginalTermMonths] = useState(
    loan.original_term_months === null ? "" : String(loan.original_term_months)
  );
  const [originalRepaymentType, setOriginalRepaymentType] = useState<LoanRepaymentType>(
    (loan.original_repayment_type ?? RepaymentTypeEnum.equal_installments) as LoanRepaymentType
  );
  const [originalInterestOnlyMonths, setOriginalInterestOnlyMonths] = useState(
    loan.original_interest_only_months === null ? "0" : String(loan.original_interest_only_months)
  );
  const [originalStartDate, setOriginalStartDate] = useState(loan.original_loan_start_date ?? "");
  const [rateBps, setRateBps] = useState(String(loan.interest_rate_bps));
  const [termMonths, setTermMonths] = useState(String(loan.term_months));
  const [purpose, setPurpose] = useState<LoanPurpose>(loan.purpose as LoanPurpose);
  const [repaymentType, setRepaymentType] = useState<LoanRepaymentType>(loan.repayment_type as LoanRepaymentType);
  const [interestOnlyMonths, setInterestOnlyMonths] = useState(
    loan.repayment_type === RepaymentTypeEnum.interest_only_then_amortizing ? String(loan.interest_only_months) : ""
  );
  const [collateralType, setCollateralType] = useState<LoanCollateralType>(loan.collateral_type as LoanCollateralType);
  const [collateralValue, setCollateralValue] = useState(String(loan.collateral_value_minor));
  const [riskRating, setRiskRating] = useState<LoanRiskRating>(loan.risk_rating as LoanRiskRating);
  const [loanStartDate, setLoanStartDate] = useState(loan.loan_start_date);
  const [fundingDeadline, setFundingDeadline] = useState(loan.funding_deadline);
  const [minimumSubscriptionBps, setMinimumSubscriptionBps] = useState(
    String(loan.minimum_subscription_bps ?? 5000)
  );
  // QA 2026-12-04: the 18.6 terms of "Create loan draft" (frequency, grace, penalty X and its
  // share) were not in this form, so they could not be read or corrected after the creation.
  // The server changes them only while the loan is a draft.
  const engineLoan = isEngineLoan(loan);
  const draft = loan.status === "draft";
  const [frequency, setFrequency] = useState<PaymentFrequencyValue>((loan.payment_frequency || "monthly") as PaymentFrequencyValue);
  const [graceDays, setGraceDays] = useState(String(loan.grace_business_days ?? 0));
  const [penaltyRate, setPenaltyRate] = useState(decimalText(loan.penalty_daily_rate_percent));
  const [penaltyInvestorSharePercent, setPenaltyInvestorSharePercent] = useState(
    decimalText(String((loan.penalty_investor_share_bps ?? 10_000) / 100))
  );
  const shareBps = penaltyShareBps(penaltyInvestorSharePercent);
  // QA 2026-12-07: the borrower success fee, editable while the loan is a draft.
  // A stored fee outside the form range (the server accepts up to 100%) does not stop other changes.
  const storedFeePercent = decimalText(String(loan.borrower_success_fee_bps / 100));
  const [successFeePercent, setSuccessFeePercent] = useState(storedFeePercent);
  const feeBps = successFeeBps(successFeePercent);
  const feeEdited = draft && successFeePercent.trim() !== storedFeePercent;
  const engineTermsError =
    (engineLoan && draft ? loanEngineTermsError(graceDays, penaltyRate, shareBps) : "") ||
    (feeEdited && feeBps === undefined ? SUCCESS_FEE_ERROR : "");
  const [investorMessage, setInvestorMessage] = useState("");
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LoansAdminLoansPartialUpdate({
    mutation: {
      onSuccess: () => {
        setSuccess("Loan changes were saved.");
        onSaved?.();
      }
    }
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (engineTermsError) return;
    const data: PatchedLoanUpdateRequest = {
      title,
      investor_summary: summary,
      purpose,
      is_refinancing: isRefinancing,
      ...(isRefinancing
        ? {
            original_principal_minor: intValue(originalPrincipal),
            original_interest_rate_bps: intValue(originalRateBps),
            original_term_months: intValue(originalTermMonths),
            original_repayment_type: originalRepaymentType,
            original_interest_only_months: intValue(originalInterestOnlyMonths),
            original_loan_start_date: originalStartDate
          }
        : {}),
      principal_minor: intValue(principal),
      interest_rate_bps: intValue(rateBps),
      term_months: intValue(termMonths),
      repayment_type: repaymentType,
      // Leave the stored value alone unless this type uses it or a stale value must be cleared.
      ...(repaymentType === RepaymentTypeEnum.interest_only_then_amortizing || (
        repaymentType !== RepaymentTypeEnum.interest_only_then_bullet && loan.interest_only_months !== 0
      )
        ? { interest_only_months: interestOnlyMonthsPayload(repaymentType, interestOnlyMonths) }
        : {}),
      loan_start_date: loanStartDate,
      funding_deadline: fundingDeadline || undefined,
      ...(loan.status === "draft"
        ? { minimum_subscription_bps: intValue(minimumSubscriptionBps) }
        : {}),
      ...(engineLoan && draft
        ? {
            payment_frequency: frequency,
            grace_business_days: intValue(graceDays),
            penalty_daily_rate_percent: penaltyRate.trim(),
            penalty_investor_share_bps: shareBps
          }
        : {}),
      ...(feeEdited && feeBps !== undefined && feeBps !== loan.borrower_success_fee_bps ? { borrower_success_fee_bps: feeBps } : {}),
      collateral_type: collateralType,
      collateral_value_minor: intValue(collateralValue),
      risk_rating: riskRating,
      investor_message: investorMessage,
      note
    };
    if (isFixturePreview) {
      setPreview(`${title} loan record would be updated.`);
      return;
    }
    mutation.mutate({ loanId: loan.id, data });
  }

  return (
    <div className="admin-form-panel">
      <form className="admin-action-form" onSubmit={submit}>
        <div className="admin-context-bar">
          <span>Loan ID</span>
          <code>{loan.id}</code>
          <Chip tone={statusTone(loan.status)}>{labelize(loan.status)}</Chip>
          <span>Committed <Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /></span>
        </div>
        {loan.committed_principal_minor > 0 ? (
          <Banner tone="warn" title="Committed investments exist">
            Published principal and minimum subscription are frozen. Use Resolve funding deadline
            after expiry; the deterministic resolver alone may reduce principal to the subscribed
            amount when the disclosed threshold is met.
          </Banner>
        ) : null}
        <FieldGrid>
          <TextInput label="Title" onChange={setTitle} required value={title} />
          <MoneyMinorInput
            currency={loan.currency}
            hint={
              loan.status === "draft"
                ? "Editable until publication."
                : "Frozen at publication. Only deterministic funding close may reduce it to the subscribed amount."
            }
            label="Financeable principal minor units"
            onChange={setPrincipal}
            readOnly={loan.status !== "draft"}
            required
            value={principal}
          />
          <TextInput integer label="Interest bps" onChange={setRateBps} required value={rateBps} />
          <TextInput integer label="Term months" onChange={setTermMonths} required value={termMonths} />
          <SelectInput label="Purpose" onChange={setPurpose} options={Object.values(PurposeEnum)} value={purpose} />
          <SelectInput label="Repayment type" onChange={setRepaymentType} options={loan.repayment_type === RepaymentTypeEnum.amortizing_principal_interest ? Object.values(RepaymentTypeEnum) : NEW_DIRECT_REPAYMENT_TYPES} value={repaymentType} />
          <InterestOnlyMonthsInput onChange={setInterestOnlyMonths} repaymentType={repaymentType} termMonths={termMonths} value={interestOnlyMonths} />
          <SelectInput label="Collateral type" onChange={setCollateralType} optionLabel={securityTypeLabel} options={securityTypeOptions(loan.collateral_type)} value={collateralType} />
          <MoneyMinorInput currency={loan.currency} label="Collateral value minor" onChange={setCollateralValue} required value={collateralValue} />
          <SelectInput label="Risk rating" onChange={setRiskRating} options={Object.values(RiskRatingEnum)} value={riskRating} />
          <TextInput
            hint={engineLoan ? "Installments follow the agreed payment schedule from the payout date." : "First installment: one month after loan start date."}
            label="Loan start date"
            onChange={setLoanStartDate}
            type="date"
            value={loanStartDate}
          />
          {/* QA 2026-12-04: a loan always has a funding deadline; an emptied date was not sent and
              the old date stayed with no message. */}
          <TextInput hint="Last inclusive subscription date; at most 50 days including today. Published funding terms cannot be extended." label="Funding deadline" onChange={setFundingDeadline} readOnly={!draft} required={Boolean(loan.funding_deadline)} type="date" value={fundingDeadline ?? ""} />
          <TextInput
            hint={
              loan.status === "draft"
                ? "Editable until publication. Publishing discloses and permanently freezes this threshold. At the deadline, it automatically decides whether the loan closes or is cancelled and refunded."
                : "Frozen at publication. At the deadline, this disclosed percentage automatically decides whether the loan closes or is cancelled and refunded."
            }
            label="Minimum subscription bps"
            onChange={setMinimumSubscriptionBps}
            readOnly={loan.status !== "draft"}
            value={minimumSubscriptionBps}
          />
          <TextInput
            hint={
              draft
                ? "Taken from the payout to the borrower and booked as revenue (PAY-DEC-006). 0% to 10%; standard 2%. Editable until publication."
                : "Frozen at publication. The payout uses this fee by default."
            }
            label="Borrower success fee (%)"
            onChange={setSuccessFeePercent}
            readOnly={!draft}
            value={successFeePercent}
          />
          {engineLoan ? (
            <>
              <SelectInput
                disabled={!draft}
                hint={draft ? "Editable until publication. A new frequency calculates the schedule again." : "Frozen at publication."}
                label="Payment frequency"
                onChange={setFrequency}
                options={PAYMENT_FREQUENCIES}
                value={frequency}
              />
              <TextInput
                integer
                hint={draft ? "Moves every due date forward by this many business days (standard 0)." : "Frozen at publication."}
                label="Grace business days"
                onChange={setGraceDays}
                readOnly={!draft}
                required
                value={graceDays}
              />
              <TextInput
                hint={draft ? "Daily rate from the contract, for example 0.05 (% per day)." : "Frozen at publication."}
                label="Penalty X (% per day)"
                onChange={setPenaltyRate}
                readOnly={!draft}
                required
                value={penaltyRate}
              />
              <TextInput
                hint={draft ? "The rest of penalty X goes to Garanta." : "Frozen at publication."}
                label="Investors' share of penalty X (%)"
                onChange={setPenaltyInvestorSharePercent}
                readOnly={!draft}
                required
                value={penaltyInvestorSharePercent}
              />
            </>
          ) : null}
        </FieldGrid>
        <RefinancingFields
          currency={loan.currency}
          isRefinancing={isRefinancing}
          onIsRefinancingChange={setIsRefinancing}
          onOriginalPrincipalChange={setOriginalPrincipal}
          onOriginalRateBpsChange={setOriginalRateBps}
          onOriginalRepaymentTypeChange={setOriginalRepaymentType}
          onOriginalInterestOnlyMonthsChange={setOriginalInterestOnlyMonths}
          onOriginalStartDateChange={setOriginalStartDate}
          onOriginalTermMonthsChange={setOriginalTermMonths}
          originalInterestOnlyMonths={originalInterestOnlyMonths}
          originalPrincipal={originalPrincipal}
          originalRateBps={originalRateBps}
          originalRepaymentType={originalRepaymentType}
          originalStartDate={originalStartDate}
          originalTermMonths={originalTermMonths}
        />
        <TextAreaInput label="Investor summary" onChange={setSummary} required value={summary} />
        <TextAreaInput
          hint="Required when lowering principal after committed investments exist."
          label="Investor message"
          onChange={setInvestorMessage}
          value={investorMessage}
        />
        <TextAreaInput label="Admin note" onChange={setNote} value={note} />
        {/* Beside the button that it stops, so the reason is on screen at the end of the form. */}
        {engineTermsError ? <Banner tone="bad" title="Check the loan terms">{engineTermsError}</Banner> : null}
        <ActionFooter disabled={Boolean(engineTermsError)} mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Save loan changes" />
      </form>
    </div>
  );
}

type ManageLoanActionId =
  | "late_payments"
  | "publish"
  | "coming_soon"
  | "securities"
  | "cancel"
  | "expiry"
  | "release"
  | "disburse"
  | "servicing"
  | "recovery"
  | "status_days"
  | "terminate"
  | "recovery_stages"
  | "credit_checks"
  | "schedule"
  | "history"
  | "note";

const MANAGE_LOAN_ACTIONS: Array<{
  id: ManageLoanActionId;
  title: string;
  description: string;
  statuses: string[];
  danger?: boolean;
  // 18.6: actions that apply only to loans with (or without) the interest engine.
  when?: (loan: Loan) => boolean;
}> = [
  {
    id: "publish",
    title: "Publish loan",
    description: "Put this draft live on the primary market so investors can place orders.",
    statuses: ["draft"]
  },
  {
    id: "securities",
    title: "Securities",
    description:
      "Record each security of the loan on its own: asset or right, owner or guarantor, rank, status, value and valuation, or the scope and limit of a guarantee (U33-DEC-21).",
    statuses: ["draft", "published", "funded", "active", "late", "defaulted", "repaid", "written_off"]
  },
  {
    id: "coming_soon",
    title: "Show as Coming soon",
    description:
      "Show this draft to investors and on the website before it opens, with the planned opening date. Nothing can be invested until you publish it (U33-DEC-17).",
    statuses: ["draft"]
  },
  {
    id: "cancel",
    title: "Cancel funding",
    description:
      "Stop the campaign before close: reserved balances are released and pending orders close as not invested.",
    statuses: ["published"],
    danger: true
  },
  {
    id: "expiry",
    title: "Resolve funding deadline",
    description:
      "Apply the stored minimum automatically: close at the subscribed amount, or cancel and refund below the minimum. Failed resolutions can be retried after the cause is fixed.",
    statuses: ["published", "funding_close_failed"]
  },
  {
    id: "release",
    title: "Release an order's balance",
    description:
      "Return one allocated order's reserved balance to its investor without touching the rest of the campaign.",
    statuses: ["published"],
    danger: true
  },
  {
    id: "disburse",
    title: "Borrower disbursement",
    description:
      "Record the external payout of the funded principal, less the BANXUM success fee, to the borrower.",
    statuses: ["funded"]
  },
  {
    id: "servicing",
    title: "Record borrower repayment",
    description:
      "Declare a matched incoming borrower payment against the next due installment, or record a repayment in advance with a schedule preview.",
    statuses: ["active", "late"],
    when: (loan) => !isEngineLoan(loan)
  },
  {
    id: "servicing",
    title: "Record a borrower payment",
    description:
      "18.6: any amount with its value date. The server pays expenses, penalty X, interest and principal in the loan's order; money beyond everything due repays principal early and recalculates the next installments.",
    statuses: ["active", "late", "defaulted"],
    when: (loan) => isEngineLoan(loan)
  },
  {
    id: "late_payments",
    title: "Late payments and Default",
    description:
      "Status (Pending, Due, Late, Default), penalty X and expenses owed, recovery expenses, and the Default declaration (never automatic).",
    statuses: ["active", "late", "defaulted"]
  },
  {
    id: "recovery",
    title: "Record a recovery payment",
    description:
      "For a defaulted loan: record recovered funds and distribute them to lenders through the recovery waterfall.",
    statuses: ["defaulted"],
    danger: true,
    when: (loan) => !isEngineLoan(loan)
  },
  {
    id: "status_days",
    title: "Late and default days",
    description:
      "Use the contract's own days for Late and Default, or the platform days (U33-DEC-09: Late from day 15, Default from day 60).",
    statuses: ["draft", "published", "funded", "active", "late"]
  },
  {
    id: "terminate",
    title: "Record contract termination",
    description:
      "Record the date the loan contract was terminated. The status does not change; lenders see the date on their investment.",
    statuses: ["late", "defaulted"],
    danger: true
  },
  {
    id: "credit_checks",
    title: "Checks & updates",
    description:
      "Record each check with its result, source and date, and how the loan is followed. Shown in the credit file (U33-DEC-20).",
    statuses: ["draft", "published", "funded", "active", "late", "defaulted", "repaid", "written_off"]
  },
  {
    id: "recovery_stages",
    title: "Recovery stages",
    description:
      "Record what was done with its real date and, when it is known, what comes next. Lenders see the stages on their investment (U33-DEC-22).",
    statuses: ["late", "defaulted", "written_off"]
  },
  {
    // QA 2026-12-04: after publication the schedule was visible on the investor page only.
    id: "schedule",
    title: "Repayment schedule",
    description:
      "The current schedule of the loan: each instalment with its due date, principal, interest, what is paid and what is open.",
    statuses: ["draft", "published", "funding_close_failed", "funded", "active", "late", "defaulted", "repaid", "written_off", "cancelled"]
  },
  {
    id: "history",
    title: "Loan history",
    description:
      "Every recorded change of the loan, newest first: status changes, publication and funding, late and default days, termination, Coming soon, securities, checks and recovery stages, with who did it and the reason.",
    statuses: ["draft", "published", "funding_close_failed", "funded", "active", "late", "defaulted", "repaid", "written_off", "cancelled"]
  },
  {
    id: "note",
    title: "Publish a loan note",
    description:
      "Tell lenders about a material change: a public note on the loan page, an email to current lenders, or both.",
    // Backend rule: public notes and investor emails only for portfolio loans.
    statuses: ["funded", "active", "late", "defaulted", "repaid", "written_off"]
  }
];

type LoanNoteChannel = "public" | "email" | "both";

const loanNoteChannels: Array<{ id: LoanNoteChannel; label: string }> = [
  { id: "public", label: "Public note on the loan page only" },
  { id: "email", label: "Email to current lenders only" },
  { id: "both", label: "Public note and email" }
];

const loanNoteTypes = [NoteTypeEnum.public_update, NoteTypeEnum.default_update, NoteTypeEnum.recovery_update] as const;

function LoanScheduleReadonlyReview({
  loan,
  rows,
  loading,
  error
}: {
  loan: Loan;
  rows: LoanInstallment[];
  loading: boolean;
  error: unknown;
}) {
  let cumulativePrincipal = 0;
  const totals = rows.reduce(
    (acc, row) => {
      acc.principal += row.principal_minor;
      acc.interest += row.interest_minor;
      acc.total += row.total_minor;
      return acc;
    },
    { principal: 0, interest: 0, total: 0 }
  );
  const scheduleMatchesFinanceable = totals.principal === loan.principal_minor;

  return (
    <div className="admin-schedule-review">
      <div className="admin-subsection-header">
        <div>
          <h4>Repayment schedule review</h4>
          <p className="muted">
            Review the server-generated repayment schedule before publishing. The schedule is derived from the
            financeable principal.
          </p>
        </div>
        <div className="admin-schedule-summary">
          <Chip tone="neutral">Version {loan.schedule_version}</Chip>
          <Chip tone="neutral">{labelize(loan.repayment_type)}</Chip>
          <Chip tone="neutral">{loan.term_months} instalments</Chip>
        </div>
      </div>

      <div className="admin-schedule-metrics">
        <div className="admin-schedule-metric emphasis">
          <span>Financeable principal</span>
          <strong><Money amountMinor={loan.principal_minor} currency={loan.currency} /></strong>
        </div>
        <div className="admin-schedule-metric">
          <span>Scheduled principal</span>
          <strong><Money amountMinor={totals.principal} currency={loan.currency} /></strong>
        </div>
        <div className="admin-schedule-metric">
          <span>Scheduled interest</span>
          <strong><Money amountMinor={totals.interest} currency={loan.currency} /></strong>
        </div>
        <div className="admin-schedule-metric">
          <span>Total payments</span>
          <strong><Money amountMinor={totals.total} currency={loan.currency} /></strong>
        </div>
      </div>

      {loading ? <Banner tone="info" title="Loading schedule">Fetching the current server-generated schedule.</Banner> : null}
      {error ? <Banner tone="bad" title="Schedule unavailable">{errorMessage(error)}</Banner> : null}
      {!loading && !error && rows.length === 0 ? (
        <Banner tone="bad" title="No schedule rows">The loan has no current schedule rows. Publishing is blocked until a schedule exists.</Banner>
      ) : null}
      {!loading && !error && rows.length > 0 && !scheduleMatchesFinanceable ? (
        <Banner tone="bad" title="Schedule principal mismatch">
          The scheduled principal must equal the financeable principal before publishing.
        </Banner>
      ) : null}
      {!loading && !error && rows.length > 0 && scheduleMatchesFinanceable ? (
        <Banner tone="ok" title="Schedule reconciles">
          The scheduled principal equals the financeable principal.
        </Banner>
      ) : null}

      {rows.length ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table admin-schedule-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Due date</th>
                <th className="num">Instalment</th>
                <th className="num">Principal</th>
                <th className="num">Interest</th>
                <th className="num">Outstanding after</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                cumulativePrincipal += row.principal_minor;
                const outstandingAfter = Math.max(0, totals.principal - cumulativePrincipal);
                return (
                  <tr key={row.id}>
                    <td>{row.installment_number}</td>
                    <td>{formatDate(row.due_date)}</td>
                    <td className="num"><Money amountMinor={row.total_minor} currency={loan.currency} /></td>
                    <td className="num"><Money amountMinor={row.principal_minor} currency={loan.currency} /></td>
                    <td className="num"><Money amountMinor={row.interest_minor} currency={loan.currency} /></td>
                    <td className="num"><Money amountMinor={outstandingAfter} currency={loan.currency} /></td>
                    <td>{row.admin_overridden ? <Chip tone="warn">Manual</Chip> : <Chip tone="neutral">Generated</Chip>}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot className="schedule-totals">
              <tr>
                <th colSpan={2}>Totals</th>
                <th className="num"><Money amountMinor={totals.total} currency={loan.currency} /></th>
                <th className="num"><Money amountMinor={totals.principal} currency={loan.currency} /></th>
                <th className="num"><Money amountMinor={totals.interest} currency={loan.currency} /></th>
                <th />
                <th />
              </tr>
            </tfoot>
          </table>
        </div>
      ) : null}
    </div>
  );
}

/**
 * QA 2026-12-04: the current repayment schedule of a loan in Manage, for every status (before,
 * the admin saw it in "Publish loan" only). Read-only: the amounts of each instalment, what the
 * borrower paid and what is open, with the status and the payment date.
 */
function LoanScheduleView({ loan, rows, loading, error }: { loan: Loan; rows: LoanInstallment[]; loading: boolean; error: unknown }) {
  const sum = (pick: (row: LoanInstallment) => number) => rows.reduce((total, row) => total + pick(row), 0);
  const paidMinor = (row: LoanInstallment) => (row.paid_principal_minor ?? 0) + (row.paid_interest_minor ?? 0);
  const statusTones: Record<string, Tone> = { paid: "ok", overdue: "bad", late: "bad", due: "warn", partially_paid: "warn" };
  return (
    <div className="admin-schedule-review">
      <div className="admin-subsection-header">
        <div>
          <h4>Repayment schedule</h4>
          <p className="muted">Paid and open amounts include principal and interest only. They exclude expenses and penalties. All amounts are in {loan.currency}.</p>
        </div>
        <div className="admin-schedule-summary">
          <Chip tone="neutral">Version {loan.schedule_version}</Chip>
          <Chip tone="neutral">{labelize(loan.repayment_type)}</Chip>
          <Chip tone="neutral">{rows.length} rows</Chip>
        </div>
      </div>
      {loading ? <Banner tone="info" title="Loading schedule">Fetching the current schedule.</Banner> : null}
      {error ? <Banner tone="bad" title="Schedule unavailable">{errorMessage(error)}</Banner> : null}
      {!loading && !error && rows.length === 0 ? <Empty icon="clock" title="No schedule rows">This loan has no schedule yet.</Empty> : null}
      {rows.length ? (
        <>
          <div className="admin-schedule-metrics four">
            <div className="admin-schedule-metric emphasis">
              <span>Scheduled principal</span>
              <strong><Money amountMinor={sum((row) => row.principal_minor)} currency={loan.currency} /></strong>
            </div>
            <div className="admin-schedule-metric">
              <span>Scheduled interest</span>
              <strong><Money amountMinor={sum((row) => row.interest_minor)} currency={loan.currency} /></strong>
            </div>
            <div className="admin-schedule-metric">
              <span>Paid</span>
              <strong><Money amountMinor={sum(paidMinor)} currency={loan.currency} /></strong>
            </div>
            <div className="admin-schedule-metric">
              <span>Open</span>
              <strong><Money amountMinor={sum((row) => row.outstanding_total_minor ?? 0)} currency={loan.currency} /></strong>
            </div>
          </div>
          <div aria-label="Repayment schedule columns" className="table-wrap admin-table-wrap" role="region" tabIndex={0}>
            <table aria-label="Repayment schedule" className="admin-table admin-schedule-table fit">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Due date</th>
                  <th className="num">Principal</th>
                  <th className="num">Interest</th>
                  <th className="num">Paid</th>
                  <th className="num">Open</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    {/* A row that is not a plain instalment (for example a repayment in advance) keeps its label. */}
                    <td>{row.label && !/^instal+ment \d+$/i.test(row.label) ? row.label : row.installment_number}</td>
                    <td>
                      {formatDate(row.due_date)}
                      {row.original_due_date && row.original_due_date !== row.due_date ? <span className="muted"> (was {formatDate(row.original_due_date)})</span> : null}
                    </td>
                    <td className="num"><Money amountMinor={row.principal_minor} currency={loan.currency} showCurrency={false} /></td>
                    <td className="num"><Money amountMinor={row.interest_minor} currency={loan.currency} showCurrency={false} /></td>
                    <td className="num"><Money amountMinor={paidMinor(row)} currency={loan.currency} showCurrency={false} /></td>
                    <td className="num"><Money amountMinor={row.outstanding_total_minor ?? 0} currency={loan.currency} showCurrency={false} /></td>
                    <td>
                      <Chip tone={statusTones[row.status] ?? "neutral"}>{labelize(row.status || (row.is_paid ? "paid" : "scheduled"))}</Chip>
                      {row.payment_date ? <span className="muted"> {formatDate(row.payment_date)}</span> : null}
                      {row.days_past_due > 0 && !row.is_paid ? <span className="muted"> {row.days_past_due} {row.days_past_due === 1 ? "day" : "days"} past due</span> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th colSpan={2} scope="row">Total</th>
                  {[sum((row) => row.principal_minor), sum((row) => row.interest_minor), sum(paidMinor), sum((row) => row.outstanding_total_minor ?? 0)].map((amount, index) => (
                    <td className="num" key={index}><Money amountMinor={amount} currency={loan.currency} showCurrency={false} /></td>
                  ))}
                  <td />
                </tr>
              </tfoot>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}

function OriginalScheduleReview({
  loan,
  rows,
  loading,
  error,
  paidInstallmentNumbers,
  onTogglePaidInstallment
}: {
  loan: Loan;
  rows: OriginalLoanScheduleRow[];
  loading: boolean;
  error: unknown;
  paidInstallmentNumbers: number[];
  onTogglePaidInstallment: (installmentNumber: number) => void;
}) {
  const businessDate = useAdminBusinessDate();
  const paidSet = new Set(paidInstallmentNumbers);
  const totals = rows.reduce(
    (acc, row) => {
      acc.principal += row.principal_minor;
      acc.interest += row.interest_minor;
      acc.total += row.total_minor;
      if (paidSet.has(row.installment_number)) {
        acc.paidPrincipal += row.principal_minor;
        acc.paidInterest += row.interest_minor;
      }
      return acc;
    },
    { principal: 0, interest: 0, total: 0, paidPrincipal: 0, paidInterest: 0 }
  );
  const remainingOutstanding = loan.original_principal_minor - totals.paidPrincipal;
  const overFinanced = loan.principal_minor > remainingOutstanding;
  const underFinanced = loan.principal_minor < remainingOutstanding;
  const selectedPaidCount = paidInstallmentNumbers.length;

  return (
    <div className="admin-schedule-review">
      <div className="admin-subsection-header">
        <div>
          <h4>Original loan schedule review</h4>
          <p className="muted">
            This refinancing loan takes over an ongoing contract. Mark the original installments the borrower has
            already paid to the original lender; they reduce the remaining outstanding that BANXUM finances.
          </p>
        </div>
        <div className="admin-schedule-summary">
          <Chip tone="neutral">{rows.length || loan.original_term_months || 0} instalments</Chip>
          <Chip tone="neutral">{formatRateBps(loan.original_interest_rate_bps ?? 0)}</Chip>
          {loan.original_repayment_type ? <Chip tone="neutral">{labelize(loan.original_repayment_type)}</Chip> : null}
          {loan.original_interest_only_months ? <Chip tone="neutral">{loan.original_interest_only_months} IO months</Chip> : null}
          {loan.original_loan_start_date ? <Chip tone="neutral">Started {formatDate(loan.original_loan_start_date)}</Chip> : null}
        </div>
      </div>

      <div className="admin-schedule-metrics">
        <div className="admin-schedule-metric">
          <span>Original principal</span>
          <strong><Money amountMinor={loan.original_principal_minor} currency={loan.currency} /></strong>
        </div>
        <div className="admin-schedule-metric">
          <span>Paid before publication</span>
          <strong><Money amountMinor={totals.paidPrincipal} currency={loan.currency} /></strong>
          <small>
            {selectedPaidCount} instalment{selectedPaidCount === 1 ? "" : "s"} selected
            {totals.paidInterest > 0 ? `, ${formatMoneyMinor(totals.paidInterest, loan.currency)} interest` : ""}
          </small>
        </div>
        <div className="admin-schedule-metric emphasis">
          <span>Remaining outstanding</span>
          <strong><Money amountMinor={remainingOutstanding} currency={loan.currency} /></strong>
        </div>
        <div className="admin-schedule-metric emphasis">
          <span>Financeable principal</span>
          <strong><Money amountMinor={loan.principal_minor} currency={loan.currency} /></strong>
        </div>
      </div>

      {loading ? <Banner tone="info" title="Loading original schedule">Fetching the computed original loan schedule.</Banner> : null}
      {error ? <Banner tone="bad" title="Original schedule unavailable">{errorMessage(error)}</Banner> : null}
      {!loading && !error && rows.length === 0 ? (
        <Banner tone="bad" title="No original schedule rows">
          The original loan schedule could not be computed. Check the original principal, interest, term and start
          date on the loan before publishing.
        </Banner>
      ) : null}
      {!loading && !error && rows.length > 0 && overFinanced ? (
        <Banner tone="bad" title="Financeable principal exceeds remaining outstanding">
          The financeable principal is larger than the remaining outstanding of the original schedule. Reduce the
          financeable amount or adjust the paid installment selections before publishing.
        </Banner>
      ) : null}
      {!loading && !error && rows.length > 0 && underFinanced ? (
        <Banner tone="info" title="Financing less than the remaining outstanding">
          The financeable principal is below the remaining outstanding of the original schedule. This is allowed;
          the difference stays with the original lender and is not financed on BANXUM.
        </Banner>
      ) : null}
      {!loading && !error && rows.length > 0 && !overFinanced && !underFinanced ? (
        <Banner tone="ok" title="Schedule reconciles">
          The financeable principal equals the remaining outstanding of the original schedule.
        </Banner>
      ) : null}

      {rows.length ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table admin-schedule-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Due date</th>
                <th>Paid</th>
                <th className="num">Instalment</th>
                <th className="num">Principal</th>
                <th className="num">Interest</th>
                <th className="num">Outstanding after</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const canMarkPaid = isPastBusinessDate(row.due_date, businessDate);
                return (
                  <tr key={row.installment_number}>
                    <td>{row.installment_number}</td>
                    <td>{formatDate(row.due_date)}</td>
                    <td>
                      <label className="admin-checkbox-line compact">
                        <input
                          aria-label={`Mark original installment ${row.installment_number} paid before publication`}
                          checked={paidSet.has(row.installment_number)}
                          disabled={!canMarkPaid}
                          onChange={() => onTogglePaidInstallment(row.installment_number)}
                          type="checkbox"
                        />
                        <span>{canMarkPaid ? "Paid" : "Future"}</span>
                      </label>
                    </td>
                    <td className="num"><Money amountMinor={row.total_minor} currency={loan.currency} /></td>
                    <td className="num"><Money amountMinor={row.principal_minor} currency={loan.currency} /></td>
                    <td className="num"><Money amountMinor={row.interest_minor} currency={loan.currency} /></td>
                    <td className="num"><Money amountMinor={row.outstanding_after_minor} currency={loan.currency} /></td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot className="schedule-totals">
              <tr>
                <th colSpan={2}>Totals</th>
                <th>{selectedPaidCount} selected</th>
                <th className="num"><Money amountMinor={totals.total} currency={loan.currency} /></th>
                <th className="num"><Money amountMinor={totals.principal} currency={loan.currency} /></th>
                <th className="num"><Money amountMinor={totals.interest} currency={loan.currency} /></th>
                <th />
              </tr>
            </tfoot>
          </table>
        </div>
      ) : null}
    </div>
  );
}

function ManageLoanModal({
  loan,
  action: actionProp,
  onActionChange,
  onChanged,
  onClose
}: {
  loan: Loan;
  /** Chosen action when the parent keeps it (in the URL); otherwise local state. */
  action?: ManageLoanActionId | null;
  onActionChange?: (action: ManageLoanActionId | null) => void;
  onChanged: () => void;
  onClose: () => void;
}) {
  const businessDate = useAdminBusinessDate();
  const [localAction, setLocalAction] = useState<ManageLoanActionId | null>(null);
  const requestedAction = actionProp !== undefined ? actionProp : localAction;
  const setAction = (next: ManageLoanActionId | null) => {
    if (onActionChange) onActionChange(next);
    else setLocalAction(next);
  };
  const [noteChannel, setNoteChannel] = useState<LoanNoteChannel>("public");
  const [noteType, setNoteType] = useState<(typeof loanNoteTypes)[number]>(
    loan.status === "defaulted" || loan.status === "written_off" ? NoteTypeEnum.default_update : NoteTypeEnum.public_update
  );
  const [noteTitle, setNoteTitle] = useState("");
  const [noteBody, setNoteBody] = useState("");
  const [noteEvidence, setNoteEvidence] = useState("");
  // An action from the URL only opens when it is valid for the loan's status.
  const action = requestedAction && MANAGE_LOAN_ACTIONS.some(
    (item) =>
      item.id === requestedAction && item.statuses.includes(loan.status) && (item.when?.(loan) ?? true)
  )
    ? requestedAction
    : null;
  const [note, setNote] = useState("");
  const [cancelReason, setCancelReason] = useState("Campaign cancelled before funding close.");
  const [cancelInvestorMessage, setCancelInvestorMessage] = useState(
    "The campaign was cancelled before funding close. Any reserved balance has been released to your BANXUM account."
  );
  const [expiryAsOfDate, setExpiryAsOfDate] = useState(businessDate);
  const [expiryReason, setExpiryReason] = useState("");
  const [expiryInvestorMessage, setExpiryInvestorMessage] = useState("");
  const [scanSelectedOnly, setScanSelectedOnly] = useState(true);
  const [orderId, setOrderId] = useState("");
  const [orderQuery, setOrderQuery] = useState("");
  // QA 2026-12-04: the order that the admin selected, to show its amount and status.
  const [selectedOrder, setSelectedOrder] = useState<AdminLookupResult | null>(null);
  const releaseOrderFacts = selectedOrder && selectedOrder.id === orderId ? primaryOrderAmount(selectedOrder) : null;
  const releaseBlock = !releaseOrderFacts ? "Select an order."
    : payloadString(selectedOrder, "loan_id") !== loan.id ? "This order is not for this loan. Open its loan to release it."
    : !["pending", "balance_allocated", "partially_allocated"].includes(releaseOrderFacts.rawStatus)
      ? "This order is closed. No balance can be released." : "";
  const [releaseReason, setReleaseReason] = useState("Campaign closed or order not funded.");
  // No default amount: the admin enters the recovered amount from the bank statement.
  const [recGross, setRecGross] = useState("");
  const [recExternalCosts, setRecExternalCosts] = useState("0");
  const [recThirdPartyCosts, setRecThirdPartyCosts] = useState("0");
  const [recContractualInterestDue, setRecContractualInterestDue] = useState("0");
  const [recDefaultInterestDue, setRecDefaultInterestDue] = useState("0");
  const [recPenaltiesDue, setRecPenaltiesDue] = useState("0");
  const [recBookingDate, setRecBookingDate] = useState(businessDate);
  const [recValueDate, setRecValueDate] = useState(businessDate);
  const [recPayerName, setRecPayerName] = useState("");
  const [recPayerAccount, setRecPayerAccount] = useState("");
  const [recBankReference, setRecBankReference] = useState("");
  const [recDuplicateKey, setRecDuplicateKey] = useState<string | null>(null);
  const [recConfirmRepeat, setRecConfirmRepeat] = useState(false);
  const [prePublicationPaidNumbers, setPrePublicationPaidNumbers] = useState<number[]>(
    loan.pre_publication_paid_installments ?? []
  );
  const [publishStep, setPublishStep] = useState<"original" | "loan">("original");
  const [originalPaidInitializedFor, setOriginalPaidInitializedFor] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const loanId = loan.id;
  const scheduleQuery = useV1LoansAdminLoansScheduleList(loanId, {
    query: { enabled: !isFixturePreview && (action === "publish" || action === "schedule"), staleTime: 0 }
  });
  const originalScheduleQuery = useV1LoansAdminLoansOriginalScheduleList(loanId, {
    query: { enabled: !isFixturePreview && action === "publish" && loan.is_refinancing, staleTime: 0 }
  });
  const fixtureScheduleRows = useMemo(() => previewScheduleRows(loan, businessDate), [businessDate, loan]);
  const scheduleRows = useMemo(
    () => (isFixturePreview ? fixtureScheduleRows : scheduleQuery.data ?? []),
    [fixtureScheduleRows, scheduleQuery.data]
  );
  const fixtureOriginalScheduleRows = useMemo(() => previewOriginalScheduleRows(loan), [loan]);
  const originalScheduleRows = useMemo(
    () => (isFixturePreview ? fixtureOriginalScheduleRows : originalScheduleQuery.data ?? []),
    [fixtureOriginalScheduleRows, originalScheduleQuery.data]
  );
  const scheduledPrincipal = scheduleRows.reduce((sum, row) => sum + row.principal_minor, 0);
  const loanScheduleLoading = !isFixturePreview && scheduleQuery.isFetching && scheduleRows.length === 0;
  const loanScheduleBlocks =
    (!isFixturePreview && (scheduleQuery.isFetching || Boolean(scheduleQuery.error))) ||
    scheduleRows.length === 0 ||
    scheduledPrincipal !== loan.principal_minor;
  const originalPaidPrincipal = originalScheduleRows.reduce(
    (sum, row) => sum + (prePublicationPaidNumbers.includes(row.installment_number) ? row.principal_minor : 0),
    0
  );
  const originalRemainingOutstanding = loan.original_principal_minor - originalPaidPrincipal;
  const originalScheduleLoading =
    !isFixturePreview && originalScheduleQuery.isFetching && originalScheduleRows.length === 0;
  const originalScheduleBlocks =
    loan.is_refinancing &&
    ((!isFixturePreview && (originalScheduleQuery.isFetching || Boolean(originalScheduleQuery.error))) ||
      originalScheduleRows.length === 0 ||
      loan.principal_minor > originalRemainingOutstanding);
  const scheduleBlocksPublish = loanScheduleBlocks || originalScheduleBlocks;
  const succeed = (message: string) => {
    setSuccess(message);
    onChanged();
  };
  const publish = useV1LoansAdminLoansPublishCreate({
    mutation: { onSuccess: () => succeed("The loan is now published on the primary market.") }
  });
  const cancelFunding = useV1MarketplacePrimaryAdminLoansCancelFundingCreate({
    mutation: { onSuccess: () => succeed("Funding cancellation was submitted.") }
  });
  const expiryScan = useV1MarketplacePrimaryAdminLoansExpiryScanCreate({
    mutation: {
      onSuccess: (data) => {
        succeed(
          `Funding resolution closed ${data.closed_count ?? 0}, cancelled ${data.cancelled_count}, failed ${data.failed_count ?? 0}, and skipped ${data.skipped_count}.`
        );
      }
    }
  });
  const releaseOrder = useV1MarketplacePrimaryAdminOrdersReleaseBalanceCreate({
    mutation: { onSuccess: (order) => {
      setOrderId("");
      setOrderQuery("");
      setSelectedOrder(null);
      succeed(order.status === "closed_not_invested" ? "The pending order was closed. No funds were reserved." : "The order's reserved balance was released.");
    } }
  });
  const recordRecovery = useV1ServicingAdminRecoveriesCreate({
    mutation: {
      onSuccess: () => {
        setRecDuplicateKey(null);
        setRecConfirmRepeat(false);
        succeed("The recovery payment was distributed to lenders.");
      },
      onError: (error, variables) => {
        setRecConfirmRepeat(false);
        setRecDuplicateKey(
          duplicateBorrowerPaymentConflict(error)
            ? borrowerPaymentMovementKey({
                loan_id: variables.data.loan_id,
                amount_minor:
                  variables.data.gross_recovered_minor - (variables.data.externally_deducted_costs_minor ?? 0),
                value_date: variables.data.value_date,
                payer_account_identifier: variables.data.payer_account_identifier,
                bank_reference: variables.data.bank_reference
              })
            : null
        );
      }
    }
  });
  const riskNote = useV1ServicingAdminRiskNotesCreate({
    mutation: {
      onSuccess: (note) => {
        const recipients = Number((note.metadata as Record<string, unknown> | null)?.email_recipient_count ?? 0);
        const emailed = recipients > 0 ? `Update email queued for ${recipients} current lender${recipients === 1 ? "" : "s"}.` : "";
        const published = note.visibility === "public" ? "The note is published on the loan page." : "";
        succeed([published, emailed].filter(Boolean).join(" "));
        setNoteTitle("");
        setNoteBody("");
        setNoteEvidence("");
      }
    }
  });

  useEffect(() => {
    if (action !== "publish" || !loan.is_refinancing || originalScheduleRows.length === 0) return;
    const scheduleKey = `${loan.id}:${originalScheduleRows
      .map((row) => `${row.installment_number}:${row.due_date}:${row.paid_before_publication ? 1 : 0}`)
      .join("|")}`;
    if (originalPaidInitializedFor === scheduleKey) return;
    setPrePublicationPaidNumbers(
      originalScheduleRows.filter((row) => row.paid_before_publication).map((row) => row.installment_number)
    );
    setOriginalPaidInitializedFor(scheduleKey);
  }, [action, loan.id, loan.is_refinancing, originalPaidInitializedFor, originalScheduleRows]);

  // The backend owns the allocation. The UI previews the same fixed order after external and
  // third-party costs are deducted. There is no Banxum recovery fee for investors (U33-DEC-12).
  const recGrossMinor = intValue(recGross);
  const recExternalMinor = intValue(recExternalCosts);
  const recThirdPartyMinor = intValue(recThirdPartyCosts);
  const recNetReceivedMinor = recGrossMinor - recExternalMinor;
  const recNetAvailableMinor = recNetReceivedMinor - recThirdPartyMinor;
  const recPenaltyDueMinor = intValue(recDefaultInterestDue) + intValue(recPenaltiesDue);
  const recPenaltyAppliedMinor = Math.min(Math.max(recNetAvailableMinor, 0), recPenaltyDueMinor);
  const recAfterPenaltyMinor = Math.max(recNetAvailableMinor - recPenaltyAppliedMinor, 0);
  const recInterestAppliedMinor = Math.min(
    recAfterPenaltyMinor,
    intValue(recContractualInterestDue)
  );
  const recProjectedPrincipalMinor = Math.max(recAfterPenaltyMinor - recInterestAppliedMinor, 0);
  // This panel is not a <form>, so the browser does not block invalid integer input: check here.
  const recInputsInvalid = [
    recGross,
    recExternalCosts,
    recThirdPartyCosts,
    recDefaultInterestDue,
    recPenaltiesDue,
    recContractualInterestDue
  ].some((value) => Boolean(integerInputError(value)));
  // The repeat confirmation applies only to the exact movement the server refused.
  const recDuplicatePending =
    recDuplicateKey !== null &&
    recDuplicateKey ===
      borrowerPaymentMovementKey({
        loan_id: loan.id,
        amount_minor: recNetReceivedMinor,
        value_date: recValueDate,
        payer_account_identifier: recPayerAccount,
        bank_reference: recBankReference
      });
  const recCanSubmit =
    !recInputsInvalid &&
    recNetAvailableMinor > 0 &&
    Boolean(recPayerName.trim()) &&
    (!recDuplicatePending || recConfirmRepeat);

  const fundingEnded = Boolean(
    loan.funding_deadline && isPastBusinessDate(loan.funding_deadline, businessDate)
  );
  const available = MANAGE_LOAN_ACTIONS.filter((item) =>
    item.statuses.includes(loan.status)
    && (item.when?.(loan) ?? true)
    && !(fundingEnded && ["cancel", "release"].includes(item.id))
  );
  const active = available.find((item) => item.id === action) ?? null;
  const anyError =
    publish.error || cancelFunding.error || expiryScan.error || releaseOrder.error
    || (recDuplicatePending ? null : recordRecovery.error)
    || riskNote.error;

  function choose(id: ManageLoanActionId) {
    setPreview(null);
    setSuccess(undefined);
    setPublishStep("original");
    setAction(id);
  }

  function togglePrePublicationPaidInstallment(installmentNumber: number) {
    const pastNumbers = originalScheduleRows
      .filter((row) => isPastBusinessDate(row.due_date, businessDate))
      .map((row) => row.installment_number)
      .sort((a, b) => a - b);
    setPrePublicationPaidNumbers((current) => {
      if (current.includes(installmentNumber)) {
        return pastNumbers.filter((number) => number < installmentNumber);
      }
      return pastNumbers.filter((number) => number <= installmentNumber);
    });
  }

  function publishLoan() {
    if (isFixturePreview) {
      setPreview(`Loan ${loanId} would be published.`);
      return;
    }
    publish.mutate({
      loanId,
      data: loan.is_refinancing
        ? { note, pre_publication_paid_installment_numbers: prePublicationPaidNumbers }
        : { note }
    });
  }

  function cancelLoan() {
    const data: PrimaryLoanCancellationRequest = withIdempotencyKey("cancel-funding", {
      reason: cancelReason,
      investor_message: cancelInvestorMessage
    }, { loanId });
    if (isFixturePreview) {
      setPreview(`Funding cancellation would run for ${loanId}.`);
      return;
    }
    cancelFunding.mutate({ loanId, data });
  }

  function scanExpiredCampaigns() {
    const data: PrimaryLoanExpiryScanRequest = withIdempotencyKey("expiry-scan", {
      as_of_date: expiryAsOfDate,
      loan_ids: scanSelectedOnly ? [loanId] : undefined,
      reason: expiryReason || undefined,
      investor_message: expiryInvestorMessage || undefined
    });
    if (isFixturePreview) {
      setPreview(
        scanSelectedOnly
          ? `Expiry scan would evaluate selected loan ${loanId}.`
          : "Expiry scan would evaluate all expired published campaigns."
      );
      return;
    }
    expiryScan.mutate({ data });
  }

  function recordRecoveryPayment() {
    const data: LoanRecoveryPaymentRecordRequest = withIdempotencyKey("recovery", {
      loan_id: loanId,
      gross_recovered_minor: recGrossMinor,
      externally_deducted_costs_minor: recExternalMinor,
      third_party_costs_from_received_minor: recThirdPartyMinor,
      contractual_interest_due_minor: intValue(recContractualInterestDue),
      default_interest_due_minor: intValue(recDefaultInterestDue),
      penalties_due_minor: intValue(recPenaltiesDue),
      booking_date: recBookingDate,
      value_date: recValueDate,
      // No collection account: the server books recoveries to the configured
      // collection account for the loan currency, like borrower repayments.
      payer_name: recPayerName.trim(),
      payer_account_identifier: recPayerAccount.trim() || undefined,
      bank_reference: recBankReference.trim() || undefined,
      confirm_repeat_payment: recDuplicatePending && recConfirmRepeat ? true : undefined
    });
    if (isFixturePreview) {
      setPreview(`Recovery payment of ${recGrossMinor} minor units would be distributed for ${loanId}.`);
      return;
    }
    recordRecovery.mutate({ data });
  }

  function publishLoanNote() {
    const data: LoanRiskNoteCreateRequest = withIdempotencyKey("loan-note", {
      loan_id: loanId,
      visibility: noteChannel === "email" ? VisibilityEnum.internal : VisibilityEnum.public,
      note_type: noteType,
      title: noteTitle,
      body: noteBody,
      evidence_reference: noteEvidence,
      email_affected_investors: noteChannel !== "public"
    });
    if (isFixturePreview) {
      setPreview(
        noteChannel === "public"
          ? `A public note would be published on ${loan.title}.`
          : noteChannel === "email"
            ? `An update email would be sent to the current lenders of ${loan.title}.`
            : `A public note would be published and emailed to the current lenders of ${loan.title}.`
      );
      return;
    }
    riskNote.mutate({ data });
  }

  function releaseBalance() {
    if (releaseBlock || !releaseReason.trim() || releaseOrder.isPending) return;
    const data: PrimaryInvestmentOrderReleaseRequest = withIdempotencyKey("release-order", {
      expected_loan_id: loanId,
      reason: releaseReason
    }, { orderId });
    if (isFixturePreview) {
      setPreview(`Order ${orderId || "selected order"} balance would be released.`);
      return;
    }
    releaseOrder.mutate({ orderId, data });
  }

  return (
    <Modal title={`Manage loan - ${loan.title}`} wide xwide={action === "publish"} onClose={onClose}>
      <div className="admin-action-form">
        <div className="admin-context-bar">
          <Chip tone={statusTone(loan.status)}>{labelize(loan.status)}</Chip>
          <span>Funding deadline {loan.funding_deadline ? formatDate(loan.funding_deadline) : "-"}</span>
          <a className="admin-link" download href={`/api/v1/marketplace/primary/admin/loans/${loanId}/sandbox-confirmations.csv`}>Sandbox confirmations (CSV)</a>
          <span>
            Committed <Money amountMinor={loan.committed_principal_minor} currency={loan.currency} /> /{" "}
            financeable <Money amountMinor={loan.principal_minor} currency={loan.currency} />
          </span>
          {loan.is_refinancing ? (
            <span>Original <Money amountMinor={loan.original_principal_minor} currency={loan.currency} /></span>
          ) : null}
          <code>{loanId}</code>
        </div>

        {active === null ? (
          available.length > 0 ? (
            <div className="admin-manage-menu">
              <p className="muted admin-manage-hint">
                Choose the action to apply to this loan. Only actions valid for its current status are listed.
              </p>
              {available.map((item) => (
                <button className="admin-manage-option" key={item.id} onClick={() => choose(item.id)} type="button">
                  <span className="admin-manage-option-title">
                    {item.title}
                    {item.danger ? <Chip tone="warn">Confirmation required</Chip> : null}
                  </span>
                  <span className="admin-manage-option-desc">{item.description}</span>
                </button>
              ))}
            </div>
          ) : (
            <Empty icon="docs" title="No manage actions for this status">
              {labelize(loan.status)} loans have no manage operations. Status scans live in the
              Servicing operations panel below the loan table.
            </Empty>
          )
        ) : (
          <>
            <div className="admin-manage-step">
              <Button onClick={() => setAction(null)} size="sm" variant="ghost">
                &#8592; All actions
              </Button>
              <strong>{active.title}</strong>
            </div>

            {action === "schedule" ? (
              <LoanScheduleView error={scheduleQuery.error} loading={loanScheduleLoading} loan={loan} rows={scheduleRows} />
            ) : null}

            {action === "publish" && !loan.is_refinancing ? (
              <>
                <LoanScheduleReadonlyReview
                  error={scheduleQuery.error}
                  loading={loanScheduleLoading}
                  loan={loan}
                  rows={scheduleRows}
                />
                <TextAreaInput label="Publish note" onChange={setNote} value={note} />
                <Button disabled={publish.isPending || scheduleBlocksPublish} onClick={publishLoan} variant="primary">
                  Publish loan after schedule review
                </Button>
              </>
            ) : null}

            {action === "publish" && loan.is_refinancing ? (
              <>
                <div className="row gap-8 wrap" role="tablist">
                  <Button
                    aria-selected={publishStep === "original"}
                    onClick={() => setPublishStep("original")}
                    role="tab"
                    size="sm"
                    variant={publishStep === "original" ? "primary" : "ghost"}
                  >
                    1. Original loan schedule
                  </Button>
                  <Button
                    aria-selected={publishStep === "loan"}
                    onClick={() => setPublishStep("loan")}
                    role="tab"
                    size="sm"
                    variant={publishStep === "loan" ? "primary" : "ghost"}
                  >
                    2. Loan schedule
                  </Button>
                </div>
                {publishStep === "original" ? (
                  <>
                    <OriginalScheduleReview
                      error={originalScheduleQuery.error}
                      loading={originalScheduleLoading}
                      loan={loan}
                      onTogglePaidInstallment={togglePrePublicationPaidInstallment}
                      paidInstallmentNumbers={prePublicationPaidNumbers}
                      rows={originalScheduleRows}
                    />
                    <Button onClick={() => setPublishStep("loan")} variant="primary">
                      Continue to loan schedule
                    </Button>
                  </>
                ) : (
                  <>
                    <LoanScheduleReadonlyReview
                      error={scheduleQuery.error}
                      loading={loanScheduleLoading}
                      loan={loan}
                      rows={scheduleRows}
                    />
                    <TextAreaInput label="Publish note" onChange={setNote} value={note} />
                    <Button disabled={publish.isPending || scheduleBlocksPublish} onClick={publishLoan} variant="primary">
                      Publish loan after schedule review
                    </Button>
                  </>
                )}
              </>
            ) : null}

            {action === "cancel" ? (
              <>
                <TextAreaInput label="Cancellation reason" onChange={setCancelReason} required value={cancelReason} />
                <TextAreaInput
                  hint="Required when investors have pending or allocated orders. This is the operator-facing source for later notifications."
                  label="Cancellation investor message"
                  onChange={setCancelInvestorMessage}
                  value={cancelInvestorMessage}
                />
                <OperationConfirmButton
                  confirmLabel="Cancel funding"
                  description="Cancelling funding releases allocated reservations, closes pending intents as not invested, moves the loan to cancelled, and records immutable evidence. This is only valid before funding close."
                  details={[
                    { label: "Loan", value: loanId },
                    { label: "Status", value: labelize(loan.status) },
                    { label: "Reason", value: cancelReason },
                    { label: "Investor message", value: cancelInvestorMessage || "-" }
                  ]}
                  disabled={cancelFunding.isPending}
                  onConfirm={cancelLoan}
                  title="Confirm primary funding cancellation"
                  variant="danger"
                >
                  Cancel funding
                </OperationConfirmButton>
              </>
            ) : null}

            {action === "expiry" ? (
              <>
                <FieldGrid>
                  <TextInput label="Funding resolution as-of date" onChange={setExpiryAsOfDate} type="date" value={expiryAsOfDate} />
                  <Field hint="When enabled, only this loan is resolved. Disable to process every expired published campaign. Failed campaigns are retried only when selected explicitly.">
                    <label className="check-row">
                      <input checked={scanSelectedOnly} onChange={(event) => setScanSelectedOnly(event.target.checked)} type="checkbox" />
                      Scan this loan only
                    </label>
                  </Field>
                </FieldGrid>
                <TextAreaInput
                  hint="Optional. Used only if the campaign is below its minimum and must be cancelled."
                  label="Below-minimum cancellation reason"
                  onChange={setExpiryReason}
                  value={expiryReason}
                />
                <TextAreaInput
                  hint="Optional. Sent only if the campaign is below its minimum and investor reservations are refunded."
                  label="Below-minimum investor message"
                  onChange={setExpiryInvestorMessage}
                  value={expiryInvestorMessage}
                />
                <OperationConfirmButton
                  confirmLabel="Resolve funding deadline"
                  description="Under the loan lock, the server compares committed principal with the stored minimum. It closes at the subscribed amount when the minimum is met, cancels and refunds below it, or preserves reservations and opens an urgent task if resolution fails."
                  details={[
                    { label: "As-of date", value: expiryAsOfDate },
                    { label: "Scope", value: scanSelectedOnly ? `Selected loan ${loanId}` : "All expired published campaigns" }
                  ]}
                  disabled={expiryScan.isPending}
                  onConfirm={scanExpiredCampaigns}
                  title="Confirm funding deadline resolution"
                  variant="primary"
                >
                  Resolve funding deadline
                </OperationConfirmButton>
              </>
            ) : null}

            {action === "release" ? (
              <>
                <FieldGrid>
                  <PrimaryOrderLookupInput
                    onChange={setOrderId}
                    onQueryChange={setOrderQuery}
                    onSelect={setSelectedOrder}
                    query={orderQuery}
                    value={orderId}
                  />
                  <TextInput label="Release reason" onChange={setReleaseReason} value={releaseReason} />
                </FieldGrid>
                {releaseOrderFacts && selectedOrder ? (
                  <div aria-label="Selected order" className="admin-context-bar" role="group">
                    <span>Selected order</span>
                    <strong><Money amountMinor={releaseOrderFacts.amountMinor} currency={releaseOrderFacts.currency} /> {releaseOrderFacts.kind}</strong>
                    <Chip tone="neutral">{releaseOrderFacts.status}</Chip>
                    <span>{selectedOrder.label}</span>
                    {releaseBlock ? <span>{releaseBlock}</span> : null}
                  </div>
                ) : null}
                <OperationConfirmButton
                  confirmLabel="Release balance"
                  description={releaseOrderFacts?.rawStatus === "pending" ? "This closes the pending order. No funds are reserved." : "Releasing an allocated order restores the original investor balance lots and reverses the loan-funding escrow reservation."}
                  details={[
                    { label: "Order", value: orderId || "-" },
                    ...(releaseOrderFacts && selectedOrder
                      ? [
                          { label: "Investor and loan", value: selectedOrder.label },
                          { label: `Amount ${releaseOrderFacts.kind}`, value: <Money amountMinor={releaseOrderFacts.amountMinor} currency={releaseOrderFacts.currency} /> },
                          { label: "Status", value: releaseOrderFacts.status }
                        ]
                      : []),
                    { label: "Reason", value: releaseReason }
                  ]}
                  disabled={releaseOrder.isPending || Boolean(releaseBlock) || !releaseReason.trim()}
                  onConfirm={releaseBalance}
                  title="Confirm order balance release"
                  variant="danger"
                >
                  Release order balance
                </OperationConfirmButton>
              </>
            ) : null}

            {action === "note" ? (
              <>
                <p className="muted admin-manage-hint">
                  Public notes appear on the loan page for lenders who hold or held this loan. Emails go to
                  its current lenders. Each note is kept as audit evidence and cannot be edited later.
                </p>
                <Field label="Send as">
                  <div className="col gap-4" role="radiogroup" aria-label="Send as">
                    {loanNoteChannels.map((channel) => (
                      <label className="check-row" key={channel.id}>
                        <input
                          checked={noteChannel === channel.id}
                          name={`loan-note-channel-${loanId}`}
                          onChange={() => setNoteChannel(channel.id)}
                          type="radio"
                        />
                        {channel.label}
                      </label>
                    ))}
                  </div>
                </Field>
                <FieldGrid>
                  <SelectInput label="Note type" onChange={setNoteType} options={loanNoteTypes} value={noteType} />
                  <TextInput label="Title" onChange={setNoteTitle} placeholder="e.g. Default and recovery steps" value={noteTitle} />
                </FieldGrid>
                <TextAreaInput label="Message to lenders" onChange={setNoteBody} required rows={5} value={noteBody} />
                <TextInput hint="Internal only. Never shown to lenders." label="Evidence reference" onChange={setNoteEvidence} value={noteEvidence} />
                <OperationConfirmButton
                  confirmLabel={noteChannel === "public" ? "Publish note" : "Publish and send"}
                  description={
                    noteChannel === "public"
                      ? "The note is shown on the loan page to lenders who hold or held this loan. It cannot be edited or removed later."
                      : "The message is emailed to every current lender of this loan now. Sent emails cannot be recalled."
                  }
                  details={[
                    { label: "Loan", value: loan.title },
                    { label: "Send as", value: loanNoteChannels.find((channel) => channel.id === noteChannel)?.label ?? noteChannel },
                    { label: "Note type", value: labelize(noteType) },
                    { label: "Title", value: noteTitle || "-" }
                  ]}
                  disabled={riskNote.isPending || !noteBody.trim()}
                  onConfirm={publishLoanNote}
                  title="Confirm loan note"
                  variant="primary"
                >
                  {noteChannel === "email" ? "Send email to lenders" : "Publish loan note"}
                </OperationConfirmButton>
              </>
            ) : null}

            {action === "disburse" ? <ManageDisbursementForm loan={loan} onDone={onChanged} /> : null}

            {action === "servicing" ? (
              isEngineLoan(loan) ? (
                <EngineRepaymentForm loan={loan} onDone={onChanged} />
              ) : (
                <ManageBorrowerRepaymentForm loan={loan} onDone={onChanged} />
              )
            ) : null}

            {action === "late_payments" ? <LatePaymentsPanel loan={loan} onDone={onChanged} /> : null}

            {action === "coming_soon" ? <LoanComingSoonForm loan={loan} onDone={onChanged} /> : null}

            {action === "securities" ? <LoanSecuritiesForm loan={loan} onDone={onChanged} /> : null}
            {action === "securities" ? <SecurityProofsPanel currency={loan.currency} loanId={loan.id} /> : null}

            {action === "status_days" ? <LoanStatusDaysForm loan={loan} onDone={onChanged} /> : null}

            {action === "terminate" ? <LoanTerminationForm loan={loan} onDone={onChanged} /> : null}

            {action === "recovery_stages" ? <LoanRecoveryStagesForm loan={loan} onPublishNote={() => setAction("note")} /> : null}

            {action === "credit_checks" ? <LoanCreditChecksForm loan={loan} /> : null}

            {action === "history" ? <LoanHistoryPanel loan={loan} /> : null}

            {action === "recovery" ? (
              <>
                <p className="muted admin-manage-hint">
                  Record funds recovered on this defaulted loan. The recovered amount, minus real external and
                  third-party costs, is allocated by the server in one non-overridable order: penalty, contractual
                  interest, then principal. There is no Banxum recovery fee for investors (U33-DEC-12); costs
                  already recovered from the borrower are not deducted again. Lenders see the gross, the costs and
                  the net.
                </p>
                <FieldGrid>
                  <MoneyMinorInput currency={loan.currency} label="Gross recovered" onChange={setRecGross} value={recGross} />
                  <MoneyMinorInput currency={loan.currency} label="Externally deducted costs" onChange={setRecExternalCosts} value={recExternalCosts} />
                </FieldGrid>
                <FieldGrid>
                  <MoneyMinorInput currency={loan.currency} label="Third-party costs (from received)" onChange={setRecThirdPartyCosts} value={recThirdPartyCosts} />
                </FieldGrid>
                <div className="admin-context-bar admin-recovery-summary">
                  <span>Net received <Money amountMinor={recNetReceivedMinor} currency={loan.currency} /></span>
                  <span>Costs <Money amountMinor={recExternalMinor + recThirdPartyMinor} currency={loan.currency} /></span>
                  <span>
                    Net to distribute <strong><Money amountMinor={recNetAvailableMinor} currency={loan.currency} /></strong>
                  </span>
                </div>
                <FieldGrid>
                  <MoneyMinorInput currency={loan.currency} label="Outstanding default/penalty interest" onChange={setRecDefaultInterestDue} value={recDefaultInterestDue} />
                  <MoneyMinorInput currency={loan.currency} label="Outstanding other penalties" onChange={setRecPenaltiesDue} value={recPenaltiesDue} />
                </FieldGrid>
                <MoneyMinorInput currency={loan.currency} label="Outstanding contractual interest" onChange={setRecContractualInterestDue} value={recContractualInterestDue} />
                <div className="admin-context-bar admin-recovery-summary">
                  <span>1. External costs <Money amountMinor={Math.max(recGrossMinor - recNetAvailableMinor, 0)} currency={loan.currency} /></span>
                  <span>2. Penalty <Money amountMinor={recPenaltyAppliedMinor} currency={loan.currency} /></span>
                  <span>3. Interest <Money amountMinor={recInterestAppliedMinor} currency={loan.currency} /></span>
                  <span>4. Principal <strong><Money amountMinor={recProjectedPrincipalMinor} currency={loan.currency} /></strong></span>
                </div>
                <p className="muted admin-manage-hint">
                  Enter evidence-backed amounts currently due. Principal is derived from active holdings and
                  receives only the remainder after every higher tier is satisfied. The backend rejects any
                  recovery larger than the total outstanding obligations.
                </p>
                <FieldGrid>
                  <TextInput label="Booking date" onChange={setRecBookingDate} type="date" value={recBookingDate} />
                  <TextInput
                    hint={`Date the funds reached Garanta's configured ${loan.currency} collection account.`}
                    label="Value date"
                    onChange={setRecValueDate}
                    type="date"
                    value={recValueDate}
                  />
                </FieldGrid>
                <FieldGrid>
                  <TextInput
                    hint="Who paid the recovered funds, as shown on the bank statement."
                    label="Payer name"
                    onChange={setRecPayerName}
                    required
                    value={recPayerName}
                  />
                  <TextInput label="Payer account" onChange={setRecPayerAccount} value={recPayerAccount} />
                </FieldGrid>
                <TextInput label="Bank reference" onChange={setRecBankReference} value={recBankReference} />
                {recDuplicatePending ? (
                  <DuplicatePaymentWarning
                    checked={recConfirmRepeat}
                    error={recordRecovery.error}
                    onChange={setRecConfirmRepeat}
                  />
                ) : null}
                <OperationConfirmButton
                  confirmLabel={recDuplicatePending && recConfirmRepeat ? "Record repeat recovery" : "Record recovery"}
                  description="Recording a recovery credits affected investor balance lots via the recovery waterfall and reduces current holding principal. No Banxum recovery fee is charged. Recovery is only valid on a defaulted loan."
                  details={[
                    { label: "Loan", value: loanId },
                    { label: "Gross recovered", value: `${recGrossMinor} minor units` },
                    { label: "Net to distribute", value: `${recNetAvailableMinor} minor units` },
                    { label: "Penalty applied first", value: `${recPenaltyAppliedMinor} minor units` },
                    { label: "Interest applied next", value: `${recInterestAppliedMinor} minor units` },
                    { label: "Projected principal", value: `${recProjectedPrincipalMinor} minor units` },
                    { label: "External costs", value: `${recExternalMinor + recThirdPartyMinor} minor units` }
                  ]}
                  disabled={recordRecovery.isPending || !recCanSubmit}
                  onConfirm={recordRecoveryPayment}
                  title="Confirm recovery payment"
                  variant="danger"
                >
                  Record recovery
                </OperationConfirmButton>
              </>
            ) : null}
          </>
        )}

        {anyError ? (
          <Banner tone="bad" title={recordRecovery.error ? "Recovery payment failed" : riskNote.error ? "Loan note failed" : "Marketplace operation failed"}>
            {errorMessage(anyError)}
          </Banner>
        ) : null}
        {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
        {success ? (
          <Banner tone="ok" title={action === "recovery" ? "Recovery payment recorded" : "Marketplace operation submitted"}>
            {success}
          </Banner>
        ) : null}
      </div>
    </Modal>
  );
}

function ManageDisbursementForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const businessDate = useAdminBusinessDate();
  const defaultFeeMinor = Math.round((loan.principal_minor * loan.borrower_success_fee_bps) / 10000);
  const defaultAmountMinor = loan.principal_minor - defaultFeeMinor;
  const [override, setOverride] = useState(false);
  const [amountMinor, setAmountMinor] = useState(String(defaultAmountMinor));
  const [feeMinor, setFeeMinor] = useState(String(defaultFeeMinor));
  const [overrideNote, setOverrideNote] = useState("");
  const [payeeName, setPayeeName] = useState(adminFormDefaults.borrowerName);
  const [payeeAccount, setPayeeAccount] = useState(adminFormDefaults.borrowerPayeeAccount);
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [bankReference, setBankReference] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1LedgerAdminBorrowerDisbursementsCreate({
    mutation: {
      onSuccess: () => {
        setSuccess("Borrower disbursement payable was cleared against collection cash.");
        onDone();
      }
    }
  });

  const amount = intValue(amountMinor);
  const fee = intValue(feeMinor);
  const feeOutOfRange = fee < 0 || fee * 10 > loan.principal_minor;
  const amountAndFeeTotal = amount + fee;
  const amountFeeMismatch = amountAndFeeTotal !== loan.principal_minor;
  const overrideNoteMissing = override && !overrideNote.trim();
  // Not a <form>: block invalid integer input here (it would otherwise count as 0).
  const amountInputsInvalid = Boolean(integerInputError(amountMinor) || integerInputError(feeMinor));
  const blocked =
    amountInputsInvalid || feeOutOfRange || amountFeeMismatch || overrideNoteMissing || !payeeName.trim() || !payeeAccount.trim();

  function toggleOverride(checked: boolean) {
    setOverride(checked);
    if (!checked) {
      setAmountMinor(String(defaultAmountMinor));
      setFeeMinor(String(defaultFeeMinor));
      setOverrideNote("");
    }
  }

  function submit() {
    const data: BorrowerDisbursementFinalizeRequest = withIdempotencyKey("borrower-disbursement", {
      loan_id: loan.id,
      borrower_id: loan.borrower_id ?? "",
      amount_minor: amount,
      fee_minor: fee,
      currency: loan.currency,
      booking_date: bookingDate,
      value_date: valueDate,
      collection_account_identifier: defaultCollectionAccount,
      payee_name: payeeName,
      payee_account_identifier: payeeAccount,
      override_note: override ? overrideNote : undefined,
      bank_reference: bankReference || undefined,
      payment_reference: paymentReference || undefined,
      evidence_reference: evidenceReference || undefined,
      admin_notes: notes || undefined
    });
    if (isFixturePreview) {
      setPreview(
        `Borrower disbursement ${formatMoneyMinor(amount, loan.currency)} ${loan.currency} with fee ${formatMoneyMinor(fee, loan.currency)} ${loan.currency} would be finalized for ${loan.id}.`
      );
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Record the external payout of this funded loan to the borrower. Amount and BANXUM fee default to the
        contractual values (fee = principal &times; success fee bps; amount = principal &minus; fee) and can only be
        changed with an override note.
      </p>
      <div className="admin-context-bar">
        <span>Financeable <Money amountMinor={loan.principal_minor} currency={loan.currency} /></span>
        <span>Success fee {formatRateBps(loan.borrower_success_fee_bps)}</span>
        <span>Default fee <Money amountMinor={defaultFeeMinor} currency={loan.currency} /></span>
        <span>Default payout <Money amountMinor={defaultAmountMinor} currency={loan.currency} /></span>
      </div>
      <FieldGrid>
        <MoneyMinorInput
          currency={loan.currency}
          label="Disbursement amount minor units"
          onChange={setAmountMinor}
          readOnly={!override}
          required
          value={amountMinor}
        />
        <MoneyMinorInput
          currency={loan.currency}
          label="BANXUM fee minor units"
          onChange={setFeeMinor}
          readOnly={!override}
          required
          value={feeMinor}
        />
        <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
        <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
        <TextInput label="Payee name" onChange={setPayeeName} required value={payeeName} />
        <TextInput label="Payee account" onChange={setPayeeAccount} required value={payeeAccount} />
        <TextInput label="Bank reference" onChange={setBankReference} value={bankReference} />
        <TextInput label="Payment reference" onChange={setPaymentReference} value={paymentReference} />
        <TextInput label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} />
      </FieldGrid>
      <label className="check-row">
        <input checked={override} onChange={(event) => toggleOverride(event.target.checked)} type="checkbox" />
        Override amounts (requires note).
      </label>
      {override ? (
        <TextAreaInput
          hint="Required when the amount or fee differs from the contractual defaults."
          label="Override explanation note"
          onChange={setOverrideNote}
          required
          value={overrideNote}
        />
      ) : null}
      <TextAreaInput hint="If the bank value date is after the contractual closing deadline, record the reason here." label="Admin notes" onChange={setNotes} value={notes} />
      {feeOutOfRange ? (
        <Banner tone="bad" title="Fee out of range">
          The BANXUM fee must be between 0 and 10% of the financeable principal.
        </Banner>
      ) : null}
      {!feeOutOfRange && amountFeeMismatch ? (
        <Banner tone="bad" title="Amount plus fee must clear payable">
          The disbursement amount plus the BANXUM fee must equal the financeable principal. Adjust one of the
          values so the borrower payable clears with no residual balance.
        </Banner>
      ) : null}
      {overrideNoteMissing ? (
        <Banner tone="warn" title="Override note required">
          Explain why the disbursement amount or fee differs from the contractual defaults.
        </Banner>
      ) : null}
      <OperationConfirmButton
        confirmLabel="Finalize disbursement"
        description="Finalizing the disbursement clears the borrower payable against collection cash and records the BANXUM success fee. This declares an already-executed external bank payout."
        details={[
          { label: "Loan", value: loan.id },
          { label: "Amount", value: <Money amountMinor={amount} currency={loan.currency} /> },
          { label: "BANXUM fee", value: <Money amountMinor={fee} currency={loan.currency} /> },
          { label: "Payee", value: payeeName || "-" },
          { label: "Override", value: override ? overrideNote || "-" : "No" }
        ]}
        disabled={mutation.isPending || blocked}
        onConfirm={submit}
        title="Confirm borrower disbursement"
        variant="primary"
      >
        Finalize disbursement
      </OperationConfirmButton>
      {mutation.error ? <Banner tone="bad" title="Disbursement failed">{errorMessage(mutation.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Disbursement submitted">{success}</Banner> : null}
    </>
  );
}

/** U33-DEC-09: the contract's own Late / Default days of a loan, or the platform days. */
function LoanStatusDaysForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const ownDays = loan.late_threshold_days !== null && loan.default_threshold_days !== null;
  const [useContract, setUseContract] = useState(ownDays);
  const [lateDays, setLateDays] = useState(String(loan.late_threshold_days ?? loan.effective_late_threshold_days));
  const [defaultDays, setDefaultDays] = useState(String(loan.default_threshold_days ?? loan.effective_default_threshold_days));
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1ServicingAdminLoansStatusThresholdsCreate({
    mutation: {
      onSuccess: (result) => {
        setSuccess(
          `The loan now uses Late from day ${result.effective_late_threshold_days} and Default from day ${result.effective_default_threshold_days} (${result.threshold_source === "loan" ? "contract days" : "platform days"}). Status: ${result.loan_status}.`
        );
        onDone();
      }
    }
  });
  const late = intValue(lateDays);
  const deflt = intValue(defaultDays);
  const daysInvalid =
    useContract &&
    (Boolean(integerInputError(lateDays) || integerInputError(defaultDays)) || late < 1 || deflt <= late || deflt > 365);
  const blocked = daysInvalid || !reason.trim() || mutation.isPending;

  function submit() {
    const data = {
      late_threshold_days: useContract ? late : null,
      default_threshold_days: useContract ? deflt : null,
      reason: reason.trim()
    };
    if (isFixturePreview) {
      setPreview(useContract ? `Loan ${loan.id} would use Late from day ${late} and Default from day ${deflt}.` : `Loan ${loan.id} would use the platform days.`);
      return;
    }
    mutation.mutate({ loanId: loan.id, data });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Days are Europe/Zurich calendar days after the due date of the first unpaid installment. Before the Late day the
        payment shows as due. Penalties follow the contract, not these days. An active or late direct loan is checked again
        at once; a loan in default stays in default.
      </p>
      <div className="admin-context-bar">
        <span>Now: Late from day {loan.effective_late_threshold_days}</span>
        <span>Default from day {loan.effective_default_threshold_days}</span>
        <span>{ownDays ? "Contract days" : "Platform days"}</span>
      </div>
      <label className="check-row">
        <input checked={useContract} onChange={(event) => setUseContract(event.target.checked)} type="checkbox" />
        Use the contract&apos;s own days for this loan.
      </label>
      {useContract ? (
        <FieldGrid>
          <TextInput integer label="Late from day" onChange={setLateDays} required value={lateDays} />
          <TextInput integer label="Default from day" onChange={setDefaultDays} required value={defaultDays} />
        </FieldGrid>
      ) : null}
      <TextAreaInput hint="For example the contract clause." label="Reason" onChange={setReason} required value={reason} />
      {daysInvalid ? (
        <Banner tone="bad" title="Days not usable">
          The Late day must be from day 1 and before the Default day. The Default day can be at most day 365.
        </Banner>
      ) : null}
      <OperationConfirmButton
        confirmLabel="Save days"
        description="The change is recorded in the loan history with the reason."
        details={[
          { label: "Loan", value: loan.id },
          { label: "Late from day", value: useContract ? String(late) : "Platform" },
          { label: "Default from day", value: useContract ? String(deflt) : "Platform" }
        ]}
        disabled={blocked}
        onConfirm={submit}
        title="Confirm Late and Default days"
        variant="primary"
      >
        Save days
      </OperationConfirmButton>
      {mutation.error ? <Banner tone="bad" title="Could not save the days">{errorMessage(mutation.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Days saved">{success}</Banner> : null}
    </>
  );
}

const GUARANTEE_TYPES: string[] = [CollateralTypeEnum.corporate_guarantee, CollateralTypeEnum.personal_guarantee];
// New entries: only the design's seven types (U33-DEC-21, 2026-12-02; securityTypes.ts). A security that
// already has another type keeps it (Q15: invoices are recorded as Rights to payments with the invoice).
// F16: the asset types that count in the loan-to-value by default when they have a value.
const LTV_ASSET_TYPES: string[] = [
  CollateralTypeEnum.real_estate,
  CollateralTypeEnum.equipment,
  CollateralTypeEnum.inventory,
  CollateralTypeEnum.vehicle,
  CollateralTypeEnum.securities_pledge,
  CollateralTypeEnum.cash_collateral
];
const SECURITY_STATUS_OPTIONS = ["", "in_place", "pending", "released"] as const;
type SecurityStatusOption = (typeof SECURITY_STATUS_OPTIONS)[number];
const securityStatusText: Record<SecurityStatusOption, string> = {
  "": "Not recorded",
  in_place: "In place",
  pending: "Being put in place",
  released: "Released"
};

type SecurityDraft = {
  // 18.3: anonymous asset name for the public site.
  publicName: string;
  id: string | null;
  securityType: string;
  description: string;
  holderName: string;
  rank: string;
  status: SecurityStatusOption;
  value: string;
  valuationDate: string;
  valuationSource: string;
  appraiser: string;
  priorDebt: string;
  insurance: string;
  scope: string;
  limit: string;
  documentIds: string[];
  // F16: null keeps the server's choice (a new security takes the default of its type).
  countsInLtv: boolean | null;
  // Audit S1-3: the asset's stable identifier (one asset never counts twice).
  assetReference: string;
  valuationCurrency: string;
  valuationAmount: string;
  valuationFxRate: string;
  valuationFxRateDate: string;
};

function securityDraft(security?: LoanSecurity): SecurityDraft {
  const text = (value: number | null | undefined) => (value === null || value === undefined ? "" : String(value));
  return {
    id: security?.id ?? null,
    securityType: security?.security_type ?? CollateralTypeEnum.real_estate,
    description: security?.description ?? "",
    publicName: security?.public_name ?? "",
    holderName: security?.holder_name ?? "",
    rank: text(security?.rank),
    status: (security?.status ?? "") as SecurityStatusOption,
    value: text(security?.value_minor),
    valuationDate: security?.valuation_date ?? "",
    valuationSource: security?.valuation_source ?? "",
    appraiser: security?.appraiser ?? "",
    priorDebt: text(security?.prior_ranking_debt_minor),
    insurance: security?.insurance ?? "",
    scope: security?.undertaking_scope ?? "",
    limit: text(security?.undertaking_limit_minor),
    documentIds: (security?.documents ?? []).map((document) => document.id),
    countsInLtv: security ? security.counts_in_ltv : null,
    assetReference: security?.asset_reference ?? "",
    valuationCurrency: security?.valuation_currency ?? "",
    valuationAmount: text(security?.valuation_amount_minor),
    valuationFxRate: security?.valuation_fx_rate ?? "",
    valuationFxRateDate: security?.valuation_fx_rate_date ?? ""
  };
}

function securityRequest(draft: SecurityDraft, loanCurrency: string): LoanSecurityRequest {
  const amount = (value: string) => (value.trim() ? intValue(value) : null);
  const guarantee = GUARANTEE_TYPES.includes(draft.securityType);
  const foreign = !guarantee && Boolean(draft.valuationCurrency) && draft.valuationCurrency !== loanCurrency;
  return {
    security_type: draft.securityType,
    description: draft.description.trim(),
    public_name: draft.publicName.trim(),
    holder_name: draft.holderName.trim(),
    rank: draft.rank.trim() ? intValue(draft.rank) : null,
    status: draft.status,
    // A foreign valuation: the server calculates the value in the loan currency (audit step 1 D4).
    value_minor: guarantee || foreign ? null : amount(draft.value),
    valuation_date: guarantee || !draft.valuationDate ? null : draft.valuationDate,
    valuation_source: guarantee ? "" : draft.valuationSource.trim(),
    appraiser: guarantee ? "" : draft.appraiser.trim(),
    prior_ranking_debt_minor: guarantee ? null : amount(draft.priorDebt),
    insurance: guarantee ? "" : draft.insurance.trim(),
    undertaking_scope: guarantee ? draft.scope.trim() : "",
    undertaking_limit_minor: guarantee ? amount(draft.limit) : null,
    document_ids: draft.documentIds,
    counts_in_ltv: guarantee ? false : draft.countsInLtv,
    asset_reference: guarantee ? "" : draft.assetReference.trim(),
    valuation_currency: foreign ? draft.valuationCurrency : "",
    valuation_amount_minor: foreign ? amount(draft.valuationAmount) : null,
    valuation_fx_rate: foreign && draft.valuationFxRate.trim() ? draft.valuationFxRate.trim() : null,
    valuation_fx_rate_date: foreign && draft.valuationFxRateDate ? draft.valuationFxRateDate : null
  };
}

/** U33-DEC-21: the securities of a loan, each managed on its own. */
function LoanSecuritiesForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const queryClient = useQueryClient();
  const query = useV1LoansAdminLoansSecuritiesRetrieve(loan.id, { query: { enabled: !isFixturePreview, staleTime: 0 } });
  const [draft, setDraft] = useState<SecurityDraft | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: getV1LoansAdminLoansSecuritiesRetrieveQueryKey(loan.id) });
    // The Proof of securities list shows the linked documents and the details of each security.
    void queryClient.invalidateQueries({ queryKey: getV1LoansAdminLoansSecurityProofsListQueryKey(loan.id) });
    onDone();
  };
  const create = useV1LoansAdminLoansSecuritiesCreate({ mutation: { onSuccess: () => { setSuccess("Security added."); setDraft(null); refresh(); } } });
  const update = useV1LoansAdminLoansSecuritiesUpdate({ mutation: { onSuccess: () => { setSuccess("Security saved."); setDraft(null); refresh(); } } });
  const remove = useV1LoansAdminLoansSecuritiesDestroy({ mutation: { onSuccess: () => { setSuccess("Security removed."); refresh(); } } });
  const move = useV1LoansAdminLoansSecuritiesMoveCreate({ mutation: { onSuccess: () => { setSuccess("Order saved."); refresh(); } } });
  const makeMain = useV1LoansAdminLoansSecuritiesMainCreate({ mutation: { onSuccess: () => { setSuccess("Main security saved. It gives the loan's summary."); refresh(); } } });
  const securities = query.data?.securities ?? [];
  const borrowerDocuments = query.data?.borrower_documents ?? [];
  const canMove = loan.status === "draft" && securities.length > 1;
  const guarantee = draft ? GUARANTEE_TYPES.includes(draft.securityType) : false;
  const foreignValuation = Boolean(draft && !guarantee && draft.valuationCurrency && draft.valuationCurrency !== loan.currency);
  // The box shows the server's choice, or the default of the type for a new security.
  const countsInLtv = draft ? (guarantee ? false : draft.countsInLtv ?? (LTV_ASSET_TYPES.includes(draft.securityType) && Boolean(draft.value.trim() || draft.valuationAmount.trim()))) : false;
  const set = (patch: Partial<SecurityDraft>) => setDraft((current) => (current ? { ...current, ...patch } : current));
  const savedType = draft?.id ? securities.find((item) => item.id === draft.id)?.security_type : undefined;
  const typeOptions: LoanCollateralType[] = securityTypeOptions(savedType);
  const draftError = !draft
    ? ""
    : draft.securityType === CollateralTypeEnum.other && !draft.description.trim()
      ? "Describe a security of the type Other."
      : !guarantee && draft.priorDebt.trim() && !draft.value.trim() && !foreignValuation
        ? "Prior-ranking debt needs the value of the asset."
        : foreignValuation && (!draft.valuationAmount.trim() || !(Number(draft.valuationFxRate) > 0) || !draft.valuationFxRateDate)
          ? `Enter the value in ${draft.valuationCurrency}, the rate to ${loan.currency} and the date of the rate.`
          : countsInLtv && !draft.value.trim() && !foreignValuation
            ? "Only a security with a documented value counts in the loan-to-value."
            : "";
  const busy = create.isPending || update.isPending || remove.isPending || move.isPending || makeMain.isPending;
  const moveSecurity = (securityId: string, direction: "up" | "down") =>
    isFixturePreview
      ? setPreview(`The security would move ${direction} on ${loan.id}.`)
      : move.mutate({ loanId: loan.id, securityId, data: { direction } });

  function save() {
    if (!draft) return;
    const data = securityRequest({ ...draft, countsInLtv: guarantee ? false : countsInLtv }, loan.currency);
    if (isFixturePreview) {
      setPreview(`${draft.id ? "The security would be saved" : "A security would be added"} for ${loan.id}.`);
      return;
    }
    if (draft.id) update.mutate({ loanId: loan.id, securityId: draft.id, data });
    else create.mutate({ loanId: loan.id, data });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Fill in only what applies and what the documents show. The main security gives the loan&apos;s summary. The
        loan-to-value uses the sum of the values that count (real estate, equipment, inventory, vehicles, pledged securities
        and cash with a documented valuation; receivables only when valued; never a guarantee). Excluding a value is not a
        release. A guarantee has a scope and a limit, never an asset value. After publication a security that ends is set to
        Released, not removed.
      </p>
      {securities.length > 0 ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr><th>Security</th><th>Holder</th><th>Rank</th><th>Status</th><th>Value or limit</th><th>In loan-to-value</th><th>Documents</th><th><span className="visually-hidden">Actions</span></th></tr>
            </thead>
            <tbody>
              {securities.map((security, index) => (
                <tr key={security.id}>
                  <td>
                    {securityTypeLabel(security.security_type)}
                    {security.is_main ? <> <span className="admin-pill">Main</span></> : null}
                    {security.description ? <small className="muted"> · {security.description}</small> : null}
                  </td>
                  <td>{security.holder_name || "-"}</td>
                  <td>{security.rank ?? "-"}</td>
                  <td>{securityStatusText[(security.status || "") as SecurityStatusOption] ?? security.status}</td>
                  <td>
                    {security.is_guarantee
                      ? security.undertaking_limit_minor !== null ? <Money amountMinor={security.undertaking_limit_minor} currency={loan.currency} /> : "-"
                      : security.value_minor !== null ? <Money amountMinor={security.value_minor} currency={loan.currency} /> : "-"}
                    {security.valuation_currency && security.valuation_amount_minor !== null ? (
                      <small className="muted">
                        {" "}from <Money amountMinor={security.valuation_amount_minor} currency={security.valuation_currency} /> at {security.valuation_fx_rate}
                        {security.valuation_fx_rate_date ? ` (${formatDate(security.valuation_fx_rate_date)})` : ""}
                      </small>
                    ) : null}
                  </td>
                  <td>{security.is_guarantee ? "Never" : security.status === "released" ? "No (released)" : security.counts_in_ltv ? "Yes" : "No"}</td>
                  <td>{security.documents.length ? security.documents.map((document) => document.display_name || "Document").join(", ") : "-"}</td>
                  <td>
                    {canMove ? (
                      <>
                        <button aria-label={`Move ${securityTypeLabel(security.security_type)} up`} className="link" disabled={busy || index === 0} onClick={() => moveSecurity(security.id, "up")} type="button">↑</button>{" "}
                        <button aria-label={`Move ${securityTypeLabel(security.security_type)} down`} className="link" disabled={busy || index === securities.length - 1} onClick={() => moveSecurity(security.id, "down")} type="button">↓</button>{" · "}
                      </>
                    ) : null}
                    <button className="link" onClick={() => setDraft(securityDraft(security))} type="button">Edit</button>
                    {!security.is_main && security.status !== "released" ? (
                      <>
                        {" · "}
                        <button className="link" disabled={busy} onClick={() => (isFixturePreview ? setPreview(`The security would become the main security of ${loan.id}.`) : makeMain.mutate({ loanId: loan.id, securityId: security.id }))} type="button">Make main</button>
                      </>
                    ) : null}
                    {loan.status === "draft" && securities.length > 1 ? (
                      <>
                        {" · "}
                        <button className="link" disabled={busy} onClick={() => (isFixturePreview ? setPreview(`The security would be removed from ${loan.id}.`) : remove.mutate({ loanId: loan.id, securityId: security.id }))} type="button">Remove</button>
                      </>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : query.error ? (
        // Regression S09: a failed load is not "no security".
        <Banner tone="bad" title="Could not load the securities">
          {errorMessage(query.error)} <Button onClick={() => void query.refetch()} size="sm">Retry</Button>
        </Banner>
      ) : (
        <p className="muted">{query.isLoading ? "Loading the securities..." : "No security is recorded yet. The loan's collateral fields create the first one."}</p>
      )}
      {draft ? (
        <div className="admin-form-panel">
          <FieldGrid>
            <SelectInput<LoanCollateralType> label="Security type" onChange={(value) => set({ securityType: value })} optionLabel={securityTypeLabel} options={typeOptions} value={draft.securityType as LoanCollateralType} />
            <TextInput label={guarantee ? "Guarantor" : "Owner / rights holder"} onChange={(value) => set({ holderName: value })} value={draft.holderName} />
            <TextInput hint="1 is first rank." integer label="Rank" onChange={(value) => set({ rank: value })} value={draft.rank} />
            <SelectInput<SecurityStatusOption> label="Status" onChange={(value) => set({ status: value })} optionLabel={(option) => securityStatusText[option]} options={SECURITY_STATUS_OPTIONS} value={draft.status} />
          </FieldGrid>
          <TextAreaInput label="Description" onChange={(value) => set({ description: value })} value={draft.description} />
          <TextInput hint="Public site, a few words, no borrower name or address, for example Residential building in Biel. Empty: the type is shown." label="Public asset name" onChange={(value) => set({ publicName: value })} value={draft.publicName} />
          {guarantee ? (
            <FieldGrid>
              <MoneyMinorInput currency={loan.currency} label="Guarantee limit minor units" onChange={(value) => set({ limit: value })} value={draft.limit} />
              <TextAreaInput label="Scope of the guarantee" onChange={(value) => set({ scope: value })} value={draft.scope} />
            </FieldGrid>
          ) : (
            <FieldGrid>
              <TextInput hint={`Empty or ${loan.currency} for a valuation in the loan currency.`} label="Valuation currency" onChange={(value) => set({ valuationCurrency: value.trim().toUpperCase().slice(0, 3) })} value={draft.valuationCurrency} />
              {foreignValuation ? (
                <>
                  <MoneyMinorInput currency={draft.valuationCurrency} label={`Value in ${draft.valuationCurrency} minor units`} onChange={(value) => set({ valuationAmount: value })} value={draft.valuationAmount} />
                  <TextInput hint={`One ${draft.valuationCurrency} in ${loan.currency}. The value in ${loan.currency} is calculated.`} label="Rate" onChange={(value) => set({ valuationFxRate: value })} value={draft.valuationFxRate} />
                  <TextInput label="Date of the rate" onChange={(value) => set({ valuationFxRateDate: value })} type="date" value={draft.valuationFxRateDate} />
                </>
              ) : (
                <MoneyMinorInput currency={loan.currency} label="Value minor units" onChange={(value) => set({ value })} value={draft.value} />
              )}
              <TextInput label="Valuation date" onChange={(value) => set({ valuationDate: value })} type="date" value={draft.valuationDate} />
              <TextInput label="Valuation basis" onChange={(value) => set({ valuationSource: value })} value={draft.valuationSource} />
              <TextInput label="Appraiser" onChange={(value) => set({ appraiser: value })} value={draft.appraiser} />
              <MoneyMinorInput currency={loan.currency} label="Prior-ranking debt minor units" onChange={(value) => set({ priorDebt: value })} value={draft.priorDebt} />
              <TextAreaInput label="Insurance" onChange={(value) => set({ insurance: value })} value={draft.insurance} />
              <label className="admin-checkbox-line">
                <input checked={countsInLtv} onChange={(event) => set({ countsInLtv: event.target.checked })} type="checkbox" />
                Counts in the loan-to-value (a documented valuation of a distinct asset)
              </label>
              <TextInput
                hint="Land register number, serial or chassis number, ISIN or securities account. Needed when several assets count in the loan-to-value; the same asset never counts twice."
                label="Asset reference"
                onChange={(value) => set({ assetReference: value })}
                value={draft.assetReference}
              />
            </FieldGrid>
          )}
          <fieldset className="col gap-8 admin-security-documents">
            <legend>Documents that show this security</legend>
            <p className="muted small">
              The files uploaded to this loan under Proof of securities and the borrower&apos;s Credit file documents. Only a checked
              file can serve as proof for the verification.
            </p>
            {borrowerDocuments.length ? (
              borrowerDocuments.map((document) => (
                <label className="admin-checkbox-line" key={document.id}>
                  <input
                    checked={draft.documentIds.includes(document.id)}
                    onChange={(event) =>
                      set({ documentIds: event.target.checked ? [...draft.documentIds, document.id] : draft.documentIds.filter((id) => id !== document.id) })
                    }
                    type="checkbox"
                  />
                  {document.display_name || "Document"}
                  <small className="muted">
                    {" "}· {document.source === "loan" ? "uploaded to this loan" : "borrower's Credit file"} · {document.checked ? "checked" : "waits for its check"}
                  </small>
                </label>
              ))
            ) : (
              <p className="muted">No document yet. Upload the proof files under Proof of securities (below), confirm their check, then link them here.</p>
            )}
          </fieldset>
          {draftError ? <Banner tone="bad" title="Check the security">{draftError}</Banner> : null}
          <Button disabled={Boolean(draftError) || busy} onClick={save} variant="primary">{draft.id ? "Save security" : "Add security"}</Button>{" "}
          <Button onClick={() => setDraft(null)}>Cancel</Button>
        </div>
      ) : (
        <Button onClick={() => setDraft(securityDraft())}>Add a security</Button>
      )}
      {create.error || update.error || remove.error || move.error || makeMain.error ? <Banner tone="bad" title="Could not save">{errorMessage(create.error ?? update.error ?? remove.error ?? move.error ?? makeMain.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Saved">{success}</Banner> : null}
    </>
  );
}

/**
 * U33-DEC-17: show a draft loan as Coming soon with the planned opening date, or stop. Q17 (18.7):
 * a draft Loan Originator offer too, as the server rule (QA 2026-12-04: the form refused it).
 */
function LoanComingSoonForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const businessDate = useAdminBusinessDate();
  const shown = Boolean(loan.coming_soon_at);
  const [plannedDate, setPlannedDate] = useState(loan.planned_opening_date ?? businessDate);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const announce = useV1LoansAdminLoansComingSoonCreate({
    mutation: {
      onSuccess: (result) => {
        setSuccess(`The loan is shown as Coming soon. Planned opening: ${formatDate(result.planned_opening_date ?? plannedDate)}.`);
        onDone();
      }
    }
  });
  const withdraw = useV1LoansAdminLoansComingSoonDestroy({
    mutation: {
      onSuccess: () => {
        setSuccess("The loan is no longer shown. The opening alerts asked for it will not be sent.");
        onDone();
      }
    }
  });
  const past = Boolean(plannedDate) && plannedDate < businessDate;
  const afterDeadline = Boolean(plannedDate && loan.funding_deadline && plannedDate > loan.funding_deadline);
  const unsecured = loan.collateral_type === "unsecured_exception";
  const draftOffer = loan.status === "draft" && ["direct", "originator_claim"].includes(loan.product_type ?? "direct");
  const busy = announce.isPending || withdraw.isPending;
  const blocked = !draftOffer || unsecured || !plannedDate || past || afterDeadline || busy;

  function save() {
    if (isFixturePreview) {
      setPreview(`Loan ${loan.id} would be shown as Coming soon, planned opening ${plannedDate}.`);
      return;
    }
    announce.mutate({ loanId: loan.id, data: { planned_opening_date: plannedDate, note: note.trim() } });
  }

  function stop() {
    if (isFixturePreview) {
      setPreview(`Loan ${loan.id} would no longer be shown as Coming soon.`);
      return;
    }
    withdraw.mutate({ loanId: loan.id });
  }

  const failure = announce.error ?? withdraw.error;
  return (
    <>
      <p className="muted admin-manage-hint">
        The loan stays a draft. Investors see it in Investment opportunities and on the website with the planned opening
        date, and they can ask for an email when it opens. The email goes out when you publish the loan, not on the planned
        date. Only a secured draft loan or Loan Originator offer can be shown.
      </p>
      {shown ? (
        <div className="admin-context-bar">
          <span>Shown as Coming soon since {formatDate(loan.coming_soon_at)}</span>
          <span>Planned opening: {formatDate(loan.planned_opening_date)}</span>
        </div>
      ) : null}
      <FieldGrid>
        <TextInput label="Planned opening date" onChange={setPlannedDate} required type="date" value={plannedDate} />
      </FieldGrid>
      <TextAreaInput hint="Internal: for example why the opening waits." label="Note" onChange={setNote} value={note} />
      {!draftOffer ? <Banner tone="bad" title="Not possible for this loan">Only a draft loan or Loan Originator offer can be shown as Coming soon.</Banner> : null}
      {unsecured ? <Banner tone="bad" title="Security needed">A loan without an eligible security cannot be shown to investors.</Banner> : null}
      {past ? <Banner tone="bad" title="Date in the past">The planned opening date cannot be in the past.</Banner> : null}
      {afterDeadline ? <Banner tone="bad" title="Date after the funding deadline">The planned opening date must be before the funding deadline ({formatDate(loan.funding_deadline)}).</Banner> : null}
      <OperationConfirmButton
        confirmLabel={shown ? "Change the date" : "Show as Coming soon"}
        description="Investors and website visitors see the loan and the planned opening date. Nothing can be invested yet."
        details={[
          { label: "Loan", value: loan.title },
          { label: "Planned opening date", value: plannedDate },
          { label: "Funding deadline", value: formatDate(loan.funding_deadline) }
        ]}
        disabled={blocked}
        onConfirm={save}
        title="Confirm Coming soon"
        variant="primary"
      >
        {shown ? "Change the date" : "Show as Coming soon"}
      </OperationConfirmButton>
      {shown ? (
        <OperationConfirmButton
          confirmLabel="Stop showing"
          description="The loan is hidden again. Investors who asked for an opening alert do not get it."
          details={[{ label: "Loan", value: loan.title }]}
          disabled={busy}
          onConfirm={stop}
          title="Stop showing as Coming soon"
          variant="danger"
        >
          Stop showing as Coming soon
        </OperationConfirmButton>
      ) : null}
      {failure ? <Banner tone="bad" title="Could not save">{errorMessage(failure)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Saved">{success}</Banner> : null}
    </>
  );
}

// U33-DEC-20: the figures of a financial year, by statement. Costs, assets and debts are positive.
function MoneyUnitsInput({ label, value, onChange, currency, hint, required = false }: { label: string; value: string; onChange: (value: string) => void; currency: string; hint?: string; required?: boolean }) {
  const decimals = minorUnitDecimalsForCurrency(currency);
  const minor = unitsToMinor(value, currency);
  const error = value.trim() && minor === null ? `Write the amount in ${currency} without separators, with at most ${decimals} decimals, for example 1250000.50.` : undefined;
  const helper = [minor !== null ? `${currency} ${formatMoneyMinor(minor, currency)}` : "", hint].filter(Boolean).join(" · ");
  return (
    <Field error={error} hint={helper} label={label}>
      <input aria-invalid={error ? true : undefined} aria-label={label} inputMode="decimal" onChange={(event) => onChange(event.target.value)} required={required} value={value} />
    </Field>
  );
}

const FINANCIAL_YEAR_GROUPS: Array<{ title: string; fields: Array<[keyof BorrowerFinancialYear, string]> }> = [
  {
    title: "Profit & loss",
    fields: [
      ["revenue_minor", "Revenue"],
      ["materials_costs_minor", "Materials & purchased services"],
      ["staff_costs_minor", "Staff costs"],
      ["other_operating_costs_minor", "Other operating costs"],
      ["depreciation_minor", "Depreciation"],
      ["operating_profit_minor", "Operating profit"],
      ["interest_expense_minor", "Interest expense"],
      ["profit_before_tax_minor", "Profit before tax"],
      ["income_tax_minor", "Income tax"],
      ["net_profit_minor", "Net profit"]
    ]
  },
  {
    title: "Balance sheet",
    fields: [
      ["cash_minor", "Cash"],
      ["trade_receivables_minor", "Trade receivables"],
      ["inventories_minor", "Inventories"],
      ["other_current_assets_minor", "Other current assets"],
      ["current_assets_minor", "Current assets"],
      ["property_plant_equipment_minor", "Property, plant & equipment"],
      ["other_non_current_assets_minor", "Other non-current assets"],
      ["total_assets_minor", "Total assets"],
      ["current_financial_debt_minor", "Current financial debt"],
      ["non_current_financial_debt_minor", "Non-current financial debt"],
      ["financial_debt_minor", "Financial debt"],
      ["trade_payables_minor", "Trade payables"],
      ["other_operating_liabilities_minor", "Other operating liabilities"],
      ["equity_minor", "Equity"]
    ]
  }
];

type YearDraft = { id: string | null; year: string; periodEnd: string; currency: string; sourceDocumentId: string; amounts: Record<string, string> };

function yearDraft(row?: BorrowerFinancialYear): YearDraft {
  const amounts: Record<string, string> = {};
  const currency = row?.currency ?? "CHF";
  for (const group of FINANCIAL_YEAR_GROUPS) {
    for (const [field] of group.fields) {
      const value = row?.[field];
      amounts[field] = typeof value === "number" ? minorToUnits(value, currency) : "";
    }
  }
  const year = row?.year ?? new Date().getFullYear() - 1;
  return { id: row?.id ?? null, year: String(year), periodEnd: row?.period_end ?? `${year}-12-31`, currency: row?.currency ?? "CHF", sourceDocumentId: row?.source_document?.id ?? "", amounts };
}

/** U33-DEC-20: the borrower's financial years, existing debt and document metadata. */
type BorrowerDocumentUploadDraft = {
  file: File | null;
  name: string;
  documentType: BorrowerDocumentTypeEnum;
  investorVisible: boolean;
  category: string;
  documentDate: string;
  periodLabel: string;
  issuer: string;
  version: string;
  status: string;
  note: string;
};

const BORROWER_DOCUMENT_TYPE_LABELS: Record<string, string> = {
  presentation: "Borrower presentation",
  financials: "Financial statements",
  kyb_evidence: "KYB/AML evidence",
  generic: "Borrower document",
  other: "Other"
};

function emptyBorrowerDocumentUpload(): BorrowerDocumentUploadDraft {
  return {
    file: null,
    name: "",
    documentType: BorrowerDocumentTypeEnum.generic,
    investorVisible: false,
    category: "",
    documentDate: "",
    periodLabel: "",
    issuer: "",
    version: "",
    status: "",
    note: ""
  };
}

function BorrowerCreditFileEditor({ borrower }: { borrower: BorrowerEntity }) {
  const queryClient = useQueryClient();
  const enabled = !isFixturePreview;
  const yearsQuery = useV1EntitiesAdminBorrowersFinancialYearsRetrieve(borrower.id, { query: { enabled, staleTime: 0 } });
  const debtQuery = useV1EntitiesAdminBorrowersDebtFacilitiesRetrieve(borrower.id, { query: { enabled, staleTime: 0 } });
  const documentsQuery = useV1EntitiesAdminBorrowersDocumentsList(borrower.id, { query: { enabled, staleTime: 0 } });
  const [yearEdit, setYearEdit] = useState<YearDraft | null>(null);
  const [debtEdit, setDebtEdit] = useState<{ id: string | null; facilityType: string; currency: string; balance: string; current: string; security: string; asAt: string; sourceDocumentId: string } | null>(null);
  const [documentEdit, setDocumentEdit] = useState<{ id: string; category: string; documentDate: string; periodLabel: string; issuer: string; version: string; status: string } | null>(null);
  // QA 2026-12-07: a file uploaded to the credit file, with its library details.
  const [uploadDraft, setUploadDraft] = useState<BorrowerDocumentUploadDraft | null>(null);
  const [checkSums, setCheckSums] = useState<Record<string, string>>({});
  const [checkNotes, setCheckNotes] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const refresh = (key: readonly unknown[]) => void queryClient.invalidateQueries({ queryKey: key });
  const yearsKey = getV1EntitiesAdminBorrowersFinancialYearsRetrieveQueryKey(borrower.id);
  const debtKey = getV1EntitiesAdminBorrowersDebtFacilitiesRetrieveQueryKey(borrower.id);
  const documentsKey = getV1EntitiesAdminBorrowersDocumentsListQueryKey(borrower.id);
  const done = (message: string, key: readonly unknown[]) => () => { setSuccess(message); setYearEdit(null); setDebtEdit(null); setDocumentEdit(null); refresh(key); };
  const createYear = useV1EntitiesAdminBorrowersFinancialYearsCreate({ mutation: { onSuccess: done("Financial year saved.", yearsKey) } });
  const updateYear = useV1EntitiesAdminBorrowersFinancialYearsUpdate({ mutation: { onSuccess: done("Financial year saved.", yearsKey) } });
  const removeYear = useV1EntitiesAdminBorrowersFinancialYearsDestroy({ mutation: { onSuccess: done("Financial year removed.", yearsKey) } });
  const createDebt = useV1EntitiesAdminBorrowersDebtFacilitiesCreate({ mutation: { onSuccess: done("Facility saved.", debtKey) } });
  const updateDebt = useV1EntitiesAdminBorrowersDebtFacilitiesUpdate({ mutation: { onSuccess: done("Facility saved.", debtKey) } });
  const removeDebt = useV1EntitiesAdminBorrowersDebtFacilitiesDestroy({ mutation: { onSuccess: done("Facility removed.", debtKey) } });
  const moveDebt = useV1EntitiesAdminBorrowersDebtFacilitiesMoveCreate({ mutation: { onSuccess: done("Order saved.", debtKey) } });
  const saveMetadata = useV1EntitiesAdminBorrowersDocumentsMetadataCreate({ mutation: { onSuccess: done("Document details saved.", documentsKey) } });
  const uploadDocument = useV1EntitiesAdminBorrowersDocumentsUploadCreate({
    mutation: { onSuccess: () => { setSuccess("Document uploaded. It waits for its check."); setUploadDraft(null); refresh(documentsKey); } }
  });
  const checkDocument = useV1EntitiesAdminBorrowersDocumentsCheckCreate({ mutation: { onSuccess: done("Check confirmed. The document can now be used.", documentsKey) } });
  const years: BorrowerFinancialYear[] = yearsQuery.data?.financial_years ?? [];
  const facilities: BorrowerDebtFacility[] = debtQuery.data?.debt_facilities ?? [];
  const documents: BorrowerDocument[] = documentsQuery.data ?? [];
  const error = createYear.error ?? updateYear.error ?? removeYear.error ?? createDebt.error ?? updateDebt.error ?? removeDebt.error ?? moveDebt.error ?? saveMetadata.error ?? uploadDocument.error ?? checkDocument.error;
  const busy = createYear.isPending || updateYear.isPending || createDebt.isPending || updateDebt.isPending || saveMetadata.isPending || uploadDocument.isPending || checkDocument.isPending;
  const documentLabel = (id: string) => {
    const document = documents.find((item) => item.id === id);
    if (!document) return id;
    return document.checked ? document.display_name : `${document.display_name} (waiting for check)`;
  };

  const yearAmounts: Record<string, number | null> = {};
  if (yearEdit) for (const [field, value] of Object.entries(yearEdit.amounts)) yearAmounts[field] = unitsToMinor(value, yearEdit.currency);
  const yearInvalid = yearEdit ? Object.values(yearEdit.amounts).some((value) => value.trim() !== "" && unitsToMinor(value, yearEdit.currency) === null) : false;
  const yearChecks = yearEdit ? financialYearCheckResults(yearAmounts) : [];
  // The year before the one being entered, as a reference next to each figure.
  const priorYear = yearEdit ? years.find((row) => row.year === Number(yearEdit.year) - 1 && row.id !== yearEdit.id) : undefined;

  function saveYear() {
    if (!yearEdit) return;
    const amounts = yearAmounts;
    const data = { year: intValue(yearEdit.year), period_end: yearEdit.periodEnd, currency: yearEdit.currency, source_document_id: yearEdit.sourceDocumentId || null, amounts };
    if (isFixturePreview) return setPreview(`Financial year ${data.year} would be saved for ${borrower.id}.`);
    if (yearEdit.id) updateYear.mutate({ borrowerId: borrower.id, financialYearId: yearEdit.id, data });
    else createYear.mutate({ borrowerId: borrower.id, data });
  }

  function saveDebt() {
    if (!debtEdit) return;
    const data = { facility_type: debtEdit.facilityType.trim(), currency: debtEdit.currency, balance_minor: unitsToMinor(debtEdit.balance, debtEdit.currency) ?? 0, current_portion_minor: debtEdit.current.trim() ? unitsToMinor(debtEdit.current, debtEdit.currency) : null, security_description: debtEdit.security.trim(), as_at: debtEdit.asAt, source_document_id: debtEdit.sourceDocumentId || null };
    if (isFixturePreview) return setPreview(`The facility "${data.facility_type}" would be saved for ${borrower.id}.`);
    if (debtEdit.id) updateDebt.mutate({ borrowerId: borrower.id, facilityId: debtEdit.id, data });
    else createDebt.mutate({ borrowerId: borrower.id, data });
  }

  function submitUpload() {
    if (!uploadDraft?.file) return;
    if (isFixturePreview) return setPreview(`"${uploadDraft.name.trim()}" would be uploaded to the credit file of ${borrower.legal_name}.`);
    uploadDocument.mutate({
      borrowerId: borrower.id,
      data: {
        // The schema types a binary upload as a string; the client sends it as form data.
        file: uploadDraft.file as unknown as string,
        display_name: uploadDraft.name.trim(),
        document_type: uploadDraft.documentType,
        investor_visible: uploadDraft.investorVisible,
        category: uploadDraft.category.trim(),
        document_date: uploadDraft.documentDate || null,
        period_label: uploadDraft.periodLabel.trim(),
        issuer: uploadDraft.issuer.trim(),
        version: uploadDraft.version.trim(),
        document_status: uploadDraft.status.trim(),
        note: uploadDraft.note.trim()
      }
    });
  }

  function confirmCheck(document: BorrowerDocument) {
    const data = { note: (checkNotes[document.id] ?? "").trim(), checksum_sha256: (checkSums[document.id] ?? "").trim() };
    if (isFixturePreview) return setPreview(`The check of "${document.display_name}" would be confirmed.`);
    checkDocument.mutate({ borrowerId: borrower.id, documentId: document.id, data });
  }

  function saveDocument() {
    if (!documentEdit) return;
    const data = { category: documentEdit.category.trim(), document_date: documentEdit.documentDate || null, period_label: documentEdit.periodLabel.trim(), issuer: documentEdit.issuer.trim(), version: documentEdit.version.trim(), document_status: documentEdit.status.trim() };
    if (isFixturePreview) return setPreview(`The document details would be saved for ${documentEdit.id}.`);
    saveMetadata.mutate({ borrowerId: borrower.id, documentId: documentEdit.id, data });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Enter the figures once, from the financial statements, in currency units (for example 1250000 or 1250000.50, no
        separators). Costs, assets and debts are positive amounts. Leave a detail empty when it is not in the statements;
        the details must add up to the totals, and the form shows each check while you type. Investors see the years, the
        key ratios and the existing debt in the credit file.
      </p>
      <h3>Financial years</h3>
      {years.length > 0 ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead><tr><th>Year</th><th>Revenue</th><th>Net profit</th><th>Total assets</th><th>Equity</th><th>Source</th><th><span className="visually-hidden">Actions</span></th></tr></thead>
            <tbody>
              {years.map((row) => (
                <tr key={row.id}>
                  <td>{row.year}</td>
                  <td>{row.revenue_minor !== null ? <Money amountMinor={row.revenue_minor} currency={row.currency} /> : "-"}</td>
                  <td>{row.net_profit_minor !== null ? <Money amountMinor={row.net_profit_minor} currency={row.currency} /> : "-"}</td>
                  <td>{row.total_assets_minor !== null ? <Money amountMinor={row.total_assets_minor} currency={row.currency} /> : "-"}</td>
                  <td>{row.equity_minor !== null ? <Money amountMinor={row.equity_minor} currency={row.currency} /> : "-"}</td>
                  <td>{row.source_document?.display_name ?? "-"}</td>
                  <td>
                    <button className="link" onClick={() => setYearEdit(yearDraft(row))} type="button">Edit</button>{" · "}
                    <button className="link" onClick={() => (isFixturePreview ? setPreview(`Financial year ${row.year} would be removed.`) : removeYear.mutate({ borrowerId: borrower.id, financialYearId: row.id }))} type="button">Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">No financial year is recorded.</p>}
      {yearEdit ? (
        <div className="admin-form-panel">
          <FieldGrid>
            <TextInput integer label="Financial year" onChange={(value) => setYearEdit({ ...yearEdit, year: value })} required value={yearEdit.year} />
            <TextInput label="Period end" onChange={(value) => setYearEdit({ ...yearEdit, periodEnd: value })} required type="date" value={yearEdit.periodEnd} />
            <SelectInput<string> label="Currency" onChange={(value) => setYearEdit({ ...yearEdit, currency: value })} optionLabel={(option) => option} options={["CHF", "EUR"]} value={yearEdit.currency} />
            <SelectInput<string> label="Source document" onChange={(value) => setYearEdit({ ...yearEdit, sourceDocumentId: value })} hint={documents.length ? "A document of Documents (below)." : "Upload the document under Documents (below) first."} optionLabel={(option) => (option ? documentLabel(option) : "None")} options={["", ...documents.map((item) => item.id)]} value={yearEdit.sourceDocumentId} />
          </FieldGrid>
          {FINANCIAL_YEAR_GROUPS.map((group) => (
            <fieldset key={group.title}>
              <legend>{group.title}</legend>
              <FieldGrid>
                {group.fields.map(([field, label]) => {
                  const prior = priorYear?.[field];
                  return (
                    <MoneyUnitsInput
                      currency={yearEdit.currency}
                      hint={typeof prior === "number" ? `${priorYear?.year}: ${priorYear?.currency} ${formatMoneyMinor(prior, priorYear?.currency ?? yearEdit.currency)}` : undefined}
                      key={field}
                      label={label}
                      onChange={(value) => setYearEdit({ ...yearEdit, amounts: { ...yearEdit.amounts, [field]: value } })}
                      value={yearEdit.amounts[field] ?? ""}
                    />
                  );
                })}
              </FieldGrid>
            </fieldset>
          ))}
          {yearChecks.length ? (
            <ul aria-label="Checks of the figures" className="admin-year-checks">
              {yearChecks.map((check) => (
                <li className={check.ok ? "ok" : "bad"} key={check.label}>
                  {check.ok ? "✓" : "✗"} {check.label}: {yearEdit.currency} {formatMoneyMinor(check.computed, yearEdit.currency)}
                  {check.ok ? null : ` (entered ${yearEdit.currency} ${formatMoneyMinor(check.total, yearEdit.currency)})`}
                </li>
              ))}
            </ul>
          ) : null}
          <Button disabled={busy || yearInvalid || yearChecks.some((check) => !check.ok)} onClick={saveYear} variant="primary">Save financial year</Button>{" "}
          <Button onClick={() => setYearEdit(null)}>Cancel</Button>
        </div>
      ) : <Button onClick={() => setYearEdit(yearDraft())}>Add a financial year</Button>}

      <h3>Existing debt</h3>
      {facilities.length > 0 ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead><tr><th>Facility</th><th>Balance</th><th>Due within a year</th><th>Security</th><th>At</th><th>Source</th><th><span className="visually-hidden">Actions</span></th></tr></thead>
            <tbody>
              {facilities.map((row, index) => (
                <tr key={row.id}>
                  <td>{row.facility_type}</td>
                  <td><Money amountMinor={row.balance_minor} currency={row.currency} /></td>
                  <td>{row.current_portion_minor !== null ? <Money amountMinor={row.current_portion_minor} currency={row.currency} /> : "-"}</td>
                  <td>{row.security_description || "-"}</td>
                  <td>{formatDate(row.as_at)}</td>
                  <td>{row.source_document?.display_name ?? "-"}</td>
                  <td>
                    <button aria-label={`Move ${row.facility_type} up`} className="link" disabled={busy || moveDebt.isPending || index === 0} onClick={() => (isFixturePreview ? setPreview("The facility would move up.") : moveDebt.mutate({ borrowerId: borrower.id, facilityId: row.id, data: { direction: "up" } }))} type="button">↑</button>{" "}
                    <button aria-label={`Move ${row.facility_type} down`} className="link" disabled={busy || moveDebt.isPending || index === facilities.length - 1} onClick={() => (isFixturePreview ? setPreview("The facility would move down.") : moveDebt.mutate({ borrowerId: borrower.id, facilityId: row.id, data: { direction: "down" } }))} type="button">↓</button>{" · "}
                    <button className="link" onClick={() => setDebtEdit({ id: row.id, facilityType: row.facility_type, currency: row.currency, balance: minorToUnits(row.balance_minor, row.currency), current: minorToUnits(row.current_portion_minor, row.currency), security: row.security_description, asAt: row.as_at, sourceDocumentId: row.source_document?.id ?? "" })} type="button">Edit</button>{" · "}
                    <button className="link" onClick={() => (isFixturePreview ? setPreview("The facility would be removed.") : removeDebt.mutate({ borrowerId: borrower.id, facilityId: row.id }))} type="button">Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">No existing debt is recorded.</p>}
      {debtEdit ? (
        <div className="admin-form-panel">
          <FieldGrid>
            <TextInput label="Facility" onChange={(value) => setDebtEdit({ ...debtEdit, facilityType: value })} required value={debtEdit.facilityType} />
            <SelectInput<string> label="Facility currency" onChange={(value) => setDebtEdit({ ...debtEdit, currency: value })} optionLabel={(option) => option} options={["CHF", "EUR"]} value={debtEdit.currency} />
            <MoneyUnitsInput currency={debtEdit.currency} label="Balance" onChange={(value) => setDebtEdit({ ...debtEdit, balance: value })} required value={debtEdit.balance} />
            <MoneyUnitsInput currency={debtEdit.currency} label="Due within a year" onChange={(value) => setDebtEdit({ ...debtEdit, current: value })} value={debtEdit.current} />
            <TextInput label="At date" onChange={(value) => setDebtEdit({ ...debtEdit, asAt: value })} required type="date" value={debtEdit.asAt} />
            <SelectInput<string> label="Facility source document" onChange={(value) => setDebtEdit({ ...debtEdit, sourceDocumentId: value })} hint={documents.length ? "A document of Documents (below)." : "Upload the document under Documents (below) first."} optionLabel={(option) => (option ? documentLabel(option) : "None")} options={["", ...documents.map((item) => item.id)]} value={debtEdit.sourceDocumentId} />
          </FieldGrid>
          <TextAreaInput label="Security of the facility" onChange={(value) => setDebtEdit({ ...debtEdit, security: value })} value={debtEdit.security} />
          <Button disabled={busy || !debtEdit.facilityType.trim() || unitsToMinor(debtEdit.balance, debtEdit.currency) === null || (debtEdit.current.trim() !== "" && unitsToMinor(debtEdit.current, debtEdit.currency) === null) || !debtEdit.asAt} onClick={saveDebt} variant="primary">Save facility</Button>{" "}
          <Button onClick={() => setDebtEdit(null)}>Cancel</Button>
        </div>
      ) : <Button onClick={() => setDebtEdit({ id: null, facilityType: "", currency: borrower.financials_currency || "CHF", balance: "", current: "", security: "", asAt: "", sourceDocumentId: "" })}>Add a facility</Button>}

      <h3>Documents</h3>
      <p className="muted">
        PDF, PNG or JPEG, up to 20 MB. A financial year or a facility can name a document as its source, and a security can
        use it as proof. The platform does not open a file before its check: scan the original file on your computer with your
        malware scanner, then enter its SHA-256 (on a Mac: <code>shasum -a 256 file.pdf</code>). The check is accepted only
        when it matches the uploaded copy. Investors see a document only when "Show to investors" is on and the check is done.
      </p>
      {documents.length > 0 ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead><tr><th>Document</th><th>Category</th><th>Date or period</th><th>Issuer</th><th>Version</th><th>Status</th><th>Check</th><th><span className="visually-hidden">Actions</span></th></tr></thead>
            <tbody>
              {documents.map((row) => (
                <tr key={row.id}>
                  <td>{row.display_name}{row.investor_visible ? null : <small className="muted"> · internal</small>}</td>
                  <td>{row.category || "-"}</td>
                  <td>{[row.document_date ? formatDate(row.document_date) : "", row.period_label].filter(Boolean).join(" · ") || "-"}</td>
                  <td>{row.issuer || "-"}</td>
                  <td>{row.version || "-"}</td>
                  <td>{row.document_status || "-"}</td>
                  <td>
                    {row.checked ? (
                      <Chip tone="ok">Checked</Chip>
                    ) : (
                      <div className="col gap-4 admin-document-check">
                        <Chip tone="warn">Waiting for check</Chip>
                        <span className="muted small">Uploaded copy SHA-256: <code>{row.checksum_sha256}</code></span>
                        <input aria-label={`SHA-256 of the scanned ${row.display_name}`} onChange={(event) => setCheckSums({ ...checkSums, [row.id]: event.target.value })} placeholder="SHA-256 of the scanned file" value={checkSums[row.id] ?? ""} />
                        <input aria-label={`How ${row.display_name} was checked`} onChange={(event) => setCheckNotes({ ...checkNotes, [row.id]: event.target.value })} placeholder="How was it checked?" value={checkNotes[row.id] ?? ""} />
                        <Button disabled={busy || (checkNotes[row.id] ?? "").trim().length < 5 || !(checkSums[row.id] ?? "").trim()} onClick={() => confirmCheck(row)} size="sm">Confirm check</Button>
                      </div>
                    )}
                  </td>
                  <td><button className="link" onClick={() => setDocumentEdit({ id: row.id, category: row.category, documentDate: row.document_date ?? "", periodLabel: row.period_label, issuer: row.issuer, version: row.version, status: row.document_status })} type="button">Edit details</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">No document is uploaded for this borrower.</p>}
      {uploadDraft ? (
        <div aria-label="Upload a borrower document" className="admin-form-panel" role="form">
          <FieldGrid>
            <Field hint="PDF, PNG or JPEG, up to 20 MB." label="File">
              <input accept="application/pdf,image/png,image/jpeg" aria-label="File" onChange={(event) => setUploadDraft({ ...uploadDraft, file: event.target.files?.[0] ?? null })} type="file" />
            </Field>
            <TextInput hint="The name that the credit file shows." label="Document name" onChange={(value) => setUploadDraft({ ...uploadDraft, name: value })} required value={uploadDraft.name} />
            <SelectInput<BorrowerDocumentTypeEnum> label="Document type" onChange={(value) => setUploadDraft({ ...uploadDraft, documentType: value })} optionLabel={(option) => BORROWER_DOCUMENT_TYPE_LABELS[option] ?? option} options={Object.values(BorrowerDocumentTypeEnum)} value={uploadDraft.documentType} />
            <TextInput hint="For example Financial statements, Company, Security, Contract." label="Category" onChange={(value) => setUploadDraft({ ...uploadDraft, category: value })} value={uploadDraft.category} />
            <TextInput label="Document date" onChange={(value) => setUploadDraft({ ...uploadDraft, documentDate: value })} type="date" value={uploadDraft.documentDate} />
            <TextInput hint="For example FY 2025." label="Period" onChange={(value) => setUploadDraft({ ...uploadDraft, periodLabel: value })} value={uploadDraft.periodLabel} />
            <TextInput label="Issuer" onChange={(value) => setUploadDraft({ ...uploadDraft, issuer: value })} value={uploadDraft.issuer} />
            <TextInput label="Version" onChange={(value) => setUploadDraft({ ...uploadDraft, version: value })} value={uploadDraft.version} />
            <TextInput hint="For example Final, Signed, Registered." label="Document status" onChange={(value) => setUploadDraft({ ...uploadDraft, status: value })} value={uploadDraft.status} />
          </FieldGrid>
          <label className="check-row">
            <input checked={uploadDraft.investorVisible} onChange={(event) => setUploadDraft({ ...uploadDraft, investorVisible: event.target.checked })} type="checkbox" />
            Show to investors (after the check).
          </label>
          <TextAreaInput label="Admin note" onChange={(value) => setUploadDraft({ ...uploadDraft, note: value })} value={uploadDraft.note} />
          <Button disabled={busy || !uploadDraft.file || !uploadDraft.name.trim()} onClick={submitUpload} variant="primary">Upload document</Button>{" "}
          <Button onClick={() => setUploadDraft(null)}>Cancel</Button>
        </div>
      ) : <Button onClick={() => setUploadDraft(emptyBorrowerDocumentUpload())}>Upload document</Button>}
      {documentEdit ? (
        <div className="admin-form-panel">
          <FieldGrid>
            <TextInput hint="For example Financial statements, Company, Security, Contract." label="Category" onChange={(value) => setDocumentEdit({ ...documentEdit, category: value })} value={documentEdit.category} />
            <TextInput label="Document date" onChange={(value) => setDocumentEdit({ ...documentEdit, documentDate: value })} type="date" value={documentEdit.documentDate} />
            <TextInput hint="For example FY 2025." label="Period" onChange={(value) => setDocumentEdit({ ...documentEdit, periodLabel: value })} value={documentEdit.periodLabel} />
            <TextInput label="Issuer" onChange={(value) => setDocumentEdit({ ...documentEdit, issuer: value })} value={documentEdit.issuer} />
            <TextInput label="Version" onChange={(value) => setDocumentEdit({ ...documentEdit, version: value })} value={documentEdit.version} />
            <TextInput hint="For example Final, Signed, Registered." label="Document status" onChange={(value) => setDocumentEdit({ ...documentEdit, status: value })} value={documentEdit.status} />
          </FieldGrid>
          <Button disabled={busy} onClick={saveDocument} variant="primary">Save details</Button>{" "}
          <Button onClick={() => setDocumentEdit(null)}>Cancel</Button>
        </div>
      ) : null}
      {error ? <Banner tone="bad" title="Could not save">{errorMessage(error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Saved">{success}</Banner> : null}
    </>
  );
}

const LOAN_HISTORY_LABELS: Record<string, string> = {
  created: "Loan created",
  updated: "Loan details changed",
  published: "Published",
  funding_closed: "Funding closed",
  funding_close_failed: "Funding close failed",
  disbursed: "Paid out to the borrower",
  funding_cancelled: "Funding cancelled",
  originator_subscription_activated: "Originator subscription activated",
  schedule_generated: "Schedule generated",
  servicing_status_changed: "Servicing status changed",
  recovery_recorded: "Recovery payment recorded",
  write_off_recorded: "Write-off recorded",
  status_thresholds_changed: "Late and default days changed",
  contract_terminated: "Contract terminated",
  coming_soon_announced: "Shown as Coming soon",
  coming_soon_withdrawn: "No longer shown as Coming soon",
  "loan.security_added": "Security added",
  "loan.security_changed": "Security changed",
  "loan.security_removed": "Security removed",
  "loan.security_moved": "Security moved",
  "loan.credit_check_saved": "Check saved",
  "loan.credit_check_removed": "Check removed",
  "loan.credit_check_moved": "Check moved",
  "loan.monitoring_set": "Monitoring changed",
  "loan.reporting_plan_set": "Reporting plan changed",
  "loan.schedule_recalculated_after_early_repayment": "Schedule recalculated after an early repayment",
  "servicing.recovery_stage_recorded": "Recovery stage recorded",
  "servicing.recovery_stage_removed": "Recovery stage removed"
};

// Details worth a line in the history; ids and technical keys stay in the audit log.
const LOAN_HISTORY_DETAIL_LABELS: Array<[string, string]> = [
  ["reason", "Reason"],
  ["title", "Title"],
  ["security_type", "Security"],
  ["status", "Status"],
  ["occurred_on", "Date"],
  ["planned_opening_date", "Planned opening"],
  ["terminated_on", "Terminated on"],
  ["late_threshold_days", "Late from day"],
  ["default_threshold_days", "Default from day"],
  ["changed_fields", "Changed"]
];

function loanHistoryDetails(details: unknown): string {
  if (!details || typeof details !== "object") return "";
  const record = details as Record<string, unknown>;
  // U33-DEC-09: the late/default days now in use and where they come from.
  const effective = record.effective && typeof record.effective === "object" ? (record.effective as Record<string, unknown>) : null;
  const days = effective ? [`Late from day ${String(effective.late_days)}, Default from day ${String(effective.default_days)} (${labelize(String(effective.source ?? ""))})`] : [];
  return days.concat(LOAN_HISTORY_DETAIL_LABELS.flatMap(([key, label]) => {
    const value = record[key];
    if (value === null || value === undefined || value === "") return [];
    const text = Array.isArray(value) ? value.map(String).join(", ") : typeof value === "object" ? "" : String(value);
    return text ? [`${label}: ${key.endsWith("_type") || key === "status" ? labelize(text) : text}`] : [];
  })).join(" · ");
}

/** The loan's events and the audit entries about it, newest first (loan Manage -> "Loan history"). */
function LoanHistoryPanel({ loan }: { loan: Loan }) {
  const historyQuery = useV1LoansAdminLoansHistoryRetrieve(loan.id, { query: { enabled: !isFixturePreview, staleTime: 0 } });
  const entries = historyQuery.data?.entries ?? [];
  if (isFixturePreview) return <p className="muted admin-manage-hint">The loan history is read from the server; the preview has none.</p>;
  if (historyQuery.error) return <Banner tone="bad" title="Could not load the loan history">{errorMessage(historyQuery.error)}</Banner>;
  if (historyQuery.isLoading) return <p className="muted admin-manage-hint">Loading the loan history...</p>;
  if (!entries.length) return <Empty icon="clock" title="Nothing recorded yet" />;
  return (
    <div className="admin-table-wrap">
      <table aria-label="Loan history" className="admin-table">
        <thead><tr><th>When</th><th>What</th><th>Details</th><th>By</th></tr></thead>
        <tbody>
          {entries.map((entry) => {
            const statusChange = entry.previous_status && entry.new_status && entry.previous_status !== entry.new_status ? `${labelize(entry.previous_status)} → ${labelize(entry.new_status)}` : "";
            const details = [statusChange, entry.note, loanHistoryDetails(entry.details)].filter(Boolean).join(" · ");
            return (
              <tr key={`${entry.kind}-${entry.id}`}>
                <td className="mono">{formatDateTime(entry.occurred_at)}</td>
                <td>{LOAN_HISTORY_LABELS[entry.code] ?? labelize(entry.code.replace(/^[a-z_]+\./, ""))}</td>
                <td>{details || "-"}</td>
                <td>{entry.actor}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** U33-DEC-20: the loan's recorded checks and how it is followed ("Checks & updates"). */
type CheckStatusOption = "" | "received" | "reviewed";
const CHECK_STATUS_OPTIONS: CheckStatusOption[] = ["reviewed", "received", ""];
const checkStatusText: Record<CheckStatusOption, string> = { reviewed: "Reviewed", received: "Received", "": "No status" };
// The design's standard reporting plan (U33-DEC-20), offered as a starting point.
const STANDARD_REPORTING_PLAN = [
  { when: "At closing", title: "Signed loan & security records", body: "Executed agreements and confirmation of the security arrangements." },
  { when: "After each year-end", title: "Annual financial statements", body: "Balance sheet and profit & loss for the completed financial year." },
  { when: "When something changes", title: "Project & security updates", body: "Relevant changes to the project, repayments or security documents." }
];

function LoanCreditChecksForm({ loan }: { loan: Loan }) {
  const businessDate = useAdminBusinessDate();
  const queryClient = useQueryClient();
  const query = useV1LoansAdminLoansCreditChecksRetrieve(loan.id, { query: { enabled: !isFixturePreview, staleTime: 0 } });
  const [draft, setDraft] = useState<{ id: string | null; name: string; result: string; source: string; checkedOn: string; status: CheckStatusOption } | null>(null);
  const [frequency, setFrequency] = useState<string | null>(null);
  const [plan, setPlan] = useState<{ status: "" | "proposed" | "agreed"; milestones: Array<{ when: string; title: string; body: string }> } | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const [repaymentSource, setRepaymentSource] = useState<string | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: getV1LoansAdminLoansCreditChecksRetrieveQueryKey(loan.id) });
  const create = useV1LoansAdminLoansCreditChecksCreate({ mutation: { onSuccess: () => { setSuccess("Check saved."); setDraft(null); refresh(); } } });
  const update = useV1LoansAdminLoansCreditChecksUpdate({ mutation: { onSuccess: () => { setSuccess("Check saved."); setDraft(null); refresh(); } } });
  const remove = useV1LoansAdminLoansCreditChecksDestroy({ mutation: { onSuccess: () => { setSuccess("Check removed."); refresh(); } } });
  const moveCheck = useV1LoansAdminLoansCreditChecksMoveCreate({ mutation: { onSuccess: () => { setSuccess("Order saved."); refresh(); } } });
  const monitoring = useV1LoansAdminLoansMonitoringCreate({ mutation: { onSuccess: () => { setSuccess("Monitoring saved."); refresh(); } } });
  const sourceMutation = useV1LoansAdminLoansRepaymentSourceCreate({ mutation: { onSuccess: () => { setSuccess("Source of repayment saved."); setRepaymentSource(null); refresh(); } } });
  const savePlan = useV1LoansAdminLoansReportingPlanUpdate({ mutation: { onSuccess: () => { setSuccess("Reporting plan saved."); setPlan(null); refresh(); } } });
  const recordedPlan = { status: (query.data?.reporting_plan_status ?? "") as "" | "proposed" | "agreed", milestones: (query.data?.reporting_milestones ?? []).map((item) => ({ when: item.when, title: item.title, body: item.body ?? "" })) };
  const planDraft = plan ?? recordedPlan;
  const planIncomplete = planDraft.milestones.some((item) => !item.when.trim() || !item.title.trim()) || (planDraft.milestones.length > 0 && !planDraft.status);
  const checks: LoanCreditCheck[] = query.data?.checks ?? [];
  const frequencyText = frequency ?? query.data?.monitoring_frequency ?? "";
  const focusText = focus ?? query.data?.monitoring_focus ?? "";
  const sourceText = repaymentSource ?? query.data?.repayment_source ?? "";
  const future = Boolean(draft?.checkedOn) && (draft?.checkedOn ?? "") > businessDate;
  const blocked = !draft || !draft.name.trim() || !draft.result.trim() || future || create.isPending || update.isPending;

  function saveCheck() {
    if (!draft) return;
    const data = { name: draft.name.trim(), result: draft.result.trim(), source: draft.source.trim(), checked_on: draft.checkedOn || null, status: draft.status };
    if (isFixturePreview) return setPreview(`The check "${data.name}" would be saved for ${loan.id}.`);
    if (draft.id) update.mutate({ loanId: loan.id, checkId: draft.id, data });
    else create.mutate({ loanId: loan.id, data });
  }

  function saveReportingPlan() {
    const data = { status: planDraft.milestones.length ? planDraft.status : "", milestones: planDraft.milestones.map((item) => ({ when: item.when.trim(), title: item.title.trim(), body: item.body.trim() })) } as const;
    if (isFixturePreview) return setPreview(`The reporting plan (${data.milestones.length} steps) would be saved for ${loan.id}.`);
    savePlan.mutate({ loanId: loan.id, data });
  }

  function saveRepaymentSource() {
    if (isFixturePreview) return setPreview(`The source of repayment would be saved for ${loan.id}.`);
    sourceMutation.mutate({ loanId: loan.id, data: { text: sourceText.trim() } });
  }

  function saveMonitoring() {
    if (isFixturePreview) return setPreview(`The monitoring text would be saved for ${loan.id}.`);
    monitoring.mutate({ loanId: loan.id, data: { frequency: frequencyText.trim(), focus: focusText.trim() } });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Write what was checked, the result as a fact, the source and the date. No rating and no opinion on the business.
        Loan notes and recovery stages are shown with the checks.
      </p>
      {checks.length > 0 ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead><tr><th>Check</th><th>Result</th><th>Source</th><th>Date</th><th>Status</th><th><span className="visually-hidden">Actions</span></th></tr></thead>
            <tbody>
              {checks.map((check, index) => (
                <tr key={check.id}>
                  <td>{check.name}</td>
                  <td>{check.result}</td>
                  <td>{check.source || "-"}</td>
                  <td>{check.checked_on ? formatDate(check.checked_on) : "-"}</td>
                  <td>{checkStatusText[(check.status || "") as CheckStatusOption] ?? check.status}</td>
                  <td>
                    <button aria-label={`Move ${check.name} up`} className="link" disabled={moveCheck.isPending || index === 0} onClick={() => (isFixturePreview ? setPreview("The check would move up.") : moveCheck.mutate({ loanId: loan.id, checkId: check.id, data: { direction: "up" } }))} type="button">↑</button>{" "}
                    <button aria-label={`Move ${check.name} down`} className="link" disabled={moveCheck.isPending || index === checks.length - 1} onClick={() => (isFixturePreview ? setPreview("The check would move down.") : moveCheck.mutate({ loanId: loan.id, checkId: check.id, data: { direction: "down" } }))} type="button">↓</button>{" · "}
                    <button className="link" onClick={() => setDraft({ id: check.id, name: check.name, result: check.result, source: check.source, checkedOn: check.checked_on ?? "", status: (check.status || "") as CheckStatusOption })} type="button">Edit</button>{" · "}
                    <button className="link" onClick={() => (isFixturePreview ? setPreview("The check would be removed.") : remove.mutate({ loanId: loan.id, checkId: check.id }))} type="button">Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">{query.isLoading ? "Loading the checks..." : "No check is recorded for this loan."}</p>}
      {draft ? (
        <div className="admin-form-panel">
          <FieldGrid>
            <TextInput label="What was checked" onChange={(value) => setDraft({ ...draft, name: value })} required value={draft.name} />
            <TextInput label="Source" onChange={(value) => setDraft({ ...draft, source: value })} value={draft.source} />
            <TextInput label="Check date" onChange={(value) => setDraft({ ...draft, checkedOn: value })} type="date" value={draft.checkedOn} />
            <SelectInput<CheckStatusOption> hint="Investors see it as a chip next to the check." label="Check status" onChange={(value) => setDraft({ ...draft, status: value })} optionLabel={(option) => checkStatusText[option]} options={CHECK_STATUS_OPTIONS} value={draft.status} />
          </FieldGrid>
          <TextAreaInput label="Result" onChange={(value) => setDraft({ ...draft, result: value })} required value={draft.result} />
          {future ? <Banner tone="bad" title="Date in the future">The date of a check cannot be in the future.</Banner> : null}
          <Button disabled={blocked} onClick={saveCheck} variant="primary">Save check</Button>{" "}
          <Button onClick={() => setDraft(null)}>Cancel</Button>
        </div>
      ) : <Button onClick={() => setDraft({ id: null, name: "", result: "", source: "", checkedOn: businessDate, status: "reviewed" })}>Add a check</Button>}
      <h3>Monitoring</h3>
      <TextAreaInput hint="For example Quarterly, with the annual financial statements." label="How often" onChange={setFrequency} value={frequencyText} />
      <TextAreaInput hint="For example order intake and cash generation." label="What is followed" onChange={setFocus} value={focusText} />
      <Button disabled={monitoring.isPending} onClick={saveMonitoring}>Save monitoring</Button>
      <h3>Source of repayment</h3>
      <TextAreaInput hint="Investor-facing (credit file, Financials). Where the money to repay comes from, as facts." label="Source of repayment" onChange={setRepaymentSource} value={sourceText} />
      <Button disabled={sourceMutation.isPending} onClick={saveRepaymentSource}>Save source of repayment</Button>
      <h3>Reporting over the loan term</h3>
      <p className="muted admin-manage-hint">
        What the borrower reports and when. A proposed plan tells investors that the requirements and dates are still to be
        agreed. Leave the plan empty when nothing is planned.
      </p>
      {planDraft.milestones.map((item, index) => (
        <div className="admin-form-panel" key={index}>
          <FieldGrid>
            <TextInput label={`When (step ${index + 1})`} onChange={(value) => setPlan({ ...planDraft, milestones: planDraft.milestones.map((row, at) => (at === index ? { ...row, when: value } : row)) })} required value={item.when} />
            <TextInput label={`What is reported (step ${index + 1})`} onChange={(value) => setPlan({ ...planDraft, milestones: planDraft.milestones.map((row, at) => (at === index ? { ...row, title: value } : row)) })} required value={item.title} />
          </FieldGrid>
          <TextAreaInput label={`Details (step ${index + 1})`} onChange={(value) => setPlan({ ...planDraft, milestones: planDraft.milestones.map((row, at) => (at === index ? { ...row, body: value } : row)) })} rows={2} value={item.body} />
          <button className="link" onClick={() => setPlan({ ...planDraft, milestones: planDraft.milestones.filter((_, at) => at !== index) })} type="button">Remove step {index + 1}</button>
        </div>
      ))}
      <div className="row gap-8 wrap">
        {planDraft.milestones.length < 8 ? <Button onClick={() => setPlan({ ...planDraft, milestones: [...planDraft.milestones, { when: "", title: "", body: "" }] })}>Add a step</Button> : null}
        {planDraft.milestones.length === 0 ? <Button onClick={() => setPlan({ status: "proposed", milestones: STANDARD_REPORTING_PLAN })}>Use the standard plan</Button> : null}
      </div>
      {planDraft.milestones.length > 0 ? (
        <SelectInput<"" | "proposed" | "agreed"> label="Plan status" onChange={(value) => setPlan({ ...planDraft, status: value })} optionLabel={(option) => ({ "": "Choose", proposed: "Proposed plan (still to be agreed)", agreed: "Agreed plan" })[option]} options={["", "proposed", "agreed"]} value={planDraft.status} />
      ) : null}
      {plan ? (
        <div className="row gap-8 wrap">
          <Button disabled={savePlan.isPending || planIncomplete} onClick={saveReportingPlan} variant="primary">{planDraft.milestones.length ? "Save reporting plan" : "Remove the reporting plan"}</Button>
          <Button onClick={() => setPlan(null)}>Discard changes</Button>
        </div>
      ) : null}
      {create.error || update.error || remove.error || monitoring.error || moveCheck.error || savePlan.error ? <Banner tone="bad" title="Could not save">{errorMessage(create.error ?? update.error ?? remove.error ?? monitoring.error ?? moveCheck.error ?? savePlan.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Saved">{success}</Banner> : null}
    </>
  );
}

// Examples only: the admin writes the title of the real step; there is no fixed workflow (U33-DEC-22).
// Q16 (2026-11-13): the standard English stage names (the server keeps the key for the German names
// of 18.13); "own" lets the admin type an own title.
const STANDARD_RECOVERY_STAGES: Array<[string, string]> = [
  ["reminder_sent", "Reminder sent"],
  ["formal_notice", "Formal notice"],
  ["enforcement_of_security", "Enforcement of the security"],
  ["debt_collection", "Debt collection proceedings"],
  ["claim_in_insolvency", "Claim filed in insolvency"],
  ["sale_of_security", "Sale of the security"],
  ["recovery_closed", "Recovery closed"],
  ["agreement_terminated", "Loan agreement terminated"]
];
const STAGE_OPTIONS = [...STANDARD_RECOVERY_STAGES.map(([key]) => key), "own"];
const RECOVERY_RESULTS: Array<[string, string]> = [
  ["full", "Full recovery"],
  ["partial", "Partial recovery"],
  ["none", "No recovery"]
];
const recoveryResultText = (value: string | undefined) => RECOVERY_RESULTS.find(([key]) => key === value)?.[1] ?? "";

/** U33-DEC-22: the real stages of a late or defaulted loan, and the next step when it is known. */
function LoanRecoveryStagesForm({ loan, onPublishNote }: { loan: Loan; onPublishNote?: () => void }) {
  const businessDate = useAdminBusinessDate();
  const queryClient = useQueryClient();
  const stagesQuery = useV1ServicingAdminLoansRecoveryStagesRetrieve(loan.id, { query: { enabled: !isFixturePreview, staleTime: 0 } });
  const [kind, setKind] = useState<"done" | "next">("done");
  const [stageKey, setStageKey] = useState<string>("reminder_sent");
  const [result, setResult] = useState("");
  const [title, setTitle] = useState("");
  const [occurredOn, setOccurredOn] = useState(businessDate);
  const [investorNote, setInvestorNote] = useState("");
  const [removeId, setRemoveId] = useState<string | null>(null);
  const [removeReason, setRemoveReason] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: getV1ServicingAdminLoansRecoveryStagesRetrieveQueryKey(loan.id) });
  const record = useV1ServicingAdminLoansRecoveryStagesCreate({
    mutation: {
      onSuccess: (stage) => {
        setSuccess(stage.status === "next" ? `Next step saved: ${stage.title}.` : `Stage recorded: ${stage.title}.`);
        setTitle("");
        setResult("");
        setInvestorNote("");
        refresh();
      }
    }
  });
  const remove = useV1ServicingAdminLoansRecoveryStagesRemoveCreate({
    mutation: {
      onSuccess: (stage) => {
        setSuccess(`Removed: ${stage.title}.`);
        setRemoveId(null);
        setRemoveReason("");
        refresh();
      }
    }
  });
  const stages = stagesQuery.data?.stages ?? [];
  const active = stages.filter((stage) => !stage.removed_at);
  const removed = stages.filter((stage) => stage.removed_at);
  const futureDone = kind === "done" && occurredOn > businessDate;
  const pastNext = kind === "next" && Boolean(occurredOn) && occurredOn < businessDate;
  const own = stageKey === "own";
  const closing = stageKey === "recovery_closed";
  const missingResult = closing && kind === "done" && !result;
  const blocked = (own && !title.trim()) || (kind === "done" && !occurredOn) || futureDone || pastNext || missingResult || record.isPending;
  const shownTitle = own ? title.trim() : STANDARD_RECOVERY_STAGES.find(([key]) => key === stageKey)?.[1] ?? "";

  function submit() {
    const data = {
      status: kind,
      title: own ? title.trim() : "",
      standard_key: own ? "" : stageKey,
      recovery_result: (closing ? result : "") as "" | "full" | "partial" | "none",
      occurred_on: occurredOn || null,
      investor_note: investorNote.trim()
    };
    if (isFixturePreview) {
      setPreview(`${kind === "next" ? "Next step" : "Stage"} "${shownTitle}" would be recorded for ${loan.id}.`);
      return;
    }
    record.mutate({ loanId: loan.id, data });
  }

  function confirmRemove() {
    if (!removeId) return;
    if (isFixturePreview) {
      setPreview(`The stage would be removed for ${loan.id}.`);
      return;
    }
    remove.mutate({ loanId: loan.id, stageId: removeId, data: { reason: removeReason.trim() } });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Write what really happened, with its real date and a short note for lenders. Add the next step only when you know
        it; its date can stay empty. Lenders see the stages on their investment. Banxum follows up: do not ask lenders to
        act. To email lenders, publish a loan note.
      </p>
      {active.length > 0 ? (
        <div className="table-wrap admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr><th>Stage</th><th>Date</th><th>Note for lenders</th><th><span className="visually-hidden">Actions</span></th></tr>
            </thead>
            <tbody>
              {active.map((stage) => (
                <tr key={stage.id}>
                  <td>
                    {stage.status === "next" ? `Next step: ${stage.title}` : stage.title}
                    {stage.recovery_result ? <small className="muted"> · {recoveryResultText(stage.recovery_result)}</small> : null}
                  </td>
                  <td>{stage.occurred_on ? formatDate(stage.occurred_on) : "Not known"}</td>
                  <td>{stage.investor_note || "-"}</td>
                  <td><button className="link" onClick={() => setRemoveId(stage.id)} type="button">Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted">{stagesQuery.isLoading ? "Loading the stages..." : "No stage is recorded for this loan."}</p>
      )}
      {removed.length > 0 ? (
        <details className="admin-removed-stages">
          <summary>{removed.length} removed {removed.length === 1 ? "entry is" : "entries are"} kept for the audit</summary>
          <div className="table-wrap admin-table-wrap">
            <table aria-label="Removed recovery entries" className="admin-table">
              <thead><tr><th>Entry</th><th>Recorded</th><th>Removed</th><th>Reason</th></tr></thead>
              <tbody>
                {removed.map((stage) => (
                  <tr key={stage.id}>
                    <td>{stage.title}{stage.occurred_on ? <small className="muted"> · {formatDate(stage.occurred_on)}</small> : null}</td>
                    <td>{formatDateTime(stage.created_at)}{stage.recorded_by_email ? ` · ${stage.recorded_by_email}` : ""}</td>
                    <td>{stage.removed_at ? formatDateTime(stage.removed_at) : "-"}{stage.removed_by_email ? ` · ${stage.removed_by_email}` : ""}</td>
                    <td>{stage.removed_reason || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
      {removeId ? (
        <div className="admin-form-panel">
          <TextAreaInput label="Reason for the removal" onChange={setRemoveReason} required value={removeReason} />
          <Button disabled={!removeReason.trim() || remove.isPending} onClick={confirmRemove} variant="danger">Remove the stage</Button>{" "}
          <Button onClick={() => setRemoveId(null)}>Cancel</Button>
        </div>
      ) : null}
      <FieldGrid>
        <SelectInput<"done" | "next">
          label="Type"
          onChange={(value) => {
            setKind(value);
            setOccurredOn(value === "done" ? businessDate : "");
          }}
          optionLabel={(option) => (option === "done" ? "It happened" : "Next step")}
          options={["done", "next"]}
          value={kind}
        />
        <SelectInput<string>
          hint="A standard name, or your own title for a step that has none."
          label="Stage"
          onChange={(value) => {
            setStageKey(value);
            if (value !== "recovery_closed") setResult("");
          }}
          optionLabel={(option) => (option === "own" ? "Own title" : STANDARD_RECOVERY_STAGES.find(([key]) => key === option)?.[1] ?? option)}
          options={STAGE_OPTIONS}
          value={stageKey}
        />
        {own ? <TextInput label="Title" onChange={setTitle} required value={title} /> : null}
        {closing ? (
          <SelectInput<string>
            label="Result"
            onChange={setResult}
            optionLabel={(option) => (option ? recoveryResultText(option) : "Choose the result")}
            options={["", ...RECOVERY_RESULTS.map(([key]) => key)]}
            value={result}
          />
        ) : null}
        <TextInput hint={kind === "next" ? "Leave empty when the date is not known." : undefined} label={kind === "next" ? "Planned date" : "Date"} onChange={setOccurredOn} required={kind === "done"} type="date" value={occurredOn} />
      </FieldGrid>
      <TextAreaInput hint="Shown to the loan's lenders. Facts only." label="Note for lenders" onChange={setInvestorNote} value={investorNote} />
      {futureDone ? <Banner tone="bad" title="Date in the future">A stage that happened cannot have a future date.</Banner> : null}
      {pastNext ? <Banner tone="bad" title="Date in the past">The date of the next step cannot be in the past.</Banner> : null}
      <OperationConfirmButton
        confirmLabel={kind === "next" ? "Save next step" : "Record stage"}
        description={kind === "next" ? "The next step replaces the current one. Lenders see it on their investment." : "The stage is shown to the loan's lenders with its date and note."}
        details={[
          { label: "Loan", value: loan.title },
          { label: "Title", value: title.trim() || "-" },
          { label: "Date", value: occurredOn || "Not known" }
        ]}
        disabled={blocked}
        onConfirm={submit}
        title={kind === "next" ? "Confirm the next step" : "Confirm the stage"}
        variant="primary"
      >
        {kind === "next" ? "Save next step" : "Record stage"}
      </OperationConfirmButton>
      {record.error || remove.error ? <Banner tone="bad" title="Could not save">{errorMessage(record.error ?? remove.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? (
        <Banner tone="ok" title="Saved">
          {success} Lenders see it on their investment; they get no email for a stage.
          {onPublishNote ? <> <button className="link" onClick={onPublishNote} type="button">Email the lenders with a loan note</button></> : null}
        </Banner>
      ) : null}
    </>
  );
}

/** U33-DEC-09: record the contract termination date (separate from Default; never automatic). */
function LoanTerminationForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const businessDate = useAdminBusinessDate();
  const [terminatedOn, setTerminatedOn] = useState(loan.contract_terminated_on ?? businessDate);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1ServicingAdminLoansContractTerminationCreate({
    mutation: {
      onSuccess: (result) => {
        setSuccess(`Contract termination recorded for ${formatDate(result.contract_terminated_on ?? terminatedOn)}. The loan stays ${result.loan_status}.`);
        onDone();
      }
    }
  });
  const recorded = Boolean(loan.contract_terminated_on);
  const future = terminatedOn > businessDate;
  const blocked = recorded || !terminatedOn || future || !note.trim() || mutation.isPending;

  function submit() {
    if (isFixturePreview) {
      setPreview(`Contract termination on ${terminatedOn} would be recorded for ${loan.id}.`);
      return;
    }
    mutation.mutate({ loanId: loan.id, data: { terminated_on: terminatedOn, note: note.trim() } });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Default does not end the contract by itself. Record the termination when it happened, with the evidence in the
        note. It is recorded once. To tell lenders more, publish a loan note.
      </p>
      {recorded ? (
        <Banner tone="info" title="Termination already recorded">
          The contract was terminated on {formatDate(loan.contract_terminated_on ?? "")}.
        </Banner>
      ) : null}
      <FieldGrid>
        <TextInput label="Termination date" onChange={setTerminatedOn} required type="date" value={terminatedOn} />
      </FieldGrid>
      <TextAreaInput hint="Internal: for example the letter reference." label="Note" onChange={setNote} required value={note} />
      {future ? <Banner tone="bad" title="Date in the future">The termination date cannot be after today.</Banner> : null}
      <OperationConfirmButton
        confirmLabel="Record termination"
        description="The termination date is recorded in the loan history and shown to the loan's lenders. The loan status does not change."
        details={[
          { label: "Loan", value: loan.id },
          { label: "Status", value: loan.status },
          { label: "Termination date", value: terminatedOn }
        ]}
        disabled={blocked}
        onConfirm={submit}
        title="Confirm contract termination"
        variant="danger"
      >
        Record termination
      </OperationConfirmButton>
      {mutation.error ? <Banner tone="bad" title="Could not record the termination">{errorMessage(mutation.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Termination recorded">{success}</Banner> : null}
    </>
  );
}

function AdvanceScheduleTable({ rows, currency }: { rows: AdvanceRepaymentScheduleRow[]; currency: string }) {
  const totals = rows.reduce(
    (acc, row) => {
      acc.principal += row.principal_minor;
      acc.interest += row.interest_minor;
      acc.total += row.total_minor;
      return acc;
    },
    { principal: 0, interest: 0, total: 0 }
  );
  return (
    <div className="table-wrap admin-table-wrap">
      <table className="admin-table admin-schedule-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Due date</th>
            <th className="num">Principal</th>
            <th className="num">Interest</th>
            <th className="num">Instalment</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.installment_number}>
              <td>{row.installment_number}</td>
              <td>{formatDate(row.due_date)}</td>
              <td className="num"><Money amountMinor={row.principal_minor} currency={currency} /></td>
              <td className="num"><Money amountMinor={row.interest_minor} currency={currency} /></td>
              <td className="num"><Money amountMinor={row.total_minor} currency={currency} /></td>
            </tr>
          ))}
        </tbody>
        <tfoot className="schedule-totals">
          <tr>
            <th colSpan={2}>Totals</th>
            <th className="num"><Money amountMinor={totals.principal} currency={currency} /></th>
            <th className="num"><Money amountMinor={totals.interest} currency={currency} /></th>
            <th className="num"><Money amountMinor={totals.total} currency={currency} /></th>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------
// 18.6 interest engine: borrower payments, late payments, expenses and the Default declaration.

// 18.7 (F03): the day-count conventions an imported claim may use.
const DAY_COUNT_LABELS: Record<string, string> = {
  act_365_fixed: "Actual/365 Fixed",
  act_360: "Actual/360",
  act_act_isda: "Actual/Actual ISDA",
  thirty_360_bond_basis: "30/360 Bond Basis",
  thirty_e_360: "30E/360"
};

function isEngineLoan(loan: Loan) {
  // A direct loan on the 18.6 engine; a Loan Originator claim never is (audit S5-7).
  return loan.interest_convention === "act_365_fixed" && (loan.product_type ?? "direct") === "direct";
}

const SERVICING_STATUS_LABELS: Record<string, { label: string; tone: Tone }> = {
  on_schedule: { label: "On schedule", tone: "ok" },
  pending: { label: "Pending", tone: "info" },
  due: { label: "Due", tone: "warn" },
  late: { label: "Late", tone: "bad" },
  default: { label: "Default", tone: "bad" },
  repaid: { label: "Repaid", tone: "ok" },
  active: { label: "Active", tone: "ok" }
};

function ServicingStatusChip({ status }: { status: string }) {
  const known = SERVICING_STATUS_LABELS[status] ?? { label: labelize(status), tone: "neutral" as Tone };
  return <Chip tone={known.tone}>{known.label}</Chip>;
}

function EnginePaymentPreviewTable({ loan, preview }: { loan: Loan; preview: EnginePaymentPreview }) {
  const money = (value: number) => <Money amountMinor={value} currency={loan.currency} />;
  return (
    <div className="admin-detail-grid" data-testid="engine-payment-preview">
      <div className="admin-review-row"><span>Expenses</span><strong>{money(preview.expenses_minor)}</strong></div>
      <div className="admin-review-row"><span>Penalty X</span><strong>{money(preview.penalty_minor)}</strong></div>
      <div className="admin-review-row"><span>Interest</span><strong>{money(preview.interest_minor)}</strong></div>
      <div className="admin-review-row"><span>Principal</span><strong>{money(preview.principal_minor)}</strong></div>
      <div className="admin-review-row"><span>To investors (penalty part)</span><strong>{money(preview.penalty_to_investors_minor)}</strong></div>
      <div className="admin-review-row"><span>To Garanta (expenses and penalty part)</span><strong>{money(preview.to_garanta_minor)}</strong></div>
      {preview.prepayment_minor ? (
        <div className="admin-review-row">
          <span>Paid early (interest for {preview.accrued_interest_days} days, then principal)</span>
          <strong>{money(preview.prepayment_minor)}</strong>
        </div>
      ) : null}
      {preview.installments.map((row) => (
        <div className="admin-review-row" key={`${row.installment_number}-${row.due_date}`}>
          <span>Installment {row.installment_number} (due {formatDate(row.due_date)})</span>
          <strong>
            X {formatMoneyMinor(row.penalty_minor, loan.currency)} · interest {formatMoneyMinor(row.interest_minor, loan.currency)} · principal {formatMoneyMinor(row.principal_minor, loan.currency)}
          </strong>
        </div>
      ))}
      {preview.schedule_changes ? (
        <Banner tone="info" title="The next installments are recalculated">
          {preview.new_schedule.length
            ? `New amounts from installment ${preview.new_schedule[0].installment_number}; the last due date stays ${formatDate(preview.new_schedule[preview.new_schedule.length - 1].due_date)}.`
            : "The current installment is reduced; the later ones do not change."}
        </Banner>
      ) : null}
      {preview.fully_repaid ? (
        <Banner tone="ok" title="This payment repays the loan in full">
          The carried cent fractions are paid to the investors with it.
        </Banner>
      ) : null}
    </div>
  );
}

function EngineRepaymentForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const businessDate = useAdminBusinessDate();
  const queryClient = useQueryClient();
  const [amountMinor, setAmountMinor] = useState("");
  const [valueDate, setValueDate] = useState(businessDate);
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [payerName, setPayerName] = useState(adminFormDefaults.borrowerName);
  const [payerAccount, setPayerAccount] = useState("");
  const [bankReference, setBankReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [notes, setNotes] = useState("");
  const [preview, setPreview] = useState<EnginePaymentPreview | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const [fixtureMessage, setFixtureMessage] = useState<string | null>(null);
  const previewMutation = useV1ServicingAdminLoansPaymentPreviewCreate({
    mutation: { onSuccess: (data) => setPreview(data) }
  });
  const repayment = useV1ServicingAdminBorrowerRepaymentsCreate({
    mutation: {
      onSuccess: () => {
        setPreview(null);
        setSuccess("The payment was recorded and distributed.");
        void queryClient.invalidateQueries({
          queryKey: getV1ServicingAdminLoansServicingPositionRetrieveQueryKey(loan.id)
        });
        onDone();
      }
    }
  });
  const amount = intValue(amountMinor);
  const ready = amount > 0 && Boolean(valueDate) && Boolean(payerAccount.trim());

  function requestPreview() {
    setSuccess(undefined);
    if (isFixturePreview) {
      setFixtureMessage(`The payment of ${formatMoneyMinor(amount, loan.currency)} ${loan.currency} would be previewed.`);
      return;
    }
    previewMutation.mutate({ loanId: loan.id, data: { amount_minor: amount, value_date: valueDate } });
  }

  function record() {
    repayment.mutate({
      data: withIdempotencyKey("borrower-repayment", {
        loan_id: loan.id,
        amount_minor: amount,
        booking_date: bookingDate,
        value_date: valueDate,
        payer_name: payerName,
        payer_account_identifier: payerAccount.trim(),
        bank_reference: bankReference || undefined,
        evidence_reference: evidenceReference || undefined,
        admin_notes: notes || undefined,
        repayment_in_advance: false
      })
    });
  }

  return (
    <div className="admin-form-panel">
      <p className="muted admin-manage-hint">
        Enter the amount and the value date from the bank statement. The server uses the payment in the
        loan's order: expenses (with their penalty X), then the oldest due installment in full (penalty X,
        interest, principal), then the next; after a Default declaration: expenses, penalties, interest,
        principal. Money beyond everything due repays principal early.
      </p>
      <FieldGrid>
        <MoneyMinorInput currency={loan.currency} label="Amount received" onChange={setAmountMinor} required value={amountMinor} />
        <TextInput label="Value date" onChange={setValueDate} required type="date" value={valueDate} />
        <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
        <TextInput label="Payer name" onChange={setPayerName} required value={payerName} />
        <TextInput hint="The account the borrower paid from (bank evidence)." label="Payer account" onChange={setPayerAccount} required value={payerAccount} />
        <TextInput label="Bank reference" onChange={setBankReference} value={bankReference} />
        <TextInput label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} />
      </FieldGrid>
      <TextAreaInput label="Notes" onChange={setNotes} value={notes} />
      <div className="admin-action-footer">
        <Button disabled={!ready || previewMutation.isPending} onClick={requestPreview}>
          Preview how the payment is used
        </Button>
      </div>
      {previewMutation.error ? <Banner tone="bad" title="Preview failed">{errorMessage(previewMutation.error)}</Banner> : null}
      {fixtureMessage ? <Banner tone="info" title="Preview action recorded">{fixtureMessage}</Banner> : null}
      {preview ? (
        <>
          <EnginePaymentPreviewTable loan={loan} preview={preview} />
          <OperationConfirmButton
            confirmLabel="Record payment"
            description="The payment is recorded with this allocation, the investors are credited and the Garanta part is booked. It cannot be edited later."
            details={[
              { label: "Loan", value: loan.title },
              { label: "Amount", value: <Money amountMinor={amount} currency={loan.currency} /> },
              { label: "Value date", value: formatDate(valueDate) }
            ]}
            disabled={repayment.isPending}
            onConfirm={record}
            title="Confirm borrower payment"
            variant="primary"
          >
            Record payment
          </OperationConfirmButton>
        </>
      ) : null}
      {repayment.error ? <Banner tone="bad" title="Payment not recorded">{errorMessage(repayment.error)}</Banner> : null}
      {success ? <Banner tone="ok" title="Payment recorded">{success}</Banner> : null}
    </div>
  );
}

function LatePaymentsPanel({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const businessDate = useAdminBusinessDate();
  const queryClient = useQueryClient();
  const positionQuery = useV1ServicingAdminLoansServicingPositionRetrieve(loan.id, {
    query: { enabled: !isFixturePreview, staleTime: 0 }
  });
  const documentsQuery = useV1EntitiesAdminBorrowersDocumentsList(loan.borrower_id ?? "", {
    query: { enabled: !isFixturePreview && Boolean(loan.borrower_id) && isEngineLoan(loan) }
  });
  const position: LoanServicingPosition | undefined = isFixturePreview
    ? {
        loan_id: loan.id,
        interest_engine: isEngineLoan(loan),
        currency: loan.currency,
        status: loan.status === "defaulted" ? "default" : loan.status === "late" ? "late" : "on_schedule",
        days_late: 0,
        default_possible: false,
        late_days: loan.effective_late_threshold_days,
        default_days: loan.effective_default_threshold_days,
        declarations: [],
        expenses: []
      }
    : positionQuery.data;
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: getV1ServicingAdminLoansServicingPositionRetrieveQueryKey(loan.id) });
    onDone();
  };
  const [expenseAmount, setExpenseAmount] = useState("");
  const [expenseDate, setExpenseDate] = useState(businessDate);
  const [expenseNote, setExpenseNote] = useState("");
  const [expenseEvidence, setExpenseEvidence] = useState("");
  const [expenseDocument, setExpenseDocument] = useState("");
  const [defaultNote, setDefaultNote] = useState("");
  const [cancelReason, setCancelReason] = useState("");
  const expense = useV1ServicingAdminLoansExpensesCreate({
    mutation: {
      onSuccess: () => {
        setExpenseAmount("");
        setExpenseNote("");
        setExpenseEvidence("");
        setExpenseDocument("");
        refresh();
      }
    }
  });
  const declare = useV1ServicingAdminLoansDefaultDeclarationCreate({ mutation: { onSuccess: refresh } });
  const cancel = useV1ServicingAdminLoansDefaultDeclarationCancelCreate({
    mutation: { onSuccess: () => { setCancelReason(""); refresh(); } }
  });
  if (!position) {
    return positionQuery.error ? (
      <Banner tone="bad" title="Could not load the loan's position">{errorMessage(positionQuery.error)}</Banner>
    ) : (
      <p className="muted">Loading the loan's position…</p>
    );
  }
  const activeDeclaration = position.declarations.find((item) => !item.cancelled_at);
  const money = (value: number | undefined) => <Money amountMinor={value ?? 0} currency={loan.currency} />;
  const documents = documentsQuery.data ?? [];
  return (
    <div className="admin-form-panel" data-testid="late-payments-panel">
      <div className="admin-detail-grid">
        <div className="admin-review-row"><span>Status</span><strong><ServicingStatusChip status={position.status} /></strong></div>
        <div className="admin-review-row"><span>Days late (oldest unpaid installment)</span><strong>{position.days_late}</strong></div>
        <div className="admin-review-row"><span>Late / Default days</span><strong>{position.late_days} / {position.default_days}</strong></div>
        {position.interest_engine ? (
          <>
            <div className="admin-review-row"><span>Due now (all included)</span><strong>{money(position.due_now_minor)}</strong></div>
            <div className="admin-review-row"><span>Penalty X owed</span><strong>{money(position.penalty_owed_minor)}</strong></div>
            <div className="admin-review-row"><span>Expenses owed</span><strong>{money(position.expenses_owed_minor)}</strong></div>
            <div className="admin-review-row"><span>Principal still owed</span><strong>{money(position.principal_owed_minor)}</strong></div>
            <div className="admin-review-row"><span>Penalty X</span><strong>{position.penalty_daily_rate_percent}% per day ({((position.penalty_investor_share_bps ?? 10_000) / 100).toFixed(2)}% to investors)</strong></div>
          </>
        ) : null}
      </div>
      {position.interest_engine && position.installment_penalties?.length ? (
        <div className="admin-detail-grid">
          {position.installment_penalties.map((row) => (
            <div className="admin-review-row" key={`${row.installment_number}-${row.due_date}`}>
              <span>Installment {row.installment_number} (due {formatDate(row.due_date)})</span>
              <strong>owed {formatMoneyMinor(row.owed_minor, loan.currency)} · X {formatMoneyMinor(row.penalty_owed_minor, loan.currency)}</strong>
            </div>
          ))}
        </div>
      ) : null}

      {position.interest_engine ? (
        <>
          <h3>Recovery expenses</h3>
          {position.expenses.length ? (
            <div className="admin-detail-grid">
              {position.expenses.map((item) => (
                <div className="admin-review-row" key={item.id}>
                  <span>{formatDate(item.value_date)} · {item.note}{item.evidence_reference ? ` (${item.evidence_reference})` : ""}</span>
                  <strong>{formatMoneyMinor(item.amount_minor, loan.currency)} · owed {formatMoneyMinor(item.owed_minor, loan.currency)} · X {formatMoneyMinor(item.penalty_owed_minor, loan.currency)}</strong>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">No expense recorded.</p>
          )}
          {position.expenses_allowed ? (
            <>
              <p className="muted admin-manage-hint">
                Only real outside costs (for example a lawyer's notice). The borrower owes them; they are paid
                first and carry penalty X from the day after their value date. Upload the invoice to the
                borrower's documents first, then choose it here.
              </p>
              <FieldGrid>
                <MoneyMinorInput currency={loan.currency} label="Expense amount" onChange={setExpenseAmount} required value={expenseAmount} />
                <TextInput label="Expense value date" onChange={setExpenseDate} required type="date" value={expenseDate} />
                <TextInput label="Invoice or reference" onChange={setExpenseEvidence} value={expenseEvidence} />
                <Field label="Document">
                  <select aria-label="Document" onChange={(event) => setExpenseDocument(event.target.value)} value={expenseDocument}>
                    <option value="">No document</option>
                    {documents.map((document) => (
                      <option key={document.id} value={document.id}>{document.display_name}</option>
                    ))}
                  </select>
                </Field>
              </FieldGrid>
              <TextAreaInput label="What the expense is for" onChange={setExpenseNote} required value={expenseNote} />
              <OperationConfirmButton
                confirmLabel="Record expense"
                description="The expense is owed by the borrower and paid first from the next payments. It cannot be edited later."
                details={[
                  { label: "Amount", value: <Money amountMinor={intValue(expenseAmount)} currency={loan.currency} /> },
                  { label: "Value date", value: formatDate(expenseDate) },
                  { label: "Note", value: expenseNote || "Required" }
                ]}
                disabled={expense.isPending || intValue(expenseAmount) <= 0 || !expenseNote.trim()}
                onConfirm={() =>
                  expense.mutate({
                    loanId: loan.id,
                    data: withIdempotencyKey("loan-expense", {
                      amount_minor: intValue(expenseAmount),
                      value_date: expenseDate,
                      note: expenseNote.trim(),
                      evidence_reference: expenseEvidence.trim(),
                      document_id: expenseDocument
                    })
                  })
                }
                title="Confirm recovery expense"
                variant="primary"
              >
                Record expense
              </OperationConfirmButton>
            </>
          ) : (
            <p className="muted">Expenses can be recorded when an installment was Due (after the Pending days), in Late or after a Default declaration on the expense's value date. After an expense, a payment cannot have an earlier value date.</p>
          )}
          {expense.error ? <Banner tone="bad" title="Expense not recorded">{errorMessage(expense.error)}</Banner> : null}
        </>
      ) : null}

      <h3>Default</h3>
      {activeDeclaration ? (
        <>
          <Banner tone="bad" title={`Default declared on ${formatDate(activeDeclaration.declared_on)}`}>
            Everything became due at once
            {position.interest_engine
              ? `: principal ${formatMoneyMinor(activeDeclaration.whole_principal_minor, loan.currency)}, interest ${formatMoneyMinor(activeDeclaration.whole_interest_minor, loan.currency)}, penalties until then ${formatMoneyMinor(activeDeclaration.frozen_penalty_minor, loan.currency)}. Penalty X now runs on the whole amount.`
              : "."}
          </Banner>
          <p className="muted admin-manage-hint">Only a super admin can cancel a declaration made by mistake, with a written reason, and only while no money was recorded after it (no payment, recovery receipt, expense or write-off). Both events stay in the history and the investors get a correction.</p>
          <TextAreaInput label="Reason for the cancellation" onChange={setCancelReason} value={cancelReason} />
          <OperationConfirmButton
            confirmLabel="Cancel the declaration"
            description="The payment plan returns and the investors get a correction notice. Not possible after a payment or an expense was recorded."
            details={[{ label: "Declared on", value: formatDate(activeDeclaration.declared_on) }, { label: "Reason", value: cancelReason || "Required" }]}
            disabled={cancel.isPending || cancelReason.trim().length < 10}
            onConfirm={() => cancel.mutate({ loanId: loan.id, data: { reason: cancelReason.trim() } })}
            title="Cancel the Default declaration"
            variant="danger"
          >
            Cancel the Default declaration
          </OperationConfirmButton>
          {cancel.error ? <Banner tone="bad" title="Not cancelled">{errorMessage(cancel.error)}</Banner> : null}
        </>
      ) : position.default_possible ? (
        <>
          <Banner tone="warn" title="Default can be declared">
            The oldest unpaid installment is late by {position.days_late} days (Default days: {position.default_days}). Default is
            your decision: the loan ends early and everything becomes due at once. You can also wait.
          </Banner>
          <TextAreaInput label="Note for the history" onChange={setDefaultNote} value={defaultNote} />
          <OperationConfirmButton
            confirmLabel="Declare Default"
            description="The payment plan stops and the whole amount becomes due today. Normal interest runs to today; from tomorrow penalty X runs on the whole amount. The investors are told."
            details={[{ label: "Loan", value: loan.title }, { label: "Days late", value: position.days_late }]}
            disabled={declare.isPending}
            onConfirm={() => declare.mutate({ loanId: loan.id, data: { note: defaultNote } })}
            title="Declare Default"
            variant="danger"
          >
            Declare Default
          </OperationConfirmButton>
          {declare.error ? <Banner tone="bad" title="Default not declared">{errorMessage(declare.error)}</Banner> : null}
        </>
      ) : (
        <p className="muted">
          Default can be declared once the oldest unpaid installment is late by {position.default_days} days. It is never automatic.
        </p>
      )}
    </div>
  );
}

function ManageBorrowerRepaymentForm({ loan, onDone }: { loan: Loan; onDone: () => void }) {
  const businessDate = useAdminBusinessDate();
  const scheduleQuery = useV1LoansAdminLoansScheduleList(loan.id, {
    query: { enabled: !isFixturePreview, staleTime: 0 }
  });
  const fixtureRows = useMemo(() => previewScheduleRows(loan, businessDate), [businessDate, loan]);
  const scheduleRows = useMemo(
    () => (isFixturePreview ? fixtureRows : scheduleQuery.data ?? []),
    [fixtureRows, scheduleQuery.data]
  );
  const nextInstallment = scheduleRows.find((row) => (row.outstanding_total_minor ?? row.total_minor) > 0);
  const defaultAmountMinor = nextInstallment?.outstanding_total_minor ?? nextInstallment?.total_minor ?? 0;
  const [advance, setAdvance] = useState(false);
  const [advanceAmountMinor, setAdvanceAmountMinor] = useState("");
  const [bankDate, setBankDate] = useState(businessDate);
  const [payerName, setPayerName] = useState(adminFormDefaults.borrowerName);
  const [payerAccount, setPayerAccount] = useState("");
  const [showPayerAccountError, setShowPayerAccountError] = useState(false);
  const [bookingDate, setBookingDate] = useState(businessDate);
  const [valueDate, setValueDate] = useState(businessDate);
  const [bankReference, setBankReference] = useState("");
  const [paymentReference, setPaymentReference] = useState("");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [notes, setNotes] = useState("");
  const [earlyRegularAcknowledged, setEarlyRegularAcknowledged] = useState(false);
  const [advancePlan, setAdvancePlan] = useState<BorrowerRepaymentAdvancePreviewResponse | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const [duplicateMovementKey, setDuplicateMovementKey] = useState<string | null>(null);
  const [confirmRepeat, setConfirmRepeat] = useState(false);
  const repayment = useV1ServicingAdminBorrowerRepaymentsCreate({
    mutation: {
      onSuccess: () => {
        setAdvancePlan(null);
        setDuplicateMovementKey(null);
        setConfirmRepeat(false);
        setSuccess("Borrower repayment was recorded and distributed to lenders.");
        refetchLive(scheduleQuery.refetch);
        onDone();
      },
      onError: (error, variables) => {
        setConfirmRepeat(false);
        setDuplicateMovementKey(
          duplicateBorrowerPaymentConflict(error) ? borrowerPaymentMovementKey(variables.data) : null
        );
      }
    }
  });
  const advancePreview = useV1ServicingAdminBorrowerRepaymentsAdvancePreviewCreate({
    mutation: { onSuccess: (plan) => setAdvancePlan(plan) }
  });

  const amountMinorValue = advance ? intValue(advanceAmountMinor) : defaultAmountMinor;
  // The account the borrower paid from is the bank evidence for the receipt.
  const payerAccountMissing = !payerAccount.trim();
  const payerAccountError =
    showPayerAccountError && payerAccountMissing
      ? "Enter the account the borrower paid from (IBAN or account number)."
      : undefined;
  const regularPaymentDaysEarly = nextInstallment
    ? dateDifferenceDays(nextInstallment.due_date, valueDate)
    : 0;
  const requiresEarlyRegularAcknowledgement = !advance && regularPaymentDaysEarly > 1;
  // The repeat confirmation applies only to the exact movement the server refused.
  const duplicatePending =
    duplicateMovementKey !== null &&
    duplicateMovementKey ===
      borrowerPaymentMovementKey({
        loan_id: loan.id,
        amount_minor: amountMinorValue,
        value_date: valueDate,
        payer_account_identifier: payerAccount,
        bank_reference: bankReference
      });
  const repaymentError = duplicatePending ? null : repayment.error;
  let cumulativePrincipal = 0;
  const scheduleTotals = scheduleRows.reduce(
    (acc, row) => {
      acc.principal += row.principal_minor;
      acc.interest += row.interest_minor;
      acc.total += row.total_minor;
      acc.remainingDue += row.outstanding_total_minor ?? row.total_minor;
      return acc;
    },
    { principal: 0, interest: 0, total: 0, remainingDue: 0 }
  );
  const scheduledPrincipal = scheduleTotals.principal;

  function toggleAdvance(checked: boolean) {
    setAdvance(checked);
    setAdvancePlan(null);
    if (checked) setAdvanceAmountMinor(String(defaultAmountMinor));
  }

  function buildRecordRequest(inAdvance: boolean): BorrowerRepaymentRecordRequest {
    return withIdempotencyKey("borrower-repayment", {
      loan_id: loan.id,
      amount_minor: amountMinorValue,
      booking_date: bookingDate,
      value_date: valueDate,
      payer_name: payerName,
      payer_account_identifier: payerAccount.trim(),
      bank_reference: bankReference || undefined,
      payment_reference: paymentReference || undefined,
      evidence_reference: evidenceReference || undefined,
      admin_notes: notes || undefined,
      repayment_in_advance: inAdvance,
      borrower_repayment_bank_date: inAdvance ? bankDate : undefined,
      early_regular_payment_acknowledged:
        !inAdvance && requiresEarlyRegularAcknowledgement
          ? earlyRegularAcknowledged
          : false,
      confirm_repeat_payment: duplicatePending && confirmRepeat ? true : undefined
    });
  }

  function payerAccountReady() {
    setShowPayerAccountError(true);
    return !payerAccountMissing;
  }

  function recordRegular() {
    if (!payerAccountReady()) return;
    if (isFixturePreview) {
      setPreview(
        `Borrower repayment of ${formatMoneyMinor(amountMinorValue, loan.currency)} ${loan.currency} would be recorded against the next due installment of ${loan.id}.`
      );
      return;
    }
    repayment.mutate({ data: buildRecordRequest(false) });
  }

  function requestAdvancePreview() {
    if (!payerAccountReady()) return;
    if (isFixturePreview) {
      setPreview(
        `Advance repayment of ${formatMoneyMinor(amountMinorValue, loan.currency)} ${loan.currency} with bank date ${bankDate} would be previewed for ${loan.id}.`
      );
      return;
    }
    advancePreview.mutate({
      data: { loan_id: loan.id, amount_minor: amountMinorValue, borrower_repayment_bank_date: bankDate }
    });
  }

  function confirmAdvance() {
    repayment.mutate({ data: buildRecordRequest(true) });
  }

  return (
    <>
      <p className="muted admin-manage-hint">
        Regular repayments must equal the next outstanding installment exactly; the amount is fixed from the
        current schedule and recorded repayment history. Use repayment in advance for a different amount. Overdue
        installments are paid first and keep their due dates. Only money beyond them is a repayment in advance: the
        backend recomputes interest to the bank date and reamortizes the remaining schedule.
      </p>
      <div className="admin-schedule-review">
        <div className="admin-subsection-header">
          <div>
            <h4>Current repayment schedule</h4>
            <p className="muted">Server-generated schedule, version {loan.schedule_version}.</p>
          </div>
          <Button icon="refresh" onClick={() => refetchLive(scheduleQuery.refetch)} size="sm">Refresh</Button>
        </div>
        {!isFixturePreview && scheduleQuery.isFetching && scheduleRows.length === 0 ? (
          <Banner tone="info" title="Loading schedule">Fetching the current server-generated schedule.</Banner>
        ) : null}
        {scheduleQuery.error ? <Banner tone="bad" title="Schedule unavailable">{errorMessage(scheduleQuery.error)}</Banner> : null}
        {scheduleRows.length ? (
          <div className="table-wrap admin-table-wrap">
            <table className="admin-table admin-schedule-table">
              <thead>
	                <tr>
	                  <th>Entry</th>
	                  <th>Date</th>
	                  <th className="num">Principal</th>
	                  <th className="num">Interest</th>
	                  <th className="num">Instalment</th>
	                  <th className="num">Remaining due</th>
	                  <th className="num">Outstanding after</th>
	                </tr>
              </thead>
              <tbody>
                {scheduleRows.map((row) => {
                  cumulativePrincipal += row.principal_minor;
                  const outstandingAfter = Math.max(0, scheduledPrincipal - cumulativePrincipal);
	                  const isPayment = row.row_type === "repayment_event";
	                  return (
	                    <tr key={row.id}>
	                      <td>
	                        {row.label}
	                        {row.is_paid ? <> <Chip tone="ok">{row.status === "paid_in_advance" ? "Paid in advance" : "Paid"}</Chip></> : null}
	                        {!row.is_paid && row.status === "overdue" ? <> <Chip tone="bad">Overdue</Chip></> : null}
	                        {!row.is_paid && row.status === "due" ? <> <Chip tone="neutral">Due</Chip></> : null}
	                      </td>
	                      <td>{formatDate(isPayment && row.payment_date ? row.payment_date : row.due_date)}</td>
	                      <td className="num"><Money amountMinor={row.principal_minor} currency={loan.currency} /></td>
	                      <td className="num"><Money amountMinor={row.interest_minor} currency={loan.currency} /></td>
	                      <td className="num"><Money amountMinor={row.total_minor} currency={loan.currency} /></td>
	                      <td className="num">
	                        <Money amountMinor={row.outstanding_total_minor ?? row.total_minor} currency={loan.currency} />
	                      </td>
	                      <td className="num"><Money amountMinor={outstandingAfter} currency={loan.currency} /></td>
	                    </tr>
	                  );
                })}
              </tbody>
              <tfoot className="schedule-totals">
                <tr>
                  <th colSpan={2}>Totals</th>
                  <th className="num"><Money amountMinor={scheduleTotals.principal} currency={loan.currency} /></th>
                  <th className="num"><Money amountMinor={scheduleTotals.interest} currency={loan.currency} /></th>
                  <th className="num"><Money amountMinor={scheduleTotals.total} currency={loan.currency} /></th>
                  <th className="num"><Money amountMinor={scheduleTotals.remainingDue} currency={loan.currency} /></th>
                  <th className="num">-</th>
                </tr>
              </tfoot>
            </table>
          </div>
        ) : null}
      </div>
      <FieldGrid>
        <MoneyMinorInput
	          currency={loan.currency}
	          hint={advance ? undefined : "Fixed to the next outstanding installment total from the current schedule."}
          label="Amount minor units"
          onChange={setAdvanceAmountMinor}
          readOnly={!advance}
          required
          value={advance ? advanceAmountMinor : String(defaultAmountMinor)}
        />
        <TextInput label="Payer name" onChange={setPayerName} required value={payerName} />
        <Field
          error={payerAccountError}
          hint="Required. The IBAN or account number the borrower paid from, as shown on the bank statement."
          label="Payer account"
        >
          <input
            aria-invalid={payerAccountError ? true : undefined}
            aria-label="Payer account"
            onBlur={() => setShowPayerAccountError(true)}
            onChange={(event) => setPayerAccount(event.target.value)}
            required
            value={payerAccount}
          />
        </Field>
        <TextInput label="Booking date" onChange={setBookingDate} required type="date" value={bookingDate} />
        <TextInput
          hint={`Date the funds reached Garanta's configured ${loan.currency} collection account.`}
          label="Value date"
          onChange={setValueDate}
          required
          type="date"
          value={valueDate}
        />
        <TextInput label="Bank reference" onChange={setBankReference} value={bankReference} />
        <TextInput label="Payment reference" onChange={setPaymentReference} value={paymentReference} />
        <TextInput label="Evidence reference" onChange={setEvidenceReference} value={evidenceReference} />
      </FieldGrid>
      <TextAreaInput label="Admin notes" onChange={setNotes} value={notes} />
      <label className="check-row">
        <input checked={advance} onChange={(event) => toggleAdvance(event.target.checked)} type="checkbox" />
        Repayment in advance (different amount).
      </label>
      {requiresEarlyRegularAcknowledgement ? (
        <Banner tone="warn" title={`Regular installment is ${regularPaymentDaysEarly} days early`}>
          A regular repayment collects the installment's full contractual interest. If this is a principal
          repayment in advance, select "Repayment in advance" so interest is limited to the exact elapsed days.
          <label className="check-row" style={{ marginTop: 10 }}>
            <input
              checked={earlyRegularAcknowledged}
              onChange={(event) => setEarlyRegularAcknowledged(event.target.checked)}
              type="checkbox"
            />
            I confirm this is the full timely installment and the full scheduled interest should be applied.
          </label>
        </Banner>
      ) : null}
      {advance ? (
        <FieldGrid>
          <TextInput
            hint="Date the borrower's payment reached the bank. Interest is recomputed to this date."
            label="Borrower repayment bank date"
            onChange={setBankDate}
            required
            type="date"
            value={bankDate}
          />
        </FieldGrid>
      ) : null}
      {duplicatePending && !advancePlan ? (
        <DuplicatePaymentWarning checked={confirmRepeat} error={repayment.error} onChange={setConfirmRepeat} />
      ) : null}
      <div className="row gap-8 wrap">
        {advance ? (
          <Button
            disabled={advancePreview.isPending || amountMinorValue <= 0 || !bankDate || !payerName.trim()}
            onClick={requestAdvancePreview}
            variant="primary"
          >
            Preview new schedule
          </Button>
        ) : (
          <Button
            disabled={
              repayment.isPending ||
              amountMinorValue <= 0 ||
              !payerName.trim() ||
              (requiresEarlyRegularAcknowledgement && !earlyRegularAcknowledged) ||
              (duplicatePending && !confirmRepeat)
            }
            onClick={recordRegular}
            variant="primary"
          >
            {duplicatePending && confirmRepeat ? "Record repeat repayment" : "Record repayment"}
          </Button>
        )}
      </div>
      {repaymentError ? <Banner tone="bad" title="Repayment failed">{errorMessage(repaymentError)}</Banner> : null}
      {advancePreview.error ? <Banner tone="bad" title="Advance preview failed">{errorMessage(advancePreview.error)}</Banner> : null}
      {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      {success ? <Banner tone="ok" title="Repayment submitted">{success}</Banner> : null}
      {advancePlan ? (
        <Modal
          title={advancePlan.prepayment_minor > 0 ? "Confirm repayment in advance" : "Confirm payment of overdue amounts"}
          wide
          onClose={() => setAdvancePlan(null)}
        >
          <div className="admin-action-form">
            {advancePlan.overdue_remaining_minor > 0 ? (
              <Banner tone="warn" title="Overdue amounts remain">
                This payment pays only part of the overdue installments.{" "}
                <Money amountMinor={advancePlan.overdue_remaining_minor} currency={advancePlan.currency} /> stays
                overdue on its original due date. The loan stays Late until it is paid. The rest of the schedule does
                not change.
              </Banner>
            ) : advancePlan.prepayment_minor === 0 ? (
              <Banner tone="info" title="Overdue installments paid">
                This payment pays the overdue installments. The rest of the schedule does not change.
              </Banner>
            ) : (
              <Banner tone="warn" title="Review before recording">
                Overdue installments are paid first. The rest is a repayment in advance: it pays the interest below and
                replaces the remaining schedule with the reamortized version.
              </Banner>
            )}
            {advancePlan.overdue_rows.length ? (
              <>
                <h4>Overdue installments (paid first)</h4>
                <div className="table-wrap admin-table-wrap">
                  <table className="admin-table admin-schedule-table">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Due date</th>
                        <th className="num">Interest due</th>
                        <th className="num">Principal due</th>
                        <th className="num">Interest paid</th>
                        <th className="num">Principal paid</th>
                        <th className="num">Still due</th>
                      </tr>
                    </thead>
                    <tbody>
                      {advancePlan.overdue_rows.map((row) => (
                        <tr key={row.installment_number}>
                          <td>{row.installment_number}</td>
                          <td>{formatDate(row.due_date)}</td>
                          <td className="num"><Money amountMinor={row.interest_due_minor} currency={advancePlan.currency} /></td>
                          <td className="num"><Money amountMinor={row.principal_due_minor} currency={advancePlan.currency} /></td>
                          <td className="num"><Money amountMinor={row.interest_applied_minor} currency={advancePlan.currency} /></td>
                          <td className="num"><Money amountMinor={row.principal_applied_minor} currency={advancePlan.currency} /></td>
                          <td className="num"><Money amountMinor={row.remaining_minor} currency={advancePlan.currency} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : null}
            <div className="admin-detail-grid">
              <div className="admin-review-row">
                <span>Amount</span>
                <strong><Money amountMinor={advancePlan.amount_minor} currency={advancePlan.currency} /></strong>
              </div>
              <div className="admin-review-row">
                <span>Bank date</span>
                <strong>{formatDate(advancePlan.bank_date)}</strong>
              </div>
              <div className="admin-review-row">
                <span>Paid to overdue installments</span>
                <strong>
                  <Money
                    amountMinor={advancePlan.overdue_interest_applied_minor + advancePlan.overdue_principal_applied_minor}
                    currency={advancePlan.currency}
                  />
                </strong>
              </div>
              <div className="admin-review-row">
                <span>Repayment in advance</span>
                <strong><Money amountMinor={advancePlan.prepayment_minor} currency={advancePlan.currency} /></strong>
              </div>
              <div className="admin-review-row">
                <span>Scheduled interest due</span>
                <strong><Money amountMinor={advancePlan.scheduled_interest_due_minor} currency={advancePlan.currency} /></strong>
              </div>
              {advancePlan.prepayment_minor > 0 ? (
                <>
                  <div className="admin-review-row">
                    <span>Accrued interest</span>
                    <strong><Money amountMinor={advancePlan.accrued_interest_minor} currency={advancePlan.currency} /></strong>
                  </div>
                  <div className="admin-review-row">
                    <span>Interest accrual period</span>
                    <strong>{formatDate(advancePlan.interest_accrual_start_date)} to {formatDate(advancePlan.interest_accrual_end_date)}</strong>
                  </div>
                  <div className="admin-review-row">
                    <span>Accrued days (ACT/365)</span>
                    <strong>{advancePlan.accrued_interest_days}</strong>
                  </div>
                  {advancePlan.first_new_installment_interest_start_date ? (
                    <div className="admin-review-row">
                      <span>First new installment: interest from</span>
                      <strong>{formatDate(advancePlan.first_new_installment_interest_start_date)}</strong>
                    </div>
                  ) : null}
                </>
              ) : null}
              <div className="admin-review-row">
                <span>Interest applied</span>
                <strong><Money amountMinor={advancePlan.interest_applied_minor} currency={advancePlan.currency} /></strong>
              </div>
              <div className="admin-review-row">
                <span>Principal applied</span>
                <strong><Money amountMinor={advancePlan.principal_applied_minor} currency={advancePlan.currency} /></strong>
              </div>
              <div className="admin-review-row">
                <span>Outstanding before</span>
                <strong><Money amountMinor={advancePlan.outstanding_principal_before_minor} currency={advancePlan.currency} /></strong>
              </div>
              <div className="admin-review-row">
                <span>Outstanding after</span>
                <strong><Money amountMinor={advancePlan.outstanding_principal_after_minor} currency={advancePlan.currency} /></strong>
              </div>
            </div>
            <h4>Current schedule</h4>
            <AdvanceScheduleTable currency={advancePlan.currency} rows={advancePlan.old_schedule_rows} />
            <h4>New schedule after this payment</h4>
            <AdvanceScheduleTable currency={advancePlan.currency} rows={advancePlan.new_schedule_rows} />
            {duplicatePending ? (
              <DuplicatePaymentWarning checked={confirmRepeat} error={repayment.error} onChange={setConfirmRepeat} />
            ) : null}
            {repaymentError ? <Banner tone="bad" title="Repayment failed">{errorMessage(repaymentError)}</Banner> : null}
            <div className="modal-foot inline-foot">
              <Button onClick={() => setAdvancePlan(null)}>Cancel</Button>
              <Button disabled={repayment.isPending || (duplicatePending && !confirmRepeat)} onClick={confirmAdvance} variant="primary">
                {duplicatePending && confirmRepeat ? "Confirm and record repeat payment" : "Confirm and record payment"}
              </Button>
            </div>
          </div>
        </Modal>
      ) : null}
    </>
  );
}

function ServicingOpsForm({
  defaultLoanId,
  defaultLoanTitle
}: {
  defaultLoanId: string;
  defaultLoanTitle: string;
}) {
  const businessDate = useAdminBusinessDate();
  const [loanId, setLoanId] = useState(defaultLoanId);
  const [loanQuery, setLoanQuery] = useState(defaultLoanId);
  const [asOfDate, setAsOfDate] = useState(businessDate);
  const [riskBody, setRiskBody] = useState("Public servicing update for affected investors.");
  const [preview, setPreview] = useState<string | null>(null);
  const scan = useV1ServicingAdminStatusScanCreate();
  const riskNote = useV1ServicingAdminRiskNotesCreate();

  useEffect(() => {
    setLoanId(defaultLoanId);
    setLoanQuery(defaultLoanId);
  }, [defaultLoanId]);

  function submitScan() {
    const data: LoanServicingStatusScanRequest = { as_of_date: asOfDate, loan_ids: loanId ? [loanId] : undefined };
    if (isFixturePreview) {
      setPreview(`Servicing status scan would run for ${loanId || "all repayable loans"}.`);
      return;
    }
    scan.mutate({ data });
  }

  function submitRiskNote() {
    const data: LoanRiskNoteCreateRequest = withIdempotencyKey("risk-note", {
      loan_id: loanId,
      visibility: VisibilityEnum.public,
      note_type: NoteTypeEnum.public_update,
      title: "Investor update",
      body: riskBody
    });
    if (isFixturePreview) {
      setPreview(`Public risk note would be recorded for ${loanId}.`);
      return;
    }
    riskNote.mutate({ data });
  }

  return (
    <Card padded className="admin-wide-card">
      <h2>Servicing operations</h2>
      <div className="admin-action-form">
        <div className="admin-context-bar">
          <span>Selected loan</span>
          <strong>{defaultLoanTitle || "No loan selected"}</strong>
          <code>{loanId || "-"}</code>
        </div>
        <FieldGrid>
          <LoanLookupInput
            onChange={setLoanId}
            onQueryChange={setLoanQuery}
            query={loanQuery}
            required
            value={loanId}
          />
          <TextInput label="Status scan as-of date" onChange={setAsOfDate} type="date" value={asOfDate} />
        </FieldGrid>
        <div className="row gap-8 wrap">
          <Button disabled={scan.isPending} onClick={submitScan}>Run status scan</Button>
        </div>
        <TextAreaInput label="Risk note body" onChange={setRiskBody} value={riskBody} />
        <div className="row gap-8 wrap">
          <Button disabled={riskNote.isPending} onClick={submitRiskNote}>Publish public note</Button>
        </div>
        <p className="muted" style={{ fontSize: 11.5 }}>
          Borrower repayments are declared from the loan row: use <strong>Manage &rarr; Record borrower repayment</strong>.
          Recording a recovery payment for a defaulted loan is done via <strong>Manage &rarr; Record a recovery payment</strong>.
        </p>
        {scan.error || riskNote.error ? (
          <Banner tone="bad" title="Servicing action failed">
            {errorMessage(scan.error || riskNote.error)}
          </Banner>
        ) : null}
        {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
      </div>
    </Card>
  );
}

// Rule C18: late or defaulted loans cannot be listed, so there is nothing to approve.
// Admins can still reject an old approval request or remove an open listing.
type ListingDecision = "reject" | "remove";

function listingStatusTone(status: string): Tone {
  if (status === "active") return "ok";
  if (status === "approval_requested") return "warn";
  if (status === "sold") return "info";
  return "neutral";
}

function listingPriceLabel(row: AdminSecondaryMarketListingRow) {
  const bps = row.discount_premium_bps;
  if (bps === 0) return "At par";
  const pct = (Math.abs(bps) / 100).toFixed(2).replace(/\.?0+$/, "");
  return bps > 0 ? `+${pct}% premium` : `-${pct}% discount`;
}

function ListingDecisionModal({
  decision,
  listing,
  onClose,
  onDone
}: {
  decision: ListingDecision;
  listing: AdminSecondaryMarketListingRow;
  onClose: () => void;
  onDone: () => void;
}) {
  const [reason, setReason] = useState(
    decision === "reject"
      ? "Listing rejected after admin review."
      : "Listing removed for operational reasons."
  );
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const done = (message: string) => {
    setSuccess(message);
    onDone();
  };
  const reject = useV1MarketplaceSecondaryAdminListingsRejectCreate({
    mutation: { onSuccess: () => done("The listing was rejected and stays hidden from buyers.") }
  });
  const remove = useV1MarketplaceSecondaryAdminListingsRemoveCreate({
    mutation: { onSuccess: () => done("The listing was removed from buyer visibility.") }
  });
  const anyError = reject.error || remove.error;
  const titles: Record<ListingDecision, string> = {
    reject: "Reject listing",
    remove: "Remove listing"
  };

  function submit() {
    if (isFixturePreview) {
      setPreview(`Listing ${listing.id} would be ${decision}d.`);
      return;
    }
    if (decision === "reject") {
      reject.mutate({ listingId: listing.id, data: withIdempotencyKey("sm-reject", { reason }, { listingId: listing.id }) });
    } else {
      remove.mutate({ listingId: listing.id, data: withIdempotencyKey("sm-remove", { reason }, { listingId: listing.id }) });
    }
  }

  return (
    <Modal title={`${titles[decision]} - ${listing.loan_title}`} onClose={onClose}>
      <div className="admin-action-form">
        <div className="admin-context-bar">
          <Chip tone={listingStatusTone(listing.status)}>{labelize(listing.status)}</Chip>
          <span>{listing.seller_full_name || listing.seller_email}</span>
          <span>
            <Money amountMinor={listing.transfer_price_minor} currency={listing.currency} /> ({listingPriceLabel(listing)})
          </span>
          {listing.days_past_due > 0 ? <span>{listing.days_past_due} days past due</span> : null}
          <code>{listing.id}</code>
        </div>
        <TextAreaInput label="Reason" onChange={setReason} required value={reason} />
        <OperationConfirmButton
          confirmLabel={titles[decision]}
          description={
            decision === "reject"
              ? "Rejecting a listing keeps it hidden and records the admin decision in the audit trail."
              : "Removing a listing takes it out of buyer visibility and records the operational reason."
          }
          details={[
            { label: "Listing", value: listing.id },
            { label: "Loan", value: listing.loan_title },
            { label: "Reason", value: reason }
          ]}
          disabled={reject.isPending || remove.isPending}
          onConfirm={submit}
          title={`Confirm secondary listing ${decision}`}
          variant="danger"
        >
          {titles[decision]}
        </OperationConfirmButton>
        {anyError ? <Banner tone="bad" title="Listing action failed">{errorMessage(anyError)}</Banner> : null}
        {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
        {success ? <Banner tone="ok" title="Listing action submitted">{success}</Banner> : null}
      </div>
    </Modal>
  );
}

function SecondaryMarketListingsTable() {
  const [statusFilter, setStatusFilter] = useState("");
  const [decision, setDecision] = useState<{ listing: AdminSecondaryMarketListingRow; decision: ListingDecision } | null>(null);
  const listingsQuery = useAdminSecondaryListingsData({
    status: statusFilter || undefined,
    limit: 100
  });
  const listings = listingsQuery.data ?? [];

  return (
    <Card padded>
      <EntityTableHeader
        description="Every secondary-market listing, newest first. Loans that are late or in default cannot be listed, so no listing waits for approval. You can remove an open listing."
        title="Secondary-market listings"
        filters={
          <select
            aria-label="Filter listings by status"
            className="select"
            onChange={(event) => setStatusFilter(event.target.value)}
            value={statusFilter}
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="sold">Sold</option>
            <option value="rejected">Rejected</option>
            <option value="removed">Removed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        }
        action={<Button size="sm" onClick={() => refetchLive(listingsQuery.refetch)}>Refresh</Button>}
      />
      {listings.length > 0 ? (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Loan / listing</th>
                <th>Seller</th>
                <th>Price</th>
                <th>Loan status</th>
                <th>DPD</th>
                <th>Status</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {listings.map((row) => (
                <tr key={row.id}>
                  <td><strong>{row.loan_title}</strong><span className="mono muted">{row.id}</span></td>
                  <td>{row.seller_full_name || "-"}<span className="mono muted">{row.seller_email}</span></td>
                  <td>
                    <Money amountMinor={row.transfer_price_minor} currency={row.currency} />
                    <span className="muted" style={{ display: "block", fontSize: 11.5 }}>{listingPriceLabel(row)}</span>
                  </td>
                  <td><Chip tone={statusTone(row.loan_status)}>{labelize(row.loan_status)}</Chip></td>
                  <td>{row.days_past_due > 0 ? row.days_past_due : "-"}</td>
                  <td><Chip tone={listingStatusTone(row.status)}>{labelize(row.status)}</Chip></td>
                  <td>{formatDate(row.created_at)}</td>
                  <td>
                    <div className="row gap-8 wrap">
                      {row.status === "approval_requested" ? (
                        <Button size="sm" variant="danger" onClick={() => setDecision({ listing: row, decision: "reject" })}>Reject</Button>
                      ) : row.status === "active" ? (
                        <Button size="sm" variant="danger" onClick={() => setDecision({ listing: row, decision: "remove" })}>Remove</Button>
                      ) : (
                        <span className="muted" style={{ fontSize: 12 }}>No actions</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty icon="docs" title="No listings">
          {statusFilter ? "No listings match this status filter." : "Secondary-market listings will appear here once investors list holdings."}
        </Empty>
      )}
      {decision ? (
        <ListingDecisionModal
          decision={decision.decision}
          listing={decision.listing}
          onClose={() => setDecision(null)}
          onDone={() => refetchLive(listingsQuery.refetch)}
        />
      ) : null}
    </Card>
  );
}

export function ReportsPanel() {
  const businessDate = useAdminBusinessDate();
  const [reportType, setReportType] = useState<AdminReportType>(ReportTypeEnum.operational_subledger);
  const [outputFormat, setOutputFormat] = useState<ReportOutputFormat>(
    ReportGenerateRequestOutputFormatEnum.csv
  );
  const [redactionMode, setRedactionMode] = useState<ReportRedactionMode>(RedactionModeEnum.redacted);
  const [periodPreset, setPeriodPreset] = useState<ReportPeriodPreset>(PeriodPresetEnum.custom);
  const [startDate, setStartDate] = useState(businessDate);
  const [endDate, setEndDate] = useState(businessDate);
  const [destinationNote, setDestinationNote] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const mutation = useV1ReportingAdminReportsCreate();
  const auditQuery = useAuditEventsData({ limit: 100 });
  const reportResponse = mutation.data;
  const reportPreview = useMemo(() => {
    if (!reportResponse) return "";
    if (reportResponse.content_encoding.toLowerCase().includes("base64")) {
      return `${reportResponse.content_type} artifact is base64 encoded. Use Download artifact to save the generated file.`;
    }
    return reportResponse.content.slice(0, 2000);
  }, [reportResponse]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: ReportGenerateRequest = {
      report_type: reportType,
      output_format: outputFormat,
      redaction_mode: redactionMode,
      period_preset: periodPreset,
      start_date: periodPreset === PeriodPresetEnum.custom ? startDate : undefined,
      end_date: periodPreset === PeriodPresetEnum.custom ? endDate : undefined,
      period_anchor_date: periodPreset === PeriodPresetEnum.custom ? undefined : endDate,
      destination_note: destinationNote
    };
    if (isFixturePreview) {
      setPreview(`${labelize(reportType)} ${outputFormat.toUpperCase()} would be generated in ${labelize(redactionMode)} mode.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <div className="admin-content">
      <PreviewNotice>Report output is not generated in preview. Live mode returns base64 CSV, PDF or ZIP content from the backend.</PreviewNotice>
      <section className="admin-two-col">
        <Card padded>
          <SectionHeader description="Generate accounting, tax, regulatory and operational exports on demand." title="Report generation" />
          <form className="admin-action-form" onSubmit={submit}>
            <FieldGrid>
              <SelectInput label="Report type" onChange={setReportType} options={Object.values(ReportTypeEnum)} value={reportType} />
              <SelectInput
                label="Output format"
                onChange={setOutputFormat}
                options={Object.values(ReportGenerateRequestOutputFormatEnum)}
                value={outputFormat}
              />
              <SelectInput label="Redaction mode" onChange={setRedactionMode} options={Object.values(RedactionModeEnum)} value={redactionMode} />
              <SelectInput label="Period preset" onChange={setPeriodPreset} options={Object.values(PeriodPresetEnum)} value={periodPreset} />
              <TextInput label="Start date" onChange={setStartDate} type="date" value={startDate} />
              <TextInput label="End / anchor date" onChange={setEndDate} type="date" value={endDate} />
            </FieldGrid>
            <TextAreaInput label="Destination note" onChange={setDestinationNote} value={destinationNote} />
            <ActionFooter
              mutation={mutation}
              previewMessage={preview}
              successMessage={mutation.data ? `${mutation.data.filename} generated with checksum ${mutation.data.report_run.content_sha256.slice(0, 12)}...` : undefined}
              submitLabel="Generate report"
            />
          </form>
          {reportResponse ? (
            <div className="admin-artifact-panel">
              <div className="admin-artifact-head">
                <div>
                  <h3>{reportResponse.filename}</h3>
                  <p>
                    {labelize(reportResponse.report_run.report_type)} · {reportResponse.report_run.row_count} rows · {reportResponse.content_type}
                  </p>
                </div>
                <Button icon="download" onClick={() => downloadReportArtifact(reportResponse)} variant="primary">
                  Download artifact
                </Button>
              </div>
              <div className="admin-detail-grid">
                <div className="admin-review-row">
                  <span>Checksum</span>
                  <strong className="mono">{reportResponse.report_run.content_sha256}</strong>
                </div>
                <div className="admin-review-row">
                  <span>Generated</span>
                  <strong>{formatDateTime(reportResponse.report_run.generated_at)}</strong>
                </div>
                <div className="admin-review-row">
                  <span>Encoding</span>
                  <strong>{reportResponse.content_encoding}</strong>
                </div>
              </div>
              <h3>Content preview</h3>
              <pre className="admin-json">{reportPreview}</pre>
              <h3>Manifest</h3>
              <JsonPreview value={reportResponse.manifest} />
            </div>
          ) : null}
        </Card>
        <Card padded>
          <SectionHeader
            action={<Button icon="refresh" onClick={() => refetchLive(auditQuery.refetch)} size="sm">Refresh</Button>}
            description="Recent platform audit reads for operational review."
            title="Audit event search"
          />
          {auditQuery.data?.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table admin-audit-table">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Action</th>
                    <th>Actor</th>
                    <th>Target</th>
                  </tr>
                </thead>
                <tbody>
                  {auditQuery.data.map((event) => (
                    <tr key={event.id}>
                      <td>{formatDateTime(event.occurred_at)}</td>
                      <td>{event.action}</td>
                      <td><span className="mono">{event.actor_type}:{event.actor_id}</span></td>
                      <td><span className="mono">{event.target_type}:{event.target_id}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="docs" title="No audit events returned">
              Use filters once the backend audit-log endpoint is live with production data.
            </Empty>
          )}
        </Card>
      </section>
    </div>
  );
}

// Superadmin platform switches (owner decision 2026-10-16, row 6: FX off for now). Every
// change goes through the audited settings service with a reason.
const platformFeaturesPreviewState: PlatformFeatures = {
  features: [
    {
      key: "fx.enabled",
      title: "Currency exchange (FX)",
      description:
        "Investors can get FX quotes and exchange CHF and EUR. When off, the FX page is hidden and every quote and exchange is refused. Past exchanges stay visible.",
      enabled: false,
      last_change: {
        version: 1,
        enabled: false,
        changed_at: "2026-10-16T15:00:00Z",
        changed_by_type: "system",
        changed_by_id: "system",
        changed_by_email: "",
        reason: "Owner decision 2026-10-16: no currency exchange on BANXUM for now. FX is hidden and can be switched on again later."
      }
    }
  ]
};

function platformFeatureChangedBy(feature: PlatformFeature) {
  const change = feature.last_change;
  if (!change) return "";
  if (change.changed_by_email) return change.changed_by_email;
  if (change.changed_by_type === "system") return "System";
  return `${labelize(change.changed_by_type)} ${change.changed_by_id}`;
}

function PlatformFeatureRow({ feature }: { feature: PlatformFeature }) {
  const queryClient = useQueryClient();
  const [wanted, setWanted] = useState(feature.enabled);
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1AdminPlatformFeaturesCreate({
    mutation: {
      onSuccess: (result) => {
        queryClient.setQueryData(getV1AdminPlatformFeaturesRetrieveQueryKey(), result);
        const saved = result.features.find((item) => item.key === feature.key);
        setSuccess(`${feature.title} is now ${saved?.enabled ? "on" : "off"}. The change was audit-logged.`);
        setReason("");
      }
    }
  });
  useEffect(() => {
    setWanted(feature.enabled);
  }, [feature.enabled]);
  const changed = wanted !== feature.enabled;
  const switchId = useId();

  function submit(event: FormEvent) {
    event.preventDefault();
    setSuccess(undefined);
    setPreview(null);
    if (isFixturePreview) {
      setPreview(`${feature.title} would be switched ${wanted ? "on" : "off"}. Reason: ${reason.trim()}`);
      return;
    }
    mutation.mutate({ data: { key: feature.key, enabled: wanted, reason: reason.trim() } });
  }

  return (
    <form className="admin-action-form admin-feature-row" onSubmit={submit}>
      <div className="admin-feature-head">
        <label className="admin-switch" htmlFor={switchId}>
          <input
            aria-describedby={`${switchId}-description`}
            checked={wanted}
            id={switchId}
            onChange={(event) => {
              setWanted(event.target.checked);
              setSuccess(undefined);
              setPreview(null);
              mutation.reset();
            }}
            role="switch"
            type="checkbox"
          />
          <span aria-hidden="true" className="admin-switch-track" />
          <span className="admin-switch-label">{feature.title}</span>
        </label>
        <Chip tone={feature.enabled ? "ok" : "neutral"}>{feature.enabled ? "On" : "Off"}</Chip>
      </div>
      <p className="muted admin-feature-description" id={`${switchId}-description`}>{feature.description}</p>
      <div className="admin-detail-grid">
        <div className="admin-review-row">
          <span>Last change</span>
          <strong>
            {feature.last_change
              ? `${feature.last_change.enabled ? "On" : "Off"} · ${formatDateTime(feature.last_change.changed_at)} · ${platformFeatureChangedBy(feature)}`
              : "Never changed (default: off)"}
          </strong>
        </div>
        {feature.last_change?.reason ? (
          <div className="admin-review-row">
            <span>Reason</span>
            <strong>{feature.last_change.reason}</strong>
          </div>
        ) : null}
      </div>
      {changed ? (
        <>
          <TextAreaInput
            hint="Required. Saved with the change in the settings history and the audit log."
            label="Reason for this change"
            onChange={setReason}
            required
            rows={2}
            value={reason}
          />
          <ActionFooter
            disabled={reason.trim().length === 0}
            mutation={mutation}
            previewMessage={preview}
            submitLabel={`Switch ${wanted ? "on" : "off"}`}
          />
        </>
      ) : success ? (
        <Banner tone="ok" title="Change saved">{success}</Banner>
      ) : null}
    </form>
  );
}

/** U33-DEC-09: the platform's Late and Default days, for loans without contract days (superadmin). */
function LoanStatusDaysCard() {
  const queryClient = useQueryClient();
  const daysQuery = useV1AdminLoanStatusDaysRetrieve({ query: { enabled: !isFixturePreview, retry: false, staleTime: 0 } });
  const days = daysQuery.data;
  const [lateEdit, setLate] = useState<string | null>(null);
  const [defaultEdit, setDefaulted] = useState<string | null>(null);
  const late = lateEdit ?? String(days?.late_days ?? "");
  const defaulted = defaultEdit ?? String(days?.default_days ?? "");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1AdminLoanStatusDaysUpdate({
    mutation: {
      onSuccess: (result, submitted) => {
        queryClient.setQueryData(getV1AdminLoanStatusDaysRetrieveQueryKey(), result);
        setLate((current) => current === String(submitted.data.late_days) ? null : current);
        setDefaulted((current) => current === String(submitted.data.default_days) ? null : current);
        setSuccess(`Loans without contract days are Late from day ${result.late_days} and in Default from day ${result.default_days}. The change was audit-logged.`);
        setReason((current) => current.trim() === submitted.data.reason ? "" : current);
      }
    }
  });
  const lateDays = Number(late);
  const defaultDays = Number(defaulted);
  const maximum = days?.maximum_days ?? 365;
  const pairValid = Number.isInteger(lateDays) && Number.isInteger(defaultDays) && lateDays >= 1 && lateDays < defaultDays && defaultDays <= maximum;
  const changed = Boolean(days) && (lateDays !== days?.late_days || defaultDays !== days?.default_days);

  function submit(event: FormEvent) {
    event.preventDefault();
    setSuccess(undefined);
    setPreview(null);
    if (isFixturePreview) {
      setPreview(`Late from day ${lateDays}, Default from day ${defaultDays}. Reason: ${reason.trim()}`);
      return;
    }
    mutation.mutate({ data: { late_days: lateDays, default_days: defaultDays, reason: reason.trim() } });
  }

  return (
    <Card padded>
      <SectionHeader
        description="Days after the due date of the first unpaid installment (Europe/Zurich). Before the Late day the payment is Due. A loan with its contract's own days keeps them. Loans follow new days at their next status check."
        title="Late and default days"
      />
      {isFixturePreview ? <p className="muted admin-manage-hint">The days are read from the server; the preview has none.</p> : null}
      {daysQuery.error ? <Banner tone="bad" title="Could not load the late and default days">{errorMessage(daysQuery.error)}</Banner> : null}
      {days ? (
        <form className="admin-action-form" onSubmit={submit}>
          <div className="admin-detail-grid">
            <div className="admin-review-row">
              <span>In use</span>
              <strong>Late from day {days.late_days}, Default from day {days.default_days}</strong>
            </div>
            <div className="admin-review-row">
              <span>U33-DEC-09 default</span>
              <strong>Late from day {days.default_late_days}, Default from day {days.default_default_days}</strong>
            </div>
            <div className="admin-review-row">
              <span>Last change</span>
              <strong>{days.last_change ? `${formatDateTime(days.last_change.changed_at)} · ${days.last_change.changed_by_email || "System"}${days.last_change.reason ? ` · ${days.last_change.reason}` : ""}` : "Never changed"}</strong>
            </div>
          </div>
          <div className="admin-form-grid">
            <TextInput integer label="Late from day" onChange={setLate} required type="number" value={late} />
            <TextInput integer label="Default from day" onChange={setDefaulted} required type="number" value={defaulted} />
          </div>
          {!pairValid ? <Banner tone="warn" title="Check the days">Late must start before Default: 1 ≤ Late &lt; Default ≤ {maximum}.</Banner> : null}
          {changed && pairValid ? (
            <>
              <TextAreaInput
                hint="Required. Saved with the change in the settings history and the audit log."
                label="Reason for the new days"
                onChange={setReason}
                required
                rows={2}
                value={reason}
              />
              <ActionFooter disabled={reason.trim().length === 0} mutation={mutation} previewMessage={preview} submitLabel="Save the days" />
            </>
          ) : success ? (
            <Banner tone="ok" title="Days saved">{success}</Banner>
          ) : null}
        </form>
      ) : null}
    </Card>
  );
}

function PlatformFeaturesCard() {
  const featuresQuery = useV1AdminPlatformFeaturesRetrieve({
    query: {
      enabled: !isFixturePreview,
      placeholderData: isFixturePreview ? platformFeaturesPreviewState : undefined,
      retry: false,
      staleTime: 0
    }
  });
  const features = featuresQuery.data?.features ?? [];
  return (
    <Card padded>
      <SectionHeader
        action={<Button icon="refresh" onClick={() => refetchLive(featuresQuery.refetch)} size="sm">Refresh</Button>}
        description="Optional investor features. Each change needs a reason and is saved in the settings history and the audit log."
        title="Platform features"
      />
      {featuresQuery.error ? <Banner tone="bad" title="Could not load platform features">{errorMessage(featuresQuery.error)}</Banner> : null}
      {features.length ? (
        features.map((feature) => <PlatformFeatureRow feature={feature} key={feature.key} />)
      ) : featuresQuery.isPending && !isFixturePreview ? (
        <Empty icon="settings" title="Loading platform features">Reading the current switches.</Empty>
      ) : null}
    </Card>
  );
}

export function SettingsPanel() {
  const [categoryParam, setCategory] = useAdminParam("category", CategoryEnum.registration);
  const category = ((Object.values(CategoryEnum) as string[]).includes(categoryParam)
    ? categoryParam
    : CategoryEnum.registration) as DocumentCategory;
  const [templateSearch, setTemplateSearch] = useAdminParam("q");
  const [showTemplateForm, setShowTemplateForm] = useState(false);
  const [defaultTemplateVersionId, setDefaultTemplateVersionId] = useState("");
  const debouncedTemplateSearch = useDebouncedValue(templateSearch);
  const versionsQuery = useDocumentTemplateVersionsData({
    category,
    q: debouncedTemplateSearch || undefined,
    limit: 100
  });
  const versions = versionsQuery.data ?? [];

  return (
    <div className="admin-content">
      <PreviewNotice>Superadmin settings use dummy templates in preview. Live template changes create immutable document versions.</PreviewNotice>
      <section className="admin-section">
        <PlatformFeaturesCard />
      </section>
      <section className="admin-section">
        <LoanStatusDaysCard />
      </section>
      <section className="admin-section">
        <Card padded>
          <EntityTableHeader
            action={
              <div className="row gap-8 wrap">
                <Button icon="refresh" onClick={() => refetchLive(versionsQuery.refetch)} size="sm">Refresh</Button>
                <Button
                  icon="plus"
                  onClick={() => {
                    setDefaultTemplateVersionId("");
                    setShowTemplateForm(true);
                  }}
                  size="sm"
                  variant="primary"
                >
                  Create version
                </Button>
              </div>
            }
            description="Versioned clickwrap templates by category. Published versions are immutable evidence anchors."
            filters={<SelectInput label="Category" onChange={setCategory} options={Object.values(CategoryEnum)} value={category} />}
            onSearch={setTemplateSearch}
            search={templateSearch}
            searchPlaceholder="Search title, key, legal ref, hash, UUID"
            title="Document templates"
          />
          {versionsQuery.error ? <Banner tone="bad" title="Could not load document templates">{errorMessage(versionsQuery.error)}</Banner> : null}
          {versions.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Template</th>
                    <th>Status</th>
                    <th>Version</th>
                    <th>Published</th>
                    <th>PDF</th>
                    <th>Hash</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {versions.map((version) => (
                    <tr key={version.id}>
                      <td><strong>{version.template.name}</strong><span className="mono muted">{version.id}</span></td>
                      <td>
                        <Chip tone={version.template.current_published_version_id === version.id ? "ok" : statusTone(version.status)}>
                          {version.template.current_published_version_id === version.id ? "Current" : labelize(version.status)}
                        </Chip>
                      </td>
                      <td>v{version.version_number}</td>
                      <td>{formatDateTime(version.published_at)}</td>
                      <td>
                        {version.document_pdf ? (
                          <>
                            <strong>{version.document_pdf.original_filename}</strong>
                            <span className="mono muted">SHA-256 {version.document_pdf.checksum_sha256.slice(0, 12)}…</span>
                          </>
                        ) : (
                          <span className="muted">Made by the platform</span>
                        )}
                      </td>
                      <td className="mono">{version.content_hash}</td>
                      <td>
                        <div className="row gap-8 wrap">
                          <Button
                            onClick={() => {
                              setDefaultTemplateVersionId(version.id);
                              setShowTemplateForm(true);
                            }}
                            size="sm"
                          >
                            Publish / clone
                          </Button>
                          <UnsupportedRemoveNote label="Template version" />
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="doc" title="No template versions">
              Create a draft or publish an initial version for this category.
            </Empty>
          )}
        </Card>
      </section>
      <section className="admin-section">
        <Card padded>
          <SectionHeader
            description="Admin users and user account access controls now live in the Users module so account-level actions are reviewed from one place."
            title="User account administration"
          />
          <p className="muted">
            Open the Users module to search platform users, create admin accounts, restrict or reactivate accounts, and start superadmin read-only views.
          </p>
        </Card>
      </section>
      {showTemplateForm ? (
        <Modal title="Document template version" onClose={() => setShowTemplateForm(false)}>
          <DocumentTemplateForm
            category={category}
            defaultVersionId={defaultTemplateVersionId || versions[0]?.id || ""}
            versions={versions}
            onDone={() => {
              setShowTemplateForm(false);
              refetchLive(versionsQuery.refetch);
            }}
          />
        </Modal>
      ) : null}
    </div>
  );
}

const qaDevModePreviewState: QaDevModeState = {
  allowed: true,
  is_enabled: false,
  current_time: new Date().toISOString(),
  entered_at: null,
  entered_by_user_id: null,
  snapshot_created_at: null,
  has_snapshot: false,
  has_seed: true,
  seed_created_at: new Date().toISOString(),
  default_restore_target: "seed",
  note: "",
  last_advanced_at: null,
  last_advance_summary: {},
  max_advance_days: 120,
  environment: "preview"
};

function qaSummaryBatches(state: QaDevModeState | undefined) {
  const summary = state?.last_advance_summary;
  if (!summary || typeof summary !== "object" || Array.isArray(summary)) return [];
  const batches = (summary as Record<string, unknown>).batches;
  return Array.isArray(batches) ? batches.slice(-8) : [];
}

function qaFailedCount(state: QaDevModeState | undefined) {
  const summary = state?.last_advance_summary;
  if (!summary || typeof summary !== "object" || Array.isArray(summary)) return 0;
  const failed = (summary as Record<string, unknown>).failed_count;
  return typeof failed === "number" ? failed : 0;
}

export function QaDevModePanel({
  onClockChange,
  onRestored
}: {
  onClockChange: (businessDate: string) => void;
  onRestored: (target: "seed" | "snapshot") => void;
}) {
  const [note, setNote] = useState("QA session");
  const [days, setDays] = useState("1");
  const [confirmation, setConfirmation] = useState("");
  const [notice, setNotice] = useState("");
  const stateQuery = useV1QaDevModeRetrieve({
    query: {
      enabled: !isFixturePreview,
      placeholderData: isFixturePreview ? qaDevModePreviewState : undefined,
      retry: false,
      staleTime: 0
    }
  });
  const enable = useV1QaDevModeEnableCreate();
  const advance = useV1QaDevModeAdvanceCreate();
  const revert = useV1QaDevModeRevertCreate();
  const snapshot = useV1QaDevModeSnapshotCreate();
  const state = stateQuery.data ?? qaDevModePreviewState;
  const failedCount = qaFailedCount(state);
  const batches = qaSummaryBatches(state);
  const busy = stateQuery.isFetching || enable.isPending || advance.isPending || revert.isPending || snapshot.isPending;

  function refresh() {
    refetchLive(stateQuery.refetch);
  }

  function enableMode() {
    if (isFixturePreview) {
      setNotice("Preview mode: enabling QA would create a database snapshot and pin simulated time.");
      return;
    }
    enable.mutate(
      { data: { note } },
      {
        onSuccess: (result) => {
          setNotice("QA mode enabled. A database snapshot was captured at entry.");
          if (result.current_time) {
            onClockChange(new Date(result.current_time).toLocaleDateString("en-CA", { timeZone: "Europe/Zurich" }));
          }
          refresh();
        }
      }
    );
  }

  function advanceTime() {
    const parsedDays = intValue(days, 1);
    if (isFixturePreview) {
      setNotice(`Preview mode: advancing ${parsedDays} day(s) would run daily scheduled jobs.`);
      return;
    }
    advance.mutate(
      { data: { days: parsedDays } },
      {
        onSuccess: (result) => {
          setNotice(`QA clock advanced by ${parsedDays} day(s). Scheduled jobs were run for crossed business dates.`);
          if (result.current_time) {
            onClockChange(new Date(result.current_time).toLocaleDateString("en-CA", { timeZone: "Europe/Zurich" }));
          }
          refresh();
        }
      }
    );
  }

  function saveSnapshot() {
    if (isFixturePreview) {
      setNotice("Preview mode: a manual snapshot would be saved without replacing the seed.");
      return;
    }
    snapshot.mutate(undefined, { onSuccess: () => {
      setNotice("Snapshot saved. The seed baseline is unchanged.");
      refresh();
    }});
  }

  function revertMode(target: "seed" | "snapshot") {
    if (isFixturePreview) {
      setNotice(`Preview mode: the saved ${target} and its clock would be restored.`);
      return;
    }
    revert.mutate(
      { data: { confirmation, target } },
      {
        onSuccess: (result) => onRestored(result.restored_target)
      }
    );
  }

  if (!isFixturePreview && stateQuery.error) {
    return <Banner tone="bad" title="Could not load QA mode">{errorMessage(stateQuery.error)}
      <Button onClick={refresh}>Try again</Button>
    </Banner>;
  }
  if (!isFixturePreview && !stateQuery.data) return <Empty icon="clock" title="Loading QA controls">Checking this environment.</Empty>;
  if (!state.allowed) return null;

  return (
    <div className="admin-content">
      <PreviewNotice>QA mode is dummy-only in preview. QA deployments require an active admin session.</PreviewNotice>
      <section className="admin-section">
        <Card padded>
          <SectionHeader
            description="Temporary staging/local controls for deterministic QA. This must never be enabled in production."
            title="QA development mode"
          />
          {stateQuery.error ? (
            <Banner tone="bad" title="Could not load QA mode">
              {errorMessage(stateQuery.error)}
            </Banner>
          ) : null}
          {!state.allowed ? (
            <Banner tone="warn" title="Disabled by deployment config">
              Set QA_DEV_MODE_ALLOWED=true in a non-production environment to use this panel.
            </Banner>
          ) : null}
          {notice ? (
            <Banner tone="info" title="QA action">
              {notice}
            </Banner>
          ) : null}
          <div className="admin-detail-grid">
            <div className="admin-review-row">
              <span>Environment</span>
              <strong>{state.environment}</strong>
            </div>
            <div className="admin-review-row">
              <span>Mode</span>
              <strong>
                <Chip tone={state.is_enabled ? "warn" : "neutral"}>{state.is_enabled ? "Enabled" : "Disabled"}</Chip>
              </strong>
            </div>
            <div className="admin-review-row">
              <span>Simulated time</span>
              <strong>{state.current_time ? formatDateTime(state.current_time) : "-"}</strong>
            </div>
            <div className="admin-review-row">
              <span>Entered at</span>
              <strong>{state.entered_at ? formatDateTime(state.entered_at) : "-"}</strong>
            </div>
            <div className="admin-review-row">
              <span>Snapshot</span>
              <strong>{state.snapshot_created_at ? formatDateTime(state.snapshot_created_at) : "No manual snapshot"}</strong>
            </div>
            <div className="admin-review-row">
              <span>Seed baseline</span>
              <strong>{state.seed_created_at ? formatDateTime(state.seed_created_at) : "Not configured"}</strong>
            </div>
            <div className="admin-review-row">
              <span>Max advance</span>
              <strong>{state.max_advance_days} days per action</strong>
            </div>
          </div>
        </Card>
      </section>

      <section className="admin-module-grid">
        <Card padded>
          <SectionHeader
            description="Creates a database snapshot and pins now_utc() to the QA clock."
            title="Enable mode"
          />
          <Field label="QA session note">
            <textarea
              onChange={(event) => setNote(event.target.value)}
              rows={3}
              value={note}
            />
          </Field>
          {enable.error ? <Banner tone="bad" title="Could not enable QA mode">{errorMessage(enable.error)}</Banner> : null}
          <OperationConfirmButton
            confirmLabel="Enable QA mode"
            description="A database snapshot is created before mode is enabled. Use only on staging/local data."
            details={[
              { label: "Environment", value: state.environment },
              { label: "Snapshot", value: "Captured before enabling" }
            ]}
            disabled={!state.allowed || state.is_enabled || busy}
            onConfirm={enableMode}
            title="Enable QA development mode"
            variant="danger"
          >
            Enable QA mode
          </OperationConfirmButton>
        </Card>

        <Card padded>
          <SectionHeader
            description="Advances the simulated clock by whole days and runs the daily scheduled jobs for each crossed Zurich business date."
            title="Advance time"
          />
          <Field hint="Use small increments when testing irreversible transitions." label="Days to advance">
            <input
              max={state.max_advance_days}
              min={1}
              onChange={(event) => setDays(event.target.value)}
              type="number"
              value={days}
            />
          </Field>
          {advance.error ? <Banner tone="bad" title="Could not advance time">{errorMessage(advance.error)}</Banner> : null}
          <OperationConfirmButton
            confirmLabel="Advance and run jobs"
            description="This runs balance ageing, servicing status, funding expiry, reconciliation sync and due-email dispatch for crossed business dates."
            details={[
              { label: "Current simulated time", value: state.current_time ? formatDateTime(state.current_time) : "-" },
              { label: "Days", value: days || "0" }
            ]}
            disabled={!state.allowed || !state.is_enabled || busy}
            onConfirm={advanceTime}
            title="Advance QA time"
            variant="danger"
          >
            Advance time
          </OperationConfirmButton>
        </Card>

        <Card padded>
          <SectionHeader
            description="Save a test checkpoint without changing the original seed. Both restore points remain available after a restore."
            title="Snapshots and restore"
          />
          {snapshot.error ? <Banner tone="bad" title="Could not save snapshot">{errorMessage(snapshot.error)}</Banner> : null}
          <OperationConfirmButton
            confirmLabel="Create snapshot"
            description="Replace the manual checkpoint with the current database and QA clock. The seed is not changed."
            details={[{ label: "Current simulated time", value: state.current_time ? formatDateTime(state.current_time) : "-" }]}
            disabled={!state.is_enabled || busy}
            onConfirm={saveSnapshot}
            title="Create QA snapshot"
          >Create snapshot</OperationConfirmButton>
          <Banner tone="bad" title="Destructive QA reset">
            Restore removes database changes after the chosen point. Sent emails and uploaded files cannot be undone. You may need to sign in again if your account changed.
          </Banner>
          {!state.has_snapshot && state.has_seed ? <p className="muted">No manual snapshot exists. The seed is the default restore point.</p> : null}
          <Field hint='Type "REVERT QA DB" exactly.' label="Confirmation">
            <input
              aria-label="Confirmation"
              onChange={(event) => setConfirmation(event.target.value)}
              value={confirmation}
            />
          </Field>
          {revert.error ? <Banner tone="bad" title="Could not revert QA mode">{errorMessage(revert.error)}</Banner> : null}
          <div className="row gap-8 wrap">
            {(["snapshot", "seed"] as const).map((target) => <OperationConfirmButton
              key={target}
              confirmLabel={`Restore ${target}`}
              description={target === "seed" ? "Return to the original seeded accounts, balances, loans and clock." : "Return to the most recently saved manual checkpoint and its clock."}
              details={[{ label: "Restore point", value: target }, { label: "Confirmation", value: confirmation || "-" }]}
              disabled={!(target === "seed" ? state.has_seed : state.has_snapshot) || confirmation !== "REVERT QA DB" || busy}
              onConfirm={() => revertMode(target)}
              title={`Restore QA ${target}`}
              variant="danger"
            >Restore {target}</OperationConfirmButton>)}
          </div>
        </Card>
      </section>

      <section className="admin-section">
        <Card padded>
          <SectionHeader
            description="Last advance result. Failed scheduled jobs should be investigated before continuing QA."
            title="Scheduled-job replay"
          />
          {failedCount ? (
            <Banner tone="bad" title="Scheduled jobs failed">
              {failedCount} job run(s) failed during the last advancement.
            </Banner>
          ) : state.last_advanced_at ? (
            <Banner tone="ok" title="Last advancement completed">
              No scheduled-job failures were reported.
            </Banner>
          ) : null}
          {batches.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>As of</th>
                    <th>Business date</th>
                    <th>Results</th>
                  </tr>
                </thead>
                <tbody>
                  {batches.map((batch, index) => {
                    const row = batch as Record<string, unknown>;
                    const results = Array.isArray(row.results) ? row.results : [];
                    return (
                      <tr key={`${row.as_of}-${index}`}>
                        <td>{typeof row.as_of === "string" ? formatDateTime(row.as_of) : "-"}</td>
                        <td>{typeof row.business_date === "string" ? row.business_date : "-"}</td>
                        <td>
                          <div className="row gap-8 wrap">
                            {results.map((result, resultIndex) => {
                              const job = result as Record<string, unknown>;
                              const status = String(job.status ?? "");
                              return (
                                <Chip key={`${job.job_name}-${resultIndex}`} tone={status === "failed" ? "bad" : status === "skipped" ? "neutral" : "ok"}>
                                  {String(job.job_name ?? "job")}: {labelize(status)}
                                </Chip>
                              );
                            })}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="clock" title="No replay history">
              Advance QA time to see which scheduled jobs ran.
            </Empty>
          )}
        </Card>
      </section>
    </div>
  );
}

// 2026-12-07 (owner decision): the Fee Schedule is published for reading only (no checkbox).
const READ_ONLY_TEMPLATE_CATEGORIES: readonly string[] = [CategoryEnum.fee_schedule];

function DocumentTemplateForm({
  category,
  defaultVersionId,
  versions = [],
  onDone
}: {
  category: DocumentCategory;
  defaultVersionId: string;
  versions?: DocumentTemplateVersion[];
  onDone?: () => void;
}) {
  const readOnlyCategory = READ_ONLY_TEMPLATE_CATEGORIES.includes(category);
  const fixedConsent = category === CategoryEnum.primary_market_investment || category === CategoryEnum.secondary_market_purchase;
  const [name, setName] = useState("BANXUM Terms Template");
  const [title, setTitle] = useState("BANXUM Terms");
  const [body, setBody] = useState("Advisor-approved body will be inserted here.");
  const [checkboxes, setCheckboxes] = useState(readOnlyCategory ? "" : "I accept these terms.\nI understand the platform risks.");
  // 2026-12-07 (owner decision): the official PDF of the version (made from the lawyers'
  // document). The public download is then this file.
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [uploadingPdf, setUploadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [publishNow, setPublishNow] = useState(false);
  const [versionId, setVersionId] = useState(defaultVersionId);
  const [versionQuery, setVersionQuery] = useState(defaultVersionId);
  const [legalRef, setLegalRef] = useState("");
  const [preview, setPreview] = useState<string | null>(null);
  const create = useV1DocumentsAdminTemplatesVersionsCreate({
    mutation: { onSuccess: () => onDone?.() }
  });
  const publish = useV1DocumentsAdminTemplatesVersionsPublishCreate({
    mutation: { onSuccess: () => onDone?.() }
  });

  useEffect(() => {
    setVersionId(defaultVersionId);
    setVersionQuery(defaultVersionId);
  }, [defaultVersionId]);

  async function createVersion(event: FormEvent) {
    event.preventDefault();
    const data: DocumentTemplateVersionCreateRequest = {
      category,
      name,
      title,
      body,
      checkbox_labels: fixedConsent ? [] : checkboxes.split("\n").map((line) => line.trim()).filter(Boolean),
      publish_now: publishNow,
      legal_review_reference: legalRef || undefined
    };
    if (isFixturePreview) {
      setPreview(`${name} version would be created for ${labelize(category)}${pdfFile ? ` with the PDF ${pdfFile.name}` : ""}.`);
      return;
    }
    setPdfError(null);
    if (pdfFile) {
      setUploadingPdf(true);
      try {
        // The generated type names the multipart file a string; the request sends the File.
        const uploaded = await v1DocumentsAdminTemplatesPdfCreate({ file: pdfFile as unknown as string });
        data.document_pdf_file_id = uploaded.id;
      } catch (error) {
        setPdfError(errorMessage(error));
        return;
      } finally {
        setUploadingPdf(false);
      }
    }
    create.mutate({ data });
  }

  const selectedVersion = versions.find((item) => item.id === (versionId || defaultVersionId));

  function publishVersion() {
    if (isFixturePreview) {
      setPreview(`Template version ${versionId || defaultVersionId} would be published.`);
      return;
    }
    publish.mutate({ templateVersionId: versionId || defaultVersionId, data: { legal_review_reference: legalRef } });
  }

  return (
    <div className="admin-form-panel">
      <h2>Create or publish template</h2>
      <form className="admin-action-form" onSubmit={createVersion}>
        <FieldGrid>
          <TextInput label="Name" onChange={setName} required value={name} />
          <TextInput label="Title" onChange={setTitle} required value={title} />
          <TextInput label="Legal review reference" onChange={setLegalRef} value={legalRef} />
        </FieldGrid>
        <TextAreaInput label="Body" onChange={setBody} required rows={5} value={body} />
        {readOnlyCategory ? (
          <p className="muted">This document is published for reading only. It has no checkbox.</p>
        ) : fixedConsent ? (
          <p className="muted">The investment agreement and risk statements are fixed. BANXUM records both when the investor accepts.</p>
        ) : (
          <TextAreaInput hint="One checkbox label per line." label="Checkbox labels" onChange={setCheckboxes} rows={3} value={checkboxes} />
        )}
        <Field hint="Optional. When you add a PDF (made from the lawyers' document), the page's Download PDF gives this file. The page text stays the Body above, so both must have the same content." label="Official PDF">
          <input accept="application/pdf" aria-label="Official PDF" onChange={(event) => setPdfFile(event.target.files?.[0] ?? null)} type="file" />
        </Field>
        <label className="check-row">
          <input checked={publishNow} onChange={(event) => setPublishNow(event.target.checked)} type="checkbox" />
          Publish immediately after creation.
        </label>
        {create.error || publish.error ? <Banner tone="bad" title="Template action failed">{errorMessage(create.error || publish.error)}</Banner> : null}
        {pdfError ? <Banner tone="bad" title="The PDF was not uploaded">{pdfError}</Banner> : null}
        {preview ? <Banner tone="info" title="Preview action recorded">{preview}</Banner> : null}
        <Button disabled={create.isPending || uploadingPdf} type="submit" variant="primary">{uploadingPdf ? "Uploading the PDF…" : "Create version"}</Button>
      </form>
      <div className="admin-action-form">
        <TemplateVersionLookupInput
          category={category}
          onChange={setVersionId}
          onQueryChange={setVersionQuery}
          query={versionQuery}
          value={versionId || defaultVersionId}
        />
        <OperationConfirmButton
          confirmLabel="Publish template"
          description="Publishing makes this immutable template version current for future clickwrap evidence. Existing accepted versions remain preserved."
          details={[
            { label: "Category", value: labelize(category) },
            { label: "Template version", value: versionId || defaultVersionId || "-" },
            {
              label: "Official PDF",
              value: selectedVersion?.document_pdf
                ? `${selectedVersion.document_pdf.original_filename} (SHA-256 ${selectedVersion.document_pdf.checksum_sha256})`
                : "None: the platform makes the PDF"
            },
            { label: "Legal review reference", value: legalRef || "Not provided" }
          ]}
          disabled={publish.isPending || !(versionId || defaultVersionId)}
          onConfirm={publishVersion}
          title="Confirm template publication"
          variant="primary"
        >
          Publish selected version
        </OperationConfirmButton>
      </div>
    </div>
  );
}

export function UserAccountsPanel() {
  // Filters, page and the open user dialog live in the URL:
  // /admin/users/<userId>/access?q=...&type=...&status=...&page=2
  const [search, setSearchParam] = useAdminParam("q");
  const [accountType, setAccountTypeParam] = useAdminParam("type");
  const [status, setStatusParam] = useAdminParam("status");
  const [pageParam, setPageParam] = useAdminParam("page");
  const page = Math.max(0, intValue(pageParam, 1) - 1);
  const setPage = (update: number | ((current: number) => number)) => {
    const next = typeof update === "function" ? update(page) : update;
    setPageParam(next > 0 ? String(next + 1) : "");
  };
  const setSearch = (value: string) => { setSearchParam(value); setPageParam(""); };
  const setAccountType = (value: string) => { setAccountTypeParam(value); setPageParam(""); };
  const setStatus = (value: string) => { setStatusParam(value); setPageParam(""); };
  const [showCreate, setShowCreate] = useState(false);
  const [userSegments, setUserSegments] = useAdminSegments("users");
  const dialogUserId = userSegments[0] ?? "";
  const dialog = userSegments[1] === "access" || userSegments[1] === "documents" || userSegments[1] === "messages" ? userSegments[1] : "";
  const [impersonationNotice, setImpersonationNotice] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const pageSize = 25;
  const usersQuery = useAdminUsersDirectoryData({
    q: debouncedSearch,
    account_type: accountType || undefined,
    status: status || undefined,
    limit: pageSize,
    offset: page * pageSize
  });
  const users = usersQuery.data?.results ?? [];
  const total = usersQuery.data?.count ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const impersonationMutation = useV1AdminOpsUsersReadonlyImpersonationCreate();
  // A reloaded dialog link may name a user who is not on the current page.
  const dialogUserLookup = useAdminUsersDirectoryData(
    { q: dialogUserId, limit: 1, offset: 0 },
    Boolean(dialog && dialogUserId) && !users.some((user) => user.id === dialogUserId) && !usersQuery.isFetching
  );
  const dialogUser = dialog
    ? users.find((user) => user.id === dialogUserId)
      ?? dialogUserLookup.data?.results.find((user) => user.id === dialogUserId)
      ?? null
    : null;
  const accessUser = dialog === "access" ? dialogUser : null;
  const documentsUser = dialog === "documents" ? dialogUser : null;
  const messagesUser = dialog === "messages" ? dialogUser : null;
  const openUserDialog = (user: AdminUserDirectoryRow | null, kind: "access" | "documents" | "messages" = "access") =>
    setUserSegments(user ? [user.id, kind] : []);

  function userDisplay(user: AdminUserDirectoryRow) {
    return user.full_name || user.email || user.id;
  }

  function startReadOnlyImpersonation(user: AdminUserDirectoryRow) {
    if (isFixturePreview) {
      setImpersonationNotice(`Preview would open a read-only view as ${userDisplay(user)}.`);
      return;
    }
    impersonationMutation.mutate(
      { userId: user.id },
      {
        onSuccess: (response) => {
          writeReadonlyImpersonation(
            response.token,
            `${response.target_full_name || response.target_email} (${response.target_email})`,
            response.expires_in_seconds
          );
          window.open("/", "_blank", "noopener,noreferrer");
          setImpersonationNotice(`Read-only portal opened for ${response.target_email}.`);
        }
      }
    );
  }

  return (
    <div className="admin-content">
      <PreviewNotice>User records are dummy data in preview. Live mode queries users server-side with pagination.</PreviewNotice>
      <Card padded>
        <EntityTableHeader
          action={<Button icon="plus" onClick={() => setShowCreate(true)} size="sm" variant="primary">Create admin</Button>}
          description="Search every platform account by name, email, investor reference or UUID. Account-level actions are audited here."
          onSearch={setSearch}
          search={search}
          searchPlaceholder="Search name, email, reference, UUID"
          title="User accounts"
        />
        <FieldGrid>
          <SelectInput
            label="Account type"
            onChange={setAccountType}
            options={["", "natural_person_lender", "legal_entity_lender_representative", "admin", "superadmin"]}
            value={accountType}
          />
          <SelectInput
            label="Account status"
            onChange={setStatus}
            options={["", "pending_kyc", "active", "restricted", "locked", "closed"]}
            value={status}
          />
        </FieldGrid>
        {usersQuery.error ? (
          <Banner
            actions={<Button disabled={usersQuery.isFetching} onClick={() => refetchLive(usersQuery.refetch)} size="sm">{usersQuery.isFetching ? "Retrying..." : "Retry"}</Button>}
            tone="bad"
            title="Could not load users"
          >
            {errorMessage(usersQuery.error)}
          </Banner>
        ) : null}
        {impersonationMutation.error ? <Banner tone="bad" title="Could not start read-only view">{errorMessage(impersonationMutation.error)}</Banner> : null}
        {impersonationNotice ? <Banner tone="info" title="Read-only view">{impersonationNotice}</Banner> : null}
        {users.length ? (
          <>
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Email</th>
                    <th>User ID</th>
                    <th>Reference</th>
                    <th>Type</th>
                    <th>Status</th>
                    <th>Phone verification</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((user) => (
                    <tr key={user.id}>
                      <td className="admin-user-name-cell">
                        <strong>{user.full_name || "-"}</strong>
                      </td>
                      <td>
                        <span className="admin-email-cell">{user.email}</span>
                      </td>
                      <td>
                        <span className="admin-id-cell mono muted">{user.id}</span>
                      </td>
                      <td className="mono">{user.investor_reference || "-"}</td>
                      <td><Chip tone="neutral">{labelize(user.account_type)}</Chip></td>
                      <td><Chip tone={statusTone(user.status)}>{labelize(user.status)}</Chip></td>
                      <td>{user.phone_verified ? <Chip tone="ok">Phone verified</Chip> : <Chip tone="neutral">Phone unverified</Chip>}</td>
                      <td>{formatDateTime(user.date_joined)}</td>
                      <td>
                        <div className="row gap-8 wrap">
                          <Button onClick={() => openUserDialog(user, "access")} size="sm">Access controls</Button>
                          <Button onClick={() => openUserDialog(user, "documents")} size="sm" variant="ghost">Documents</Button>
                          <Button onClick={() => openUserDialog(user, "messages")} size="sm" variant="ghost">Help messages</Button>
                          <Button
                            disabled={!user.can_impersonate_readonly || impersonationMutation.isPending}
                            onClick={() => startReadOnlyImpersonation(user)}
                            size="sm"
                            variant="ghost"
                          >
                            Read-only view
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="admin-pager">
              <span className="muted">
                Showing {total === 0 ? 0 : page * pageSize + 1}&ndash;{Math.min(total, (page + 1) * pageSize)} of {total}
              </span>
              <div className="row gap-8">
                <Button disabled={page === 0} onClick={() => setPage((current) => Math.max(0, current - 1))} size="sm">Previous</Button>
                <span className="muted">Page {page + 1} of {pageCount}</span>
                <Button disabled={page >= pageCount - 1} onClick={() => setPage((current) => Math.min(pageCount - 1, current + 1))} size="sm">Next</Button>
              </div>
            </div>
          </>
        ) : usersQuery.error && !usersQuery.data ? null : (
          <Empty icon="search" title="No users found">
            Adjust the search or filters.
          </Empty>
        )}
      </Card>
      {showCreate ? (
        <Modal title="Create admin user" onClose={() => setShowCreate(false)}>
          <AdminUserCreateForm
            onCreated={() => {
              setShowCreate(false);
              refetchLive(usersQuery.refetch);
            }}
          />
        </Modal>
      ) : null}
      {accessUser ? (
        <Modal title={`Account access - ${userDisplay(accessUser)}`} onClose={() => openUserDialog(null)}>
          <AccountAccessForm
            defaultUserId={accessUser.id}
            defaultUserQuery={`${userDisplay(accessUser)} ${accessUser.email}`}
          />
        </Modal>
      ) : null}
      {documentsUser ? (
        <UserDocumentsModal
          onClose={() => openUserDialog(null)}
          user={documentsUser}
        />
      ) : null}
      {messagesUser ? <UserSupportRequestsModal onClose={() => openUserDialog(null)} user={messagesUser} /> : null}
    </div>
  );
}

/** U33-DEC-28/35: the investor's portal Help messages (SUP-) and closure requests (CLS-). */
function UserSupportRequestsModal({ onClose, user }: { onClose: () => void; user: AdminUserDirectoryRow }) {
  const requestsQuery = useV1AdminOpsUsersSupportRequestsRetrieve(user.id, { query: { enabled: !isFixturePreview, staleTime: 0 } });
  const rows = requestsQuery.data?.support_requests ?? [];
  return (
    <Modal onClose={onClose} title={`Help messages - ${user.full_name || user.email}`} wide>
      <p className="muted admin-manage-hint">
        Messages the investor sent from the portal and requests to close the account. Answers go by email from the support
        mailbox; a closure request opened an account access review task.
      </p>
      {isFixturePreview ? <p className="muted">The messages are read from the server; the preview has none.</p> : null}
      {requestsQuery.error ? <Banner tone="bad" title="Could not load the messages">{errorMessage(requestsQuery.error)}</Banner> : null}
      {rows.length ? (
        <div className="table-wrap admin-table-wrap">
          <table aria-label="Help messages and closure requests" className="admin-table">
            <thead><tr><th>Reference</th><th>Sent</th><th>Topic</th><th>Message</th><th>Email to the team</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td className="mono">
                    {row.reference}
                    {row.kind === "account_closure" ? (
                      <>
                        <br />
                        <Chip tone="warn">Closure request</Chip>{" "}
                        {row.admin_task_id ? <button className="link" onClick={() => navigateAdmin(adminHref("tasks", [row.admin_task_id as string]))} type="button">Open task</button> : null}
                      </>
                    ) : null}
                  </td>
                  <td>{formatDateTime(row.created_at)}</td>
                  <td>{row.topic || "-"}{row.context_label ? <small className="muted"> · {row.context_label}</small> : null}</td>
                  <td className="admin-message-cell">{row.message || "-"}</td>
                  <td>{row.team_email_status ? labelize(row.team_email_status) : "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : requestsQuery.isLoading || isFixturePreview ? null : (
        <Empty icon="docs" title="No messages">The investor has not sent a message from the portal.</Empty>
      )}
    </Modal>
  );
}

function UserDocumentsModal({
  onClose,
  user
}: {
  onClose: () => void;
  user: AdminUserDirectoryRow;
}) {
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const documentsQuery = useV1AdminOpsUsersDocumentsRetrieve(user.id, {
    query: {
      enabled: !isFixturePreview && Boolean(user.id),
      placeholderData: isFixturePreview
        ? {
            user: {
              id: user.id,
              email: user.email,
              full_name: user.full_name,
              investor_reference: user.investor_reference,
              account_type: user.account_type,
              status: user.status
            },
            documents: [],
            disclaimer:
              "Preview mode does not include accepted-document evidence. Live mode fetches this user-specific history from the backend."
          }
        : undefined
    }
  });
  const artifactMutation = useV1AdminOpsUsersDocumentsArtifactCreate();
  const documents = documentsQuery.data?.documents ?? [];

  function generate(documentRow: AdminUserDocument, outputFormat: "pdf" | "csv") {
    setError("");
    setSuccess("");
    if (isFixturePreview) {
      setSuccess(`${documentRow.title} would be generated as ${outputFormat.toUpperCase()}.`);
      return;
    }
    artifactMutation.mutate(
      {
        userId: user.id,
        acceptanceId: documentRow.id,
        data: {
          output_format:
            outputFormat === "csv"
              ? AdminUserDocumentArtifactRequestOutputFormatEnum.csv
              : AdminUserDocumentArtifactRequestOutputFormatEnum.pdf
        }
      },
      {
        onSuccess: (artifact) => {
          downloadArtifact(artifact);
          setSuccess(`Generated ${artifact.filename}.`);
        },
        onError: (mutationError) => setError(errorMessage(mutationError))
      }
    );
  }

  return (
    <Modal title={`Accepted documents - ${user.full_name || user.email}`} onClose={onClose}>
      <div className="col gap-16">
        <Banner tone="neutral" title="Accepted-document history">
          {documentsQuery.data?.disclaimer ?? "Each document is generated on demand from immutable clickwrap evidence."}
        </Banner>
        {documentsQuery.error ? <Banner tone="bad" title="Could not load documents">{errorMessage(documentsQuery.error)}</Banner> : null}
        {error ? <Banner tone="bad" title="Could not generate document">{error}</Banner> : null}
        {success ? <Banner tone="ok" title="Document generated">{success}</Banner> : null}
        <div className="admin-form-grid">
          <div className="admin-readonly-field"><span>Name</span><strong>{user.full_name || "-"}</strong></div>
          <div className="admin-readonly-field"><span>Email</span><strong>{user.email}</strong></div>
          <div className="admin-readonly-field"><span>Reference</span><strong className="mono">{user.investor_reference || "-"}</strong></div>
          <div className="admin-readonly-field"><span>Status</span><strong>{labelize(user.status)}</strong></div>
        </div>
        {documentsQuery.isLoading ? (
          <div className="muted">Loading accepted documents...</div>
        ) : documents.length ? (
          <div className="table-wrap admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Type</th>
                  <th>Accepted</th>
                  <th>Context</th>
                  <th>Hash</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((documentRow) => (
                  <tr key={documentRow.id}>
                    <td>
                      <strong>{documentRow.title}</strong>
                      <div className="muted small">{documentRow.template_title}</div>
                    </td>
                    <td><Chip tone="neutral">{documentRow.document_type}</Chip></td>
                    <td>{formatDateTime(documentRow.date)}</td>
                    <td>{documentRow.context_label}</td>
                    <td className="mono muted">{documentRow.content_hash.slice(0, 12)}...</td>
                    <td>
                      <div className="row gap-8 wrap">
                        <Button
                          disabled={artifactMutation.isPending}
                          icon="download"
                          onClick={() => generate(documentRow, "pdf")}
                          size="sm"
                          variant="ghost"
                        >
                          PDF
                        </Button>
                        {documentRow.output_formats.includes("csv") ? (
                          <Button
                            disabled={artifactMutation.isPending}
                            onClick={() => generate(documentRow, "csv")}
                            size="sm"
                            variant="ghost"
                          >
                            CSV
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty icon="doc" title="No accepted documents">
            This user has no accepted document evidence yet.
          </Empty>
        )}
      </div>
    </Modal>
  );
}

function AdminUserCreateForm({ onCreated }: { onCreated?: () => void }) {
  const [email, setEmail] = useState(adminFormDefaults.adminEmail);
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState(adminFormDefaults.adminFullName);
  const [preview, setPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | undefined>();
  const mutation = useV1AuthAdminUsersCreate({
    mutation: {
      onSuccess: () => {
        setSuccess("Admin user was created. Password reset remains superadmin-managed.");
        onCreated?.();
      }
    }
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    const data: AdminUserCreateRequest = { email, password, full_name: fullName };
    if (isFixturePreview) {
      setPreview(`${fullName} (${email}) would be created as an admin user.`);
      return;
    }
    mutation.mutate({ data });
  }

  return (
    <div className="admin-form-panel">
      <h2>Create admin user</h2>
      <p>Superadmin-created admins use email, password and email-code login. There is no forgot-password flow.</p>
      <form className="admin-action-form" onSubmit={submit}>
        <FieldGrid>
          <TextInput label="Email" onChange={setEmail} required type="email" value={email} />
          <TextInput label="Full name" onChange={setFullName} required value={fullName} />
          <TextInput label="Initial password" onChange={setPassword} required type="password" value={password} />
        </FieldGrid>
        <ActionFooter mutation={mutation} previewMessage={preview} successMessage={success} submitLabel="Create admin" />
      </form>
    </div>
  );
}

function StatLike({ label, value, sub }: { label: string; value: ReactNode; sub?: string }) {
  return (
    <Card padded className="admin-stat-like">
      <span>{label}</span>
      <strong>{value}</strong>
      {sub ? <small>{sub}</small> : null}
    </Card>
  );
}
