import { useQueryClient } from "@tanstack/react-query";

import {
  getV1InvestorPortalNotificationsRetrieveQueryKey,
  useV1InvestorPortalActivityRetrieve,
  useV1InvestorPortalBalancesRetrieve,
  useV1InvestorPortalDashboardRetrieve,
  useV1InvestorPortalDepositInstructionsRetrieve,
  useV1InvestorPortalDocumentsRetrieve,
  useV1InvestorPortalReportsRetrieve,
  useV1InvestorPortalReportsSummaryRetrieve,
  useV1InvestorPortalFeaturesRetrieve,
  useV1InvestorPortalFxRetrieve,
  useV1InvestorPortalNotificationsClearCreate,
  useV1InvestorPortalNotificationsReadAllCreate,
  useV1InvestorPortalNotificationsReadCreate,
  useV1InvestorPortalNotificationsRetrieve,
  useV1InvestorPortalPortfolioRetrieve,
  useV1InvestorPortalPrimaryOrdersRetrieve,
  useV1InvestorPortalSecondaryMarketRetrieve,
  useV1ServicingLoanRiskNotesList,
  useV1MarketplacePrimaryComingSoonList,
  useV1MarketplacePrimaryLoansRetrieve,
  useV1MarketplacePrimaryOpportunitiesList,
  useV1MarketplacePrimaryPublicOriginatorsList,
  useV1MarketplacePrimaryPublicProjectsList,
  useV1MarketplacePrimarySavedRetrieve,
  useV1MarketplaceSecondaryListingsRetrieve,
  useV1MarketplaceSecondaryListingsList,
  useV1InvestorSmartInvestRetrieve
} from "../api/generated/banxumApi";
import type {
  InvestorReports,
  InvestorReportSummary,
  InvestorDepositInstructions,
  InvestorDocuments,
  InvestorNotifications,
  InvestorPortalFeatures,
  PublicOriginator
} from "../api/generated/banxumApi";
import {
  activityFixture,
  balancesFixture,
  comingSoonLoansFixture,
  dashboardFixture,
  fxFixture,
  loanDetailsFixture,
  marketplaceLoansFixture,
  pastProjectsFixture,
  portfolioFixture,
  publicLoanNotesFixture,
  primaryOrdersFixture,
  savedOpportunitiesFixture,
  secondaryActivityFixture,
  secondaryListingDetailsFixture,
  secondaryListingsFixture,
  smartInvestFixture
} from "./fixtures";
import { portalFixture } from "./fixtures";
import { markNotificationsRead } from "./notifications";
import { backgroundMutation } from "./dialog";

export const isFixturePreview =
  import.meta.env.VITE_PREVIEW === "true" || import.meta.env.MODE === "test";

if (import.meta.env.PROD && isFixturePreview) {
  throw new Error("Fixture preview data is disabled in production builds.");
}

const queryDefaults = {
  enabled: !isFixturePreview,
  retry: false,
  staleTime: 0
};

function previewQuery<T>(fixture: T, enabled = true) {
  return {
    ...queryDefaults,
    enabled: !isFixturePreview && enabled,
    // Preview fixtures are review-only placeholder data. Do not switch this to
    // initialData; live mode must fetch immediately and never cache dummy values.
    placeholderData: isFixturePreview ? fixture : undefined
  };
}

const depositInstructionsFixture: InvestorDepositInstructions = {
  as_of: `${portalFixture.today}T00:00:00Z`,
  instructions: portalFixture.depositInstructions.map((instruction) => ({
    currency: instruction.currency,
    account_holder_name: "Garanta Finanzgruppe AG",
    iban: instruction.iban,
    qr_iban: instruction.qrIban ?? "",
    bic: instruction.bic,
    bank_name: instruction.bank,
    collection_account_identifier: `${instruction.currency}-COLLECTION`,
    qr_bill_payload: instruction.qrBillPayload ?? "",
    payment_reference: instruction.reference,
    notes: "Use the exact payment reference so finance can reconcile the deposit.",
    is_configured: true
  })),
  reference_rule:
    "The payment reference is unique to the investor and currency and must be included unchanged in the bank transfer reference/description."
};

