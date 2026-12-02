// IP of Webby-Soft SRL.
/*
 * Helpers of the Projects, Project and Statistics pages (design: pages_home.js FILTERS,
 * projectsList, simulate, calcResult; core.js expectedInterest). Pure functions and the
 * remembered filter choice; the components live in Projects.tsx, Project.tsx and Statistics.tsx.
 */
import { humanizeEnum } from "../../investorPortal/format";
import type { PublicProject } from "../data";
import { dateKey, plan, round2, siteToday, type PlanRepayment, type PlanTerms } from "../format";
import type { ProjectView } from "../projects";

// ---------------------------------------------------------------------------------------------
// Filters of the projects list (design FILTERS). Coming soon counts the projects that projectView
// marks isSoon: public_status "coming_soon" (U33-DEC-17), or a preview project not published yet.

export type FilterStatus = "open" | "soon" | "funded" | "all";
export type FilterCurrency = "all" | "CHF" | "EUR";
export type ProjectFilters = { status: FilterStatus; currency: FilterCurrency };

export const PROJECT_FILTERS: { id: FilterStatus; label: string; test: (view: ProjectView) => boolean }[] = [
  { id: "open", label: "Open", test: (view) => view.isOpen },
  { id: "soon", label: "Coming soon", test: (view) => view.isSoon },
  { id: "funded", label: "Funded", test: (view) => !view.isOpen && !view.isSoon },
  { id: "all", label: "All", test: () => true }
];

export const CURRENCY_OPTIONS: [FilterCurrency, string][] = [
  ["all", "All currencies"],
  ["CHF", "CHF · Switzerland"],
  ["EUR", "EUR · EU"]
];

export const DEFAULT_FILTERS: ProjectFilters = { status: "open", currency: "all" };

function isFilterStatus(value: unknown): value is FilterStatus {
  return PROJECT_FILTERS.some((filter) => filter.id === value);
}

function isFilterCurrency(value: unknown): value is FilterCurrency {
  return CURRENCY_OPTIONS.some(([id]) => id === value);
}

/** The projects of a filter, open first, then the newest published (design projectsList). */
export function filterProjects(views: ProjectView[], filters: ProjectFilters) {
  const filter = PROJECT_FILTERS.find((item) => item.id === filters.status) ?? PROJECT_FILTERS[0];
  const key = (view: ProjectView) => view.p.published_at ?? view.p.funded_at ?? "";
  return views
    .filter(filter.test)
    .filter((view) => filters.currency === "all" || view.p.currency === filters.currency)
    .sort((a, b) => (a.isOpen === b.isOpen ? key(b).localeCompare(key(a)) : a.isOpen ? -1 : 1));
}

export function hasFilterQuery(query: URLSearchParams) {
  return query.has("status") || query.has("currency");
}

/** "?status=funded&currency=EUR" applied to the current filters (unknown values are ignored). */
export function filtersFromQuery(query: URLSearchParams, current: ProjectFilters): ProjectFilters {
  const status = query.get("status");
  const currency = query.get("currency");
  return {
    status: isFilterStatus(status) ? status : current.status,
    currency: isFilterCurrency(currency) ? currency : current.currency
  };
}

// The choice is kept for the browser tab, like the design keeps it in its state: coming back
// from a project page shows the same list.
const FILTERS_KEY = "bxm-site-project-filters";

export function readProjectFilters(): ProjectFilters {
  try {
    const stored = JSON.parse(window.sessionStorage.getItem(FILTERS_KEY) ?? "null") as Partial<ProjectFilters> | null;
    return {
      status: isFilterStatus(stored?.status) ? stored.status : DEFAULT_FILTERS.status,
      currency: isFilterCurrency(stored?.currency) ? stored.currency : DEFAULT_FILTERS.currency
    };
  } catch {
    return DEFAULT_FILTERS;
  }
}

export function saveProjectFilters(filters: ProjectFilters) {
  try {
    window.sessionStorage.setItem(FILTERS_KEY, JSON.stringify(filters));
  } catch {
    // Storage blocked: the choice lasts until the page is left.
  }
}

// ---------------------------------------------------------------------------------------------
// Interest calculators (display only, major units like the design): the loans' own schedule
// (format.ts plan: daily interest, actual/365), every payment on time.

