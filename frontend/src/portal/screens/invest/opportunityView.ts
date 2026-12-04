// IP of Webby-Soft SRL.
// Investment opportunities (QA 2026-12-04): the filters, the search text and the sort order stay
// for the visit. The investor opens a loan and comes back ("Back to opportunities") to the same
// list. The state is kept in the session storage of the tab: it ends with the tab, and a new
// visit starts with no filter. Storage can be blocked (private mode); the list then starts empty.

export type Sort = "closing" | "newest" | "rate" | "term" | "funded";
export type Filters = { q: string; currency: string; minRate: number | null; maxTerm: number | null; security: string[]; maxLtv: number | null; country: string; repayment: string[]; originator: string };
export type NumberFilter = "minRate" | "maxTerm" | "maxLtv";
export type CustomNumbers = Record<NumberFilter, string | null>;
export type OpportunityView = { filters: Filters; sort: Sort; custom: CustomNumbers; matchesOnly: boolean };

export const emptyFilters: Filters = { q: "", currency: "", minRate: null, maxTerm: null, security: [], maxLtv: null, country: "", repayment: [], originator: "" };
export const emptyCustom: CustomNumbers = { minRate: null, maxTerm: null, maxLtv: null };

const VIEW_KEY = "banxum:marketplace-view:v1";
const SORTS: readonly Sort[] = ["closing", "newest", "rate", "term", "funded"];

const text = (value: unknown) => (typeof value === "string" ? value.slice(0, 200) : "");
const amount = (value: unknown) => (typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null);
const list = (value: unknown) => (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string").slice(0, 50) : []);
const typed = (value: unknown) => (typeof value === "string" ? value.slice(0, 20) : null);

/** The stored view, with every field checked (the storage is text that anything could have written). */
export function parseOpportunityView(stored: string | null, viewer: string): OpportunityView | null {
  if (!stored) return null;
  try {
    const raw = JSON.parse(stored) as { viewer?: unknown; filters?: Record<string, unknown>; sort?: unknown; custom?: Record<string, unknown>; matchesOnly?: unknown };
    if (raw?.viewer !== viewer) return null;
    const filters = raw.filters ?? {};
    const custom = raw.custom ?? {};
    return {
      filters: {
        q: text(filters.q),
        currency: text(filters.currency),
        minRate: amount(filters.minRate),
        maxTerm: amount(filters.maxTerm),
        security: list(filters.security),
        maxLtv: amount(filters.maxLtv),
        country: text(filters.country),
        repayment: list(filters.repayment),
        originator: text(filters.originator)
      },
      sort: SORTS.includes(raw.sort as Sort) ? (raw.sort as Sort) : "closing",
      custom: { minRate: typed(custom.minRate), maxTerm: typed(custom.maxTerm), maxLtv: typed(custom.maxLtv) },
      matchesOnly: raw.matchesOnly === true
    };
  } catch {
    return null;
  }
}

export function readOpportunityView(viewer?: string): OpportunityView | null {
  if (!viewer) return null;
  try {
    return parseOpportunityView(window.sessionStorage.getItem(VIEW_KEY), viewer);
  } catch {
    return null;
  }
}

export function writeOpportunityView(view: OpportunityView, viewer?: string) {
  if (!viewer) return;
  try {
    window.sessionStorage.setItem(VIEW_KEY, JSON.stringify({ ...view, viewer }));
  } catch {
    // Kept for this screen only.
  }
}

export function clearOpportunityView() {
  try {
    window.sessionStorage.removeItem(VIEW_KEY);
  } catch {
    // Storage can be disabled.
  }
}
