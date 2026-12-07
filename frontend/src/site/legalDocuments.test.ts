// IP of Webby-Soft SRL.
// Legal pages (2026-12-07): the sections of a published template body.
import { expect, test } from "vitest";

import { legalDocumentSections, resolveLegalBody } from "./legalDocuments";

test("a document numbered by its own clauses keeps the clause numbers around unnumbered parts (Investor GTC)", () => {
  const body = [
    "THIS AGREEMENT is entered into between the parties.",
    "# 10. Scope of acquired rights",
    "10.1 Text.",
    "# Common Loan Administration Terms",
    "# 11. General servicing mandate",
    "11.1 Text.",
    "# Electronic acceptance and contract formation",
    "## Investor declaration",
    "The Investor confirms."
  ].join("\n\n");
  const { intro, sections } = legalDocumentSections(body);
  expect(intro).toEqual([{ type: "p", text: "THIS AGREEMENT is entered into between the parties." }]);
  expect(sections.map((section) => [section.number, section.heading])).toEqual([
    ["10", "Scope of acquired rights"],
    ["", "Common Loan Administration Terms"],
    ["11", "General servicing mandate"],
    ["", "Electronic acceptance and contract formation"]
  ]);
  expect(sections[3].blocks[0]).toEqual({ type: "h3", text: "Investor declaration" });
});

test("a document numbered in order keeps the page numbering", () => {
  const { sections } = legalDocumentSections("# 1. Operator\n\nText.\n\n# 2. Use\n\nText.");
  expect(sections.map((section) => [section.number, section.heading])).toEqual([
    [undefined, "Operator"],
    [undefined, "Use"]
  ]);
});

test("the party and formation fields of the GTC are completed in the investor's own copy", () => {
  expect(resolveLegalBody("| Name | {{investor.full_name}} |\n| Time | {{ formation.effective_at }} |")).toBe(
    "| Name | [completed in your individual copy] |\n| Time | [completed in your individual copy] |"
  );
});