const documentsFixture: InvestorDocuments = {
  as_of: `${portalFixture.today}T00:00:00Z`,
  disclaimer:
    "Statements and annual tax-information files are informational only and are not tax advice.",
  documents: portalFixture.documents.map((document) => ({
    id: document.id,
    document_kind:
      document.type === "Statement"
        ? "account_statement"
        : document.type === "Tax"
          ? "annual_tax_information"
          : "acceptance_evidence",
    title: document.title,
    document_type: document.type,
    version: document.version,
    date: `${document.date}T00:00:00Z`,
    context_label: document.context,
    output_formats:
      document.type === "Statement" || document.type === "Tax"
        ? ["pdf", "csv", "zip"]
        : ["pdf", "csv"],
    generated_on_request: document.type === "Statement" || document.type === "Tax",
    content_hash:
      document.type === "Agreement" || document.type === "Risk"
        ? "preview-content-hash"
        : undefined,
    category: document.category,
    holding_id: document.holdingId,
    loan_title: document.loanTitle,
    period_start: document.periodStart,
    period_end: document.periodEnd
  }))
};

const notificationsFixture: InvestorNotifications = {
  notifications: portalFixture.notifications.map((notification) => ({
    id: notification.id,
    notification_source: "preview",
    topic: "email.preview",
    topic_label: notification.label,
    status: notification.status ?? "sent",
    title: notification.title,
    body: notification.body,
    created_at: notification.createdAt ?? `${portalFixture.today}T00:00:00Z`,
    sent_at: notification.createdAt ?? `${portalFixture.today}T00:00:00Z`,
    unread: notification.unread,
    navigation_target: notification.target ?? "none",
    navigation_target_id: notification.targetId ?? ""
  })),
  unread_count: portalFixture.notifications.filter((notification) => notification.unread).length
};

export function useDashboardData(enabled = true) {
  return useV1InvestorPortalDashboardRetrieve({
    query: previewQuery(dashboardFixture, enabled)
  });
}

export function useBalancesData(enabled = true) {
  return useV1InvestorPortalBalancesRetrieve({
    query: previewQuery(balancesFixture, enabled)
  });
}

export function useDepositInstructionsData(enabled = true) {
  return useV1InvestorPortalDepositInstructionsRetrieve({
    query: previewQuery(depositInstructionsFixture, enabled)
  });
}

export function useDocumentsData(enabled = true) {
  return useV1InvestorPortalDocumentsRetrieve({
    query: previewQuery(documentsFixture, enabled)
  });
}

// 18.3: reports kept as issued (one monthly statement in the review build).
const reportsFixture: InvestorReports = {
  reports: [
    {
      id: "f0d6b2a4-7f3c-4d2e-9a51-3b8e0c1d2e44",
      kind: "monthly_statement",
      title: "Account statement October 2026",
      currency: "",
      start_date: "2026-10-01",
      end_date: "2026-10-31",
      output_format: "pdf",
      filename: "participant_account_statement_2026-10-01_2026-10-31.pdf",
      issued_at: "2026-11-01T06:00:00Z",
      automatic: true
    }
  ]
};

export function useInvestorReportsData(enabled = true) {
  return useV1InvestorPortalReportsRetrieve({ query: previewQuery(reportsFixture, enabled) });
}

const reportSummaryFixture = (year: string): InvestorReportSummary => ({
  year: year === "all" ? null : Number(year),
  start_date: year === "all" ? "2000-01-01" : `${year}-01-01`,
  end_date: year === "all" ? portalFixture.today : `${year}-12-31`,
  currencies: [
    { currency: "EUR", invested_minor: 150_000, principal_repaid_minor: 0, interest_received_minor: 0 },
    { currency: "CHF", invested_minor: 1_000_000, principal_repaid_minor: 157_950, interest_received_minor: 60_000 }
  ]
});

export function useReportSummaryData(year: string, enabled = true) {
  return useV1InvestorPortalReportsSummaryRetrieve({ year }, { query: previewQuery(reportSummaryFixture(year), enabled) });
}

// Preview mode keeps "mark as read" per session in the query client, so lists opened later agree.
const previewNotificationReadsKey = ["preview", "notification-reads"] as const;
type PreviewNotificationReads = { all: boolean; ids: string[]; cleared?: boolean };
const clearedNotifications: InvestorNotifications = { notifications: [], unread_count: 0 };

/**
 * `refreshMs` (QA 2026-12-04): the header bell is always on the page, so it asks again at this
 * interval while the tab is visible. Without it a new notification showed only after the
 * window got the focus again or the page was loaded again.
 */
