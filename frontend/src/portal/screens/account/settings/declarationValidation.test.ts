// IP of Webby-Soft SRL.
import { describe, expect, it } from "vitest";

import { declarationErrors, fieldOfServerMessage, firstDeclarationError, type DeclarationAnswers } from "./declarationValidation";

const EMPTY: DeclarationAnswers = {
  subject_type: "person",
  beneficial_owner_is_self: true,
  beneficial_owner_name: "",
  sources_of_funds: [],
  savings_origin: "",
  source_other_text: "",
  pep_status: "",
  pep_person: "",
  pep_relation: "",
  pep_function: "",
  pep_country: "",
  yearly_volume_band: "",
  tax_residence_country: "",
  company_name: "",
  representative_name: "",
  representative_authority: "",
  controlling_persons: ""
};

describe("declarationErrors", () => {
  it("names each missing answer of an empty form (QA S39)", () => {
    expect(declarationErrors(EMPTY)).toEqual({
      sources_of_funds: "Choose at least one source of funds.",
      pep_status: "Answer the question about politically exposed persons.",
      yearly_volume_band: "Choose your expected yearly investment volume.",
      tax_residence_country: "Choose your country of tax residence."
    });
    expect(firstDeclarationError(declarationErrors(EMPTY))).toBe("sources_of_funds");
  });

  it("asks for the follow-up answers of the choices that need them", () => {
    const errors = declarationErrors({
      ...EMPTY,
      beneficial_owner_is_self: false,
      sources_of_funds: ["savings", "other"],
      savings_origin: "  ",
      pep_status: "yes",
      pep_person: "A. Example",
      yearly_volume_band: "under_10k",
      tax_residence_country: "CH"
    });
    expect(errors).toEqual({
      beneficial_owner_name: "Enter the name of the beneficial owner of the funds.",
      savings_origin: "Say where your savings come from.",
      source_other_text: "Explain the other source of funds.",
      pep_relation: "Enter the relation of this person to you.",
      pep_function: "Enter the function of this person.",
      pep_country: "Enter the country of this function."
    });
  });

  it("asks a company for its details and accepts a complete form", () => {
    expect(Object.keys(declarationErrors({ ...EMPTY, subject_type: "company" }))).toEqual(
      expect.arrayContaining(["company_name", "representative_name", "representative_authority", "controlling_persons"])
    );
    expect(declarationErrors({ ...EMPTY, sources_of_funds: ["salary"], pep_status: "no", yearly_volume_band: "under_10k", tax_residence_country: "XX" })).toEqual({});
  });
});

describe("fieldOfServerMessage", () => {
  it("puts a server refusal at its question", () => {
    expect(fieldOfServerMessage("Say where your savings come from.", EMPTY)).toBe("savings_origin");
    expect(
      fieldOfServerMessage("For a politically exposed person, enter the person, the relation, the function and the country.", { ...EMPTY, pep_person: "A. Example" })
    ).toBe("pep_relation");
    expect(fieldOfServerMessage("Request failed.", EMPTY)).toBeNull();
  });
});
