// IP of Webby-Soft SRL.
// Declarations form (QA 2026-12-04): the checks that the server makes on a declaration
// (backend platform_core/domain/declarations.py), made in the form before the request. Each
// message shows at its own question, in the words of the server rule, and not as the raw text
// of the request serializer above the Save button.

export type DeclarationAnswers = {
  subject_type: "person" | "company";
  beneficial_owner_is_self: boolean;
  beneficial_owner_name: string;
  sources_of_funds: string[];
  savings_origin: string;
  source_other_text: string;
  pep_status: string;
  pep_person: string;
  pep_relation: string;
  pep_function: string;
  pep_country: string;
  yearly_volume_band: string;
  tax_residence_country: string;
  company_name: string;
  representative_name: string;
  representative_authority: string;
  controlling_persons: string;
};

export type DeclarationField = Exclude<keyof DeclarationAnswers, "subject_type" | "beneficial_owner_is_self">;
export type DeclarationErrors = Partial<Record<DeclarationField, string>>;

/** The fields in the order of the form (the first one with an error gets the focus). */
export const DECLARATION_FIELD_ORDER: readonly DeclarationField[] = [
  "company_name",
  "representative_name",
  "representative_authority",
  "controlling_persons",
  "beneficial_owner_name",
  "sources_of_funds",
  "savings_origin",
  "source_other_text",
  "pep_status",
  "pep_person",
  "pep_relation",
  "pep_function",
  "pep_country",
  "yearly_volume_band",
  "tax_residence_country"
];

// English texts (the keys of t()); the first group is word for word the server's text.
const REQUIRED: Record<DeclarationField, string> = {
  company_name: "Enter the company name.",
  representative_name: "Enter the representative.",
  representative_authority: "Enter the representative's authority.",
  controlling_persons: "Enter the controlling persons.",
  beneficial_owner_name: "Enter the name of the beneficial owner of the funds.",
  sources_of_funds: "Choose at least one source of funds.",
  savings_origin: "Say where your savings come from.",
  source_other_text: "Explain the other source of funds.",
  pep_status: "Answer the question about politically exposed persons.",
  pep_person: "Enter the politically exposed person.",
  pep_relation: "Enter the relation of this person to you.",
  pep_function: "Enter the function of this person.",
  pep_country: "Enter the country of this function.",
  yearly_volume_band: "Choose your expected yearly investment volume.",
  tax_residence_country: "Choose your country of tax residence."
};

/** The server has one text for the four PEP details; it belongs to the first empty one. */
const SERVER_PEP_DETAILS = "For a politically exposed person, enter the person, the relation, the function and the country.";

const empty = (value: string) => !value.trim();

/** The answers that are missing: one message for each field that the server would refuse. */
export function declarationErrors(form: DeclarationAnswers): DeclarationErrors {
  const errors: DeclarationErrors = {};
  const need = (field: DeclarationField, missing: boolean) => {
    if (missing) errors[field] = REQUIRED[field];
  };
  if (form.subject_type === "company") {
    need("company_name", empty(form.company_name));
    need("representative_name", empty(form.representative_name));
    need("representative_authority", empty(form.representative_authority));
    need("controlling_persons", empty(form.controlling_persons));
  }
  need("beneficial_owner_name", !form.beneficial_owner_is_self && empty(form.beneficial_owner_name));
  need("sources_of_funds", form.sources_of_funds.length === 0);
  need("savings_origin", form.sources_of_funds.includes("savings") && empty(form.savings_origin));
  need("source_other_text", form.sources_of_funds.includes("other") && empty(form.source_other_text));
  need("pep_status", empty(form.pep_status));
  if (form.pep_status === "yes") {
    need("pep_person", empty(form.pep_person));
    need("pep_relation", empty(form.pep_relation));
    need("pep_function", empty(form.pep_function));
    need("pep_country", empty(form.pep_country));
  }
  need("yearly_volume_band", empty(form.yearly_volume_band));
  need("tax_residence_country", empty(form.tax_residence_country));
  return errors;
}

export function firstDeclarationError(errors: DeclarationErrors): DeclarationField | null {
  return DECLARATION_FIELD_ORDER.find((field) => errors[field]) ?? null;
}

/**
 * The field of a refusal that came from the server (a rule that the form did not catch, for
 * example after a rule change): its text is one of the server texts. Null for any other error.
 */
export function fieldOfServerMessage(message: string, form: DeclarationAnswers): DeclarationField | null {
  const text = message.trim();
  if (text === SERVER_PEP_DETAILS) {
    return (["pep_person", "pep_relation", "pep_function", "pep_country"] as const).find((field) => empty(form[field])) ?? "pep_person";
  }
  return DECLARATION_FIELD_ORDER.find((field) => REQUIRED[field] === text) ?? null;
}