export function useNotificationsData(limit = 50, enabled = true, refreshMs = 60_000) {
  const queryClient = useQueryClient();
  const previewReads = isFixturePreview
    ? queryClient.getQueryData<PreviewNotificationReads>(previewNotificationReadsKey)
    : undefined;
  const fixture = previewReads?.cleared
    ? clearedNotifications
    : previewReads
      ? markNotificationsRead(notificationsFixture, previewReads.all ? "all" : previewReads.ids)
      : notificationsFixture;
  return useV1InvestorPortalNotificationsRetrieve(
    { limit },
    { query: { ...previewQuery(fixture, enabled), ...(refreshMs && !isFixturePreview ? { refetchInterval: refreshMs, refetchIntervalInBackground: false } : {}) } }
  );
}

/**
 * Mark-as-read actions for the header menu and the Notifications page. Both lists and the unread
 * counter update at once; live mode then refetches the server state, preview mode keeps it locally.
 */
export function useNotificationReadActions() {
  const queryClient = useQueryClient();
  // Background requests: an open dialog stays closable while they run (dialog.ts).
  const markOne = useV1InvestorPortalNotificationsReadCreate({ mutation: backgroundMutation });
  const markAll = useV1InvestorPortalNotificationsReadAllCreate({ mutation: backgroundMutation });
  const clear = useV1InvestorPortalNotificationsClearCreate({ mutation: backgroundMutation });
  const notificationsKey = getV1InvestorPortalNotificationsRetrieveQueryKey().slice(0, 1);
  const applyLocally = (ids: string[] | "all") => {
    queryClient.setQueriesData<InvestorNotifications>({ queryKey: notificationsKey }, (current) =>
      markNotificationsRead(current ?? notificationsFixture, ids)
    );
    if (isFixturePreview) {
      queryClient.setQueryDefaults(previewNotificationReadsKey, { gcTime: Infinity });
      queryClient.setQueryData<PreviewNotificationReads>(previewNotificationReadsKey, (current) => ({
        all: ids === "all" || Boolean(current?.all),
        ids: ids === "all" ? current?.ids ?? [] : [...(current?.ids ?? []), ...ids],
        cleared: current?.cleared
      }));
    }
  };
  // QA 2026-12-07: "Clear" empties every open list and the counter at once.
  const clearLocally = () => {
    queryClient.setQueriesData<InvestorNotifications>({ queryKey: notificationsKey }, () => clearedNotifications);
    if (isFixturePreview) {
      queryClient.setQueryDefaults(previewNotificationReadsKey, { gcTime: Infinity });
      queryClient.setQueryData<PreviewNotificationReads>(previewNotificationReadsKey, { all: true, ids: [], cleared: true });
    }
  };
  const sync = async (request: () => Promise<unknown>) => {
    if (isFixturePreview) return;
    try {
      await request();
    } finally {
      await queryClient.invalidateQueries({ queryKey: notificationsKey });
    }
  };
  return {
    markRead: (notificationId: string) => {
      applyLocally([notificationId]);
      return sync(() => markOne.mutateAsync({ notificationId }));
    },
    markAllRead: () => {
      applyLocally("all");
      return sync(() => markAll.mutateAsync());
    },
    clearAll: async () => {
      if (!isFixturePreview) {
        await clear.mutateAsync();
        await queryClient.cancelQueries({ queryKey: notificationsKey });
      }
      clearLocally();
      if (!isFixturePreview) await queryClient.invalidateQueries({ queryKey: notificationsKey });
    },
    pending: markOne.isPending || markAll.isPending || clear.isPending
  };
}

export function usePortfolioData(includeInactive = true, enabled = true) {
  return useV1InvestorPortalPortfolioRetrieve(
    { include_inactive: includeInactive },
    { query: previewQuery(portfolioFixture, enabled) }
  );
}

export function useLoanRiskNotesData(loanId: string, enabled = true) {
  return useV1ServicingLoanRiskNotesList(
    { loan_id: loanId, limit: 100 },
    {
      query: previewQuery(
        publicLoanNotesFixture.filter((note) => note.loan_id === loanId),
        enabled && Boolean(loanId)
      )
    }
  );
}

export function useActivityData(limit = 50, enabled = true) {
  return useV1InvestorPortalActivityRetrieve(
    { limit },
    { query: previewQuery(activityFixture, enabled) }
  );
}

export function usePrimaryOrdersData(limit = 50, enabled = true) {
  return useV1InvestorPortalPrimaryOrdersRetrieve(
    { limit },
    { query: previewQuery(primaryOrdersFixture, enabled) }
  );
}