/**
 * The plan() repayment of a RepaymentType, the engine's grouping (interest_engine.py
 * REPAYMENT_TYPE_KINDS): equal total installments (annuity), interest every period with the
 * principal at the end (interest-only), one payment at maturity (bullet). A custom schedule is
 * estimated as equal installments; its imported rows are on the platform's project page.
 */
export function planRepaymentOf(repaymentType: string): PlanRepayment {
  switch (repaymentType) {
    case "bullet_periodic_interest":
    case "interest_only_then_bullet":
      return "interest-only";
    case "full_at_maturity":
      return "bullet";
    default:
      return "annuity";
  }
}

const FREQUENCY_MONTHS: Record<string, number> = { monthly: 1, quarterly: 3, half_yearly: 6, annual: 12 };

/** Months between two due dates of a project (monthly when the API does not say). */
export function frequencyMonthsOf(p: Pick<PublicProject, "payment_frequency">) {
  return FREQUENCY_MONTHS[p.payment_frequency ?? "monthly"] ?? 1;
}

/** The plan() terms of a public project. */
export function planTermsOf(p: Pick<PublicProject, "interest_rate_bps" | "term_months" | "repayment_type" | "payment_frequency" | "interest_only_months">): PlanTerms {
  const frequencyMonths = frequencyMonthsOf(p);
  return {
    rate: p.interest_rate_bps / 100,
    term: p.term_months,
    repayment: planRepaymentOf(p.repayment_type),
    frequencyMonths,
    interestOnlyPeriods: p.repayment_type === "interest_only_then_amortizing" ? Math.floor((p.interest_only_months ?? 0) / frequencyMonths) : 0
  };
}

/**
 * Interest of a new investment from the end of the funding period, if every payment is on time
 * (design core.js expectedInterest). Amount in major units.
 */
export function expectedInterest(p: PublicProject, amount: number, today = siteToday()) {
  const start = dateKey(p.funding_deadline) || today;
  return round2(plan(planTermsOf(p), amount, start).reduce((sum, row) => sum + row.interest, 0));
}

// ---------------------------------------------------------------------------------------------
// Project page labels for the API's values (the backend's choice labels).

// U33-DEC-21 (2026-12-02): the investor design's names for the seven security types of new loans;
// older types keep their own names.
const COLLATERAL_LABELS: Record<string, string> = {
  real_estate: "Property mortgage",
  equipment: "Equipment pledge",
  vehicle: "Vehicle mortgage",
  receivables: "Rights to payments",
  share_pledge: "Company share pledge",
  personal_guarantee: "Personal guarantee",
  corporate_guarantee: "Company guarantee",
  invoices: "Invoices",
  inventory: "Inventory pledge",
  securities_pledge: "Securities pledge",
  cash_collateral: "Cash collateral",
  asset_backed: "Asset-backed",
  mixed_collateral: "Mixed collateral",
  unsecured_exception: "No collateral",
  other: "Other security"
};

const PURPOSE_LABELS: Record<string, string> = {
  working_capital: "Working capital",
  liquidity: "Liquidity",
  refinancing: "Refinancing",
  debt_consolidation: "Debt consolidation",
  acquisition: "Acquisition",
  bridge_financing: "Bridge financing",
  project_finance: "Project finance",
  corporate_project_finance: "Corporate project finance",
  capex: "Capex / business expansion",
  development: "Development",
  inventory_trade_finance: "Inventory or trade finance",
  other: "Other"
};

export function collateralLabel(collateralType: string) {
  return COLLATERAL_LABELS[collateralType] ?? humanizeEnum(collateralType);
}

/** The security line: the project's own text, else the collateral type. */
export function securityText(p: Pick<PublicProject, "collateral_description" | "collateral_type">) {
  return p.collateral_description.trim() || collateralLabel(p.collateral_type);
}

/** "Use of the money": one item per line of the description, else the purpose's label. */
export function purposeItems(p: Pick<PublicProject, "purpose_description" | "purpose">) {
  const lines = p.purpose_description
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (lines.length) return lines;
  return [PURPOSE_LABELS[p.purpose] ?? humanizeEnum(p.purpose)].filter(Boolean);
}

/** 6200 -> "62%"; null -> "Not applicable" (design: p.ltv ? p.ltv + "%" : ...). */
export function ltvText(ltvBps: number | null) {
  return ltvBps ? `${ltvBps / 100}%` : "Not applicable";
}
