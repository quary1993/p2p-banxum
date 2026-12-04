// IP of Webby-Soft SRL.
import { beforeEach, describe, expect, it } from "vitest";

import { clearOpportunityView, emptyCustom, emptyFilters, parseOpportunityView, readOpportunityView, writeOpportunityView, type OpportunityView } from "./opportunityView";

const VIEW: OpportunityView = {
  filters: { ...emptyFilters, q: "fleet", currency: "CHF", minRate: 7.5, security: ["real_estate"], country: "CH" },
  sort: "rate",
  custom: { ...emptyCustom, minRate: "7,5" },
  matchesOnly: true
};

describe("opportunity view (QA 2026-12-04)", () => {
  beforeEach(() => window.sessionStorage.clear());

  it("comes back as it was written, for the visit", () => {
    expect(readOpportunityView("first")).toBeNull();
    writeOpportunityView(VIEW, "first");
    expect(readOpportunityView("first")).toEqual(VIEW);
    expect(readOpportunityView("second")).toBeNull();
    expect(readOpportunityView()).toBeNull();
    clearOpportunityView();
    expect(readOpportunityView("first")).toBeNull();
  });

  it("drops what is not a valid filter value", () => {
    expect(parseOpportunityView("not json", "first")).toBeNull();
    expect(parseOpportunityView(JSON.stringify({ viewer: "first", filters: { q: 5, minRate: -1, security: "x", maxLtv: "70" }, sort: "random", custom: { minRate: 7 }, matchesOnly: "yes" }), "first")).toEqual({
      filters: emptyFilters,
      sort: "closing",
      custom: emptyCustom,
      matchesOnly: false
    });
  });
});