export function useSecondaryActivityData(limit = 50, enabled = true) {
  return useV1InvestorPortalSecondaryMarketRetrieve(
    { limit },
    { query: previewQuery(secondaryActivityFixture, enabled) }
  );
}

// Preview switch for the review of the FX screens: currency exchange is off by default
// (owner decision 2026-10-16), as in production. Set localStorage "banxum.preview.fx" to
// "on" to see the FX page and navigation in the fixture preview.
export const previewFxStorageKey = "banxum.preview.fx";

function previewFeaturesFixture(): InvestorPortalFeatures {
  try {
    return { fx_enabled: window.localStorage.getItem(previewFxStorageKey) === "on" };
  } catch {
    return { fx_enabled: false };
  }
}

/** Platform switches the investor app reads before it shows a feature (anonymous-safe). */
export function useInvestorFeaturesData() {
  return useV1InvestorPortalFeaturesRetrieve({
    query: { ...previewQuery(previewFeaturesFixture()), staleTime: 60_000 }
  });
}

/**
 * Currency exchange (platform setting fx.enabled). `known` is false until the first answer;
 * FX stays hidden until then and when the answer cannot be loaded (fail closed).
 */
export function useFxFeature() {
  const query = useInvestorFeaturesData();
  return {
    enabled: query.data?.fx_enabled === true,
    known: query.data !== undefined || query.isError
  };
}

export function useFxData(limit = 50, enabled = true) {
  return useV1InvestorPortalFxRetrieve(
    { limit },
    { query: previewQuery(fxFixture, enabled) }
  );
}

/** Investor marketplace list: full preview data, for KYC-approved investors only. */
export function useMarketplaceLoansData(enabled = true) {
  return useV1MarketplacePrimaryOpportunitiesList({ limit: 250 }, {
    query: previewQuery(marketplaceLoansFixture, enabled)
  });
}

/** U33-DEC-18: the investor's saved opportunities, checked again by the server at each read. */
export function useSavedOpportunitiesData(enabled = true) {
  return useV1MarketplacePrimarySavedRetrieve({
    query: previewQuery(savedOpportunitiesFixture, enabled)
  });
}

/** U33-DEC-17: opportunities shown before they open; nothing can be invested in them yet. */
export function useComingSoonLoansData(enabled = true) {
  return useV1MarketplacePrimaryComingSoonList({
    query: previewQuery(comingSoonLoansFixture, enabled)
  });
}

export function useSmartInvestData(enabled = true) {
  return useV1InvestorSmartInvestRetrieve({
    query: previewQuery(smartInvestFixture, enabled)
  });
}

export function useLoanDetailData(loanId: string) {
  const fixture =
    loanDetailsFixture.find((loan) => loan.loan_id === loanId) ?? loanDetailsFixture[0];

  return useV1MarketplacePrimaryLoansRetrieve(loanId, {
    query: previewQuery(fixture)
  });
}

export function useSecondaryListingsData() {
  return useV1MarketplaceSecondaryListingsList(undefined, {
    query: previewQuery(secondaryListingsFixture)
  });
}

export function useSecondaryListingDetailData(listingId: string) {
  const fixture =
    secondaryListingDetailsFixture.find((listing) => listing.id === listingId) ??
    secondaryListingDetailsFixture[0];

  return useV1MarketplaceSecondaryListingsRetrieve(listingId, {
    query: previewQuery(fixture, Boolean(listingId))
  });
}

const publicOriginatorsFixture: PublicOriginator[] = [
  {
    id: "originator-alpine-credit",
    name: "Alpine Credit Partners AG",
    country: "CH",
    partner_since: "2025-09-15",
    founded_year: 2011,
    city: "Zug",
    sector: "Equipment financing for Swiss SMEs",
    claims_funded: 1,
    volume: [{ currency: "CHF", principal_minor: 16_000_000 }],
    late_claims: 0
  }
];

/** Loan originators with their funded claims (public originators API; U33 Loan originators page). */
export function usePublicOriginatorsData(enabled = true) {
  return useV1MarketplacePrimaryPublicOriginatorsList({
    query: previewQuery(publicOriginatorsFixture, enabled)
  });
}

/** Funded, repaying, repaid and defaulted loans for Past opportunities (public projects API). */
export function usePastProjectsData(enabled = true) {
  return useV1MarketplacePrimaryPublicProjectsList({ limit: 250 }, {
    query: previewQuery(pastProjectsFixture, enabled)
  });
}
