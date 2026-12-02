// IP of Webby-Soft SRL.
// Settings -> Declarations (18.10): the answer labels, shared by the Declarations tab and the
// self-declaration summary of Verification details (Personal details).
import type { Declaration } from "../../../../api/generated/banxumApi";
import { t as translate } from "../../../../i18n";

export const SOURCES: Array<[string, string]> = [
  ["salary", "Salary"],
  ["savings", "Savings"],
  ["sale_of_property", "Sale of property"],
  ["inheritance", "Inheritance"],
  ["business_income", "Business income"],
  ["dividends", "Dividends"],
  ["investment_income", "Investment income"],
  ["rent", "Rent"],
  ["other", "Other"]
];
// The sources inside a sentence ("Source of funds: salary and savings", design wording).
const SOURCE_PHRASES: Array<[string, string]> = [
  ["salary", "salary"],
  ["savings", "savings"],
  ["sale_of_property", "sale of property"],
  ["inheritance", "inheritance"],
  ["business_income", "business income"],
  ["dividends", "dividends"],
  ["investment_income", "investment income"],
  ["rent", "rent"],
  ["other", "other"]
];
export const BANDS: Array<[string, string]> = [
  ["under_10k", "Under 10,000"],
  ["10k_50k", "10,000 - 50,000"],
  ["50k_250k", "50,000 - 250,000"],
  ["over_250k", "Over 250,000"]
];
export const PEP: Array<[string, string]> = [
  ["no", "No"],
  ["yes", "Yes"],
  ["not_sure", "Not sure"]
];

export function label(options: Array<[string, string]>, value: string) {
  return options.find(([key]) => key === value)?.[1] ?? value;
}

/** The self-declaration in a few lines (Verification details, design: the declaration items). */
export function declarationSummary(declaration: Pick<Declaration, "beneficial_owner_is_self" | "beneficial_owner_name" | "pep_status" | "pep_person" | "pep_relation" | "sources_of_funds" | "yearly_volume_band">) {
  const lines: string[] = [];
  lines.push(declaration.beneficial_owner_is_self
    ? translate("You are the beneficial owner of the funds")
    : translate("Beneficial owner of the funds: {name}", { name: declaration.beneficial_owner_name }));
  if (declaration.pep_status === "no") lines.push(translate("No political exposure declared"));
  else if (declaration.pep_status === "yes") {
    lines.push(declaration.pep_person && declaration.pep_relation
      ? translate("Political exposure declared for {person} ({relation})", { person: declaration.pep_person, relation: declaration.pep_relation })
      : translate("Political exposure declared"));
  } else if (declaration.pep_status) lines.push(translate("Political exposure uncertain"));
  if (declaration.sources_of_funds.length > 0) {
    const sources = declaration.sources_of_funds.map((key) => translate(label(SOURCE_PHRASES, key)));
    const list = sources.length === 1 ? sources[0] : translate("{items} and {last}", { items: sources.slice(0, -1).join(", "), last: sources[sources.length - 1] });
    lines.push(translate("Source of funds: {sources}", { sources: list }));
  }
  if (declaration.yearly_volume_band) {
    lines.push(translate("Expected yearly volume: {band}", { band: translate(label(BANDS, declaration.yearly_volume_band)) }));
  }
  return lines;
}
