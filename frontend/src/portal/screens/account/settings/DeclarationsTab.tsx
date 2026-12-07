// IP of Webby-Soft SRL.
// Profile & Settings -> Declarations (18.10, Q12, U33-DEC-27): the investor's declarations
// (beneficial owner, sources of funds, PEP, expected yearly volume; company version), the review
// state and the re-verification date. Each submission is a new version; some answers open a
// compliance review, which pauses new investments until it is closed (not a refusal).
// Layout (no design screen exists): the U33 settings panel with a summary list, and a form with
// numbered questions, choice cards and field grids (dc-* styles in u33-overrides.css).
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { ApiClientError } from "../../../../api/client/httpClient";
import {
  getV1KycDeclarationsRetrieveQueryKey,
  useV1KycDeclarationsCreate,
  useV1KycDeclarationsRetrieve,
  type Declaration,
  type DeclarationSubmit,
  type InvestorComplianceStatus
} from "../../../../api/generated/banxumApi";
import { useT } from "../../../../i18n";
import { isFixturePreview } from "../../../../investorPortal/data";
import { formatDate } from "../../../../investorPortal/format";
import { NiIcon } from "../../../components";
import { Notice, PsPanel } from "../parts/ui";
import { BANDS, PEP, SOURCES, TAX_RESIDENCES, label } from "./declarationLabels";
import { declarationErrors, fieldOfServerMessage, firstDeclarationError, type DeclarationErrors, type DeclarationField } from "./declarationValidation";
import type { AccountData } from "./useAccountData";

type FormState = {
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

function initialForm(declaration?: Declaration | null, subject?: "person" | "company"): FormState {
  const company = (declaration?.company_details ?? {}) as Record<string, string>;
  return {
    // Audit S7-1: the subject follows the account type (sent by the server), not a choice.
    subject_type: subject ?? (declaration?.subject_type === "company" ? "company" : "person"),
    beneficial_owner_is_self: declaration ? declaration.beneficial_owner_is_self : true,
    beneficial_owner_name: declaration?.beneficial_owner_name ?? "",
    sources_of_funds: declaration?.sources_of_funds ?? [],
    savings_origin: declaration?.savings_origin ?? "",
    source_other_text: declaration?.source_other_text ?? "",
    pep_status: declaration?.pep_status ?? "",
    pep_person: declaration?.pep_person ?? "",
    pep_relation: declaration?.pep_relation ?? "",
    pep_function: declaration?.pep_function ?? "",
    pep_country: declaration?.pep_country ?? "",
    yearly_volume_band: declaration?.yearly_volume_band ?? "",
    tax_residence_country: declaration?.tax_residence_country ?? "",
    company_name: company.company_name ?? "",
    representative_name: company.representative_name ?? "",
    representative_authority: company.representative_authority ?? "",
    controlling_persons: company.controlling_persons ?? ""
  };
}

/** The preview has no compliance data: an investor without declarations (the form first). */
const PREVIEW_STATUS = {
  declaration: null,
  declaration_subject: "person",
  review_open: false,
  review_status: null,
  review_message: "",
  reverification_due_date: null,
  investment_block: null,
  investment_block_message: ""
} as unknown as InvestorComplianceStatus;

/** The message of one field or question that has no valid answer (QA 2026-12-04). */
function FieldError({ id, children }: { id: string; children?: string }) {
  return children ? (
    <p className="dc-field-error" id={id} role="alert">
      {children}
    </p>
  ) : null;
}

/** One question of the form: its number, the question and the answers. */
function Question({ number, title, hint, error, field, children }: { number: number; title: string; hint?: string; error?: string; field?: DeclarationField; children: ReactNode }) {
  const errorId = useId();
  return (
    <fieldset aria-describedby={error ? errorId : undefined} aria-invalid={error ? true : undefined} className={`dc-question${error ? " has-error" : ""}`} data-dc-field={field}>
      <legend>
        <span aria-hidden="true" className="dc-number">{number}</span>
        <span className="dc-question-title">{title}</span>
      </legend>
      {hint ? <p className="dc-hint">{hint}</p> : null}
      <div className="dc-answer">
        {children}
        <FieldError id={errorId}>{error}</FieldError>
      </div>
    </fieldset>
  );
}

function Choice({ type, name, checked, onChange, children }: { type: "radio" | "checkbox"; name?: string; checked: boolean; onChange: () => void; children: ReactNode }) {
  return (
    <label className="dc-choice">
      <input checked={checked} name={name} onChange={onChange} type={type} />
      <span>{children}</span>
    </label>
  );
}

function TextField({ label: text, value, onChange, error, field }: { label: string; value: string; onChange: (value: string) => void; error?: string; field?: DeclarationField }) {
  const id = useId();
  const errorId = useId();
  return (
    <div className="dc-field" data-dc-field={field}>
      <label htmlFor={id}>{text}</label>
      <input
        aria-describedby={error ? errorId : undefined}
        aria-invalid={error ? true : undefined}
        className={`form-control${error ? " is-invalid" : ""}`}
        id={id}
        onChange={(event) => onChange(event.target.value)}
        value={value}
      />
      <FieldError id={errorId}>{error}</FieldError>
    </div>
  );
}

export function DeclarationsTab({ account }: { account: AccountData }) {
  const t = useT();
  const queryClient = useQueryClient();
  const formId = useId();
  const volumeId = useId();
  const volumeErrorId = useId();
  const taxResidenceId = useId();
  const taxResidenceErrorId = useId();
  const status = useV1KycDeclarationsRetrieve({ query: { enabled: !isFixturePreview && !account.readonly } });
  const mutation = useV1KycDeclarationsCreate();
  // Preview: the saved answers stay in this screen only.
  const [previewSaved, setPreviewSaved] = useState<Declaration | null>(null);
  const statusData: InvestorComplianceStatus | undefined = isFixturePreview ? { ...PREVIEW_STATUS, declaration: previewSaved } : status.data;
  const current = statusData?.declaration ?? null;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Partial<FormState>>({});
  const form = { ...initialForm(current, statusData?.declaration_subject), ...draft };
  const [error, setError] = useState("");
  // QA 2026-12-04: each missing answer shows its message at its own question.
  const [fieldErrors, setFieldErrors] = useState<DeclarationErrors>({});
  const [saved, setSaved] = useState(false);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setEditing(true);
    setDraft((previous) => ({ ...previous, [key]: value }));
    // An answer was given: its message goes (a choice also clears its follow-up fields).
    setFieldErrors((previous) => {
      const cleared: DeclarationField[] =
        key === "sources_of_funds"
          ? ["sources_of_funds", "savings_origin", "source_other_text"]
          : key === "pep_status"
            ? ["pep_status", "pep_person", "pep_relation", "pep_function", "pep_country"]
            : key === "beneficial_owner_is_self"
              ? ["beneficial_owner_name"]
              : [key as DeclarationField];
      if (!cleared.some((name) => previous[name])) return previous;
      const rest = { ...previous };
      for (const name of cleared) delete rest[name];
      return rest;
    });
  };
  /** Shows the messages and brings the first question with one into view. */
  const showFieldErrors = (errors: DeclarationErrors) => {
    setFieldErrors(errors);
    const first = firstDeclarationError(errors);
    if (!first) return;
    window.requestAnimationFrame(() => {
      const target = document.getElementById(formId)?.querySelector<HTMLElement>(`[data-dc-field="${first}"]`);
      target?.scrollIntoView?.({ block: "center", behavior: "smooth" });
      target?.querySelector<HTMLElement>("input, select")?.focus({ preventScroll: true });
    });
  };
  const toggleSource = (key: string) =>
    set("sources_of_funds", form.sources_of_funds.includes(key) ? form.sources_of_funds.filter((item) => item !== key) : [...form.sources_of_funds, key]);

  const payload = (): DeclarationSubmit => ({
    subject_type: form.subject_type,
    beneficial_owner_is_self: form.beneficial_owner_is_self,
    beneficial_owner_name: form.beneficial_owner_name,
    sources_of_funds: form.sources_of_funds as never,
    savings_origin: form.savings_origin,
    source_other_text: form.source_other_text,
    pep_status: form.pep_status as never,
    pep_person: form.pep_person,
    pep_relation: form.pep_relation,
    pep_function: form.pep_function,
    pep_country: form.pep_country,
    yearly_volume_band: form.yearly_volume_band as never,
    tax_residence_country: form.tax_residence_country,
    company_details:
      form.subject_type === "company"
        ? {
            company_name: form.company_name,
            representative_name: form.representative_name,
            representative_authority: form.representative_authority,
            controlling_persons: form.controlling_persons
          }
        : ({} as Record<string, string>)
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setSaved(false);
    const missing = declarationErrors(form);
    if (firstDeclarationError(missing)) {
      showFieldErrors(missing);
      return;
    }
    setFieldErrors({});
    if (isFixturePreview) {
      setPreviewSaved({ ...payload(), id: "preview", version: (current?.version ?? 0) + 1, review_triggers: [], submitted_at: new Date().toISOString() } as unknown as Declaration);
      setDraft({});
      setEditing(false);
      setSaved(true);
      return;
    }
    if (!status.data || status.isError || mutation.isPending) return;
    mutation.mutate(
      { data: payload() },
      {
        onSuccess: (response) => {
          queryClient.setQueryData(getV1KycDeclarationsRetrieveQueryKey(), response);
          setDraft({});
          setEditing(false);
          setSaved(true);
        },
        onError: (mutationError) => {
          const message = mutationError instanceof Error ? mutationError.message : "";
          // A server rule that the form did not catch shows at its question too.
          const field = fieldOfServerMessage(message, form);
          if (field) showFieldErrors({ [field]: message });
          else setError(message || t("Request failed. Retry once the connection is restored."));
        }
      }
    );
  };

  if (account.readonly) {
    return <Notice title={t("Declarations")}>{t("Your declarations are shown with live data only.")}</Notice>;
  }
  if (!isFixturePreview && status.isLoading) return <p className="bxm-muted">{t("Loading...")}</p>;
  // Audit S7-7: without the status the form would guess the account type and the state.
  const loadError = (
    <Notice title={t("Could not load your declarations")} tone="danger">
      <p className="mb-2">{t("Please try again in a moment. New investments stay paused until your declarations are loaded.")}</p>
      <button className="btn btn-outline-primary" onClick={() => void status.refetch()} type="button">
        {t("Try again")}
      </button>
    </Notice>
  );
  if (!isFixturePreview && (!status.data || (status.error instanceof ApiClientError && [401, 403].includes(status.error.status)))) return loadError;
  const data = statusData as InvestorComplianceStatus;
  const showForm = editing || !current;
  const company = form.subject_type === "company";
  const savedCompany = (current?.company_details ?? {}) as Record<string, string>;
  // Questions are numbered in the order they show (the company details come first).
  let number = 0;
  const next = () => (number += 1);
  const fieldError = (field: DeclarationField) => (fieldErrors[field] ? t(fieldErrors[field]) : undefined);

  return (
    <div className="dc-page">
      {status.isError && !isFixturePreview ? loadError : null}
      {data.review_open ? (
        <Notice title={t("Compliance review in progress")} tone="warning">
          {data.review_message || t("Our compliance team is reviewing your declarations. New investments are paused until the review is closed. Your account, documents and investments stay available.")}
        </Notice>
      ) : null}
      {!current ? (
        <Notice title={t("Complete your declarations")} tone="info">
          {t("We need these answers before you confirm your investment. They take about two minutes.")}
        </Notice>
      ) : null}
      {data.reverification_due_date ? (
        <Notice title={t("Re-verification")} tone={data.investment_block === "reverification_due" ? "danger" : "info"}>
          {t("Please update your details and declarations by {date}.", { date: formatDate(data.reverification_due_date) })}
        </Notice>
      ) : null}
      {saved ? <Notice tone="success">{t("Your declarations are saved.")}</Notice> : null}

      {current && !showForm ? (
        <PsPanel status={<span className="dc-version">{t("Version {n} · {date}", { n: current.version, date: formatDate(current.submitted_at) })}</span>} title={t("Your declarations")}>
          <dl className="dc-summary">
            {current.subject_type === "company" ? (
              <>
                <div>
                  <dt>{t("Company")}</dt>
                  <dd>{savedCompany.company_name || "—"}</dd>
                </div>
                <div>
                  <dt>{t("Representative")}</dt>
                  <dd>{[savedCompany.representative_name, savedCompany.representative_authority].filter(Boolean).join(" · ") || "—"}</dd>
                </div>
              </>
            ) : null}
            <div>
              <dt>{t("Beneficial owner of the funds")}</dt>
              <dd>{current.beneficial_owner_is_self ? t("I am the beneficial owner") : current.beneficial_owner_name}</dd>
            </div>
            <div>
              <dt>{t("Sources of funds")}</dt>
              <dd>{current.sources_of_funds.map((key) => t(label(SOURCES, key))).join(", ")}</dd>
            </div>
            <div>
              <dt>{t("Politically exposed person")}</dt>
              <dd>{t(label(PEP, current.pep_status))}</dd>
            </div>
            <div>
              <dt>{t("Expected yearly investment volume")}</dt>
              <dd>{t(label(BANDS, current.yearly_volume_band))}</dd>
            </div>
            <div>
              <dt>{t("Country of tax residence")}</dt>
              <dd>{current.tax_residence_country ? t(label(TAX_RESIDENCES, current.tax_residence_country)) : t("Not given yet")}</dd>
            </div>
          </dl>
          <div className="dc-footer">
            <p>{t("Each update is kept as a new version. Some answers start a review by our compliance team.")}</p>
            <button className="btn btn-outline-light" onClick={() => setEditing(true)} type="button">
              {t("Update declarations")}
            </button>
          </div>
        </PsPanel>
      ) : null}

      {showForm ? (
        <PsPanel title={current ? t("Update your declarations") : t("Your declarations")}>
          <form aria-label={t("Declarations")} className="dc-form" id={formId} onSubmit={submit}>
            <fieldset className="dc-form-body" disabled={mutation.isPending}>
              <div className="dc-subject">
                <span aria-hidden="true" className="dc-subject-icon">
                  <NiIcon name={company ? "building" : "user"} />
                </span>
                <div>
                  <strong>{t("Who invests?")}</strong>
                  <p>{company ? t("A company invests (company account).") : t("I invest as a private person (private account).")}</p>
                </div>
              </div>

              {company ? (
                <Question number={next()} title={t("Company details")}>
                  <div className="dc-grid">
                    {(
                      [
                        ["company_name", "Company name"],
                        ["representative_name", "Representative"],
                        ["representative_authority", "Representative's authority"],
                        ["controlling_persons", "Controlling persons"]
                      ] as const
                    ).map(([key, text]) => (
                      <TextField error={fieldError(key)} field={key} key={key} label={t(text)} onChange={(value) => set(key, value)} value={form[key]} />
                    ))}
                  </div>
                </Question>
              ) : null}

              <Question number={next()} title={t("Are you the beneficial owner of the funds you invest?")}>
                <div className="dc-choices">
                  {[true, false].map((value) => (
                    <Choice checked={form.beneficial_owner_is_self === value} key={String(value)} name="beneficial_owner" onChange={() => set("beneficial_owner_is_self", value)} type="radio">
                      {value ? t("Yes") : t("No")}
                    </Choice>
                  ))}
                </div>
                {!form.beneficial_owner_is_self ? (
                  <div className="dc-follow-up">
                    <TextField
                      error={fieldError("beneficial_owner_name")}
                      field="beneficial_owner_name"
                      label={t("Name of the beneficial owner")}
                      onChange={(value) => set("beneficial_owner_name", value)}
                      value={form.beneficial_owner_name}
                    />
                  </div>
                ) : null}
              </Question>

              <Question error={fieldError("sources_of_funds")} field="sources_of_funds" hint={t("Choose all that apply.")} number={next()} title={t("Where does the money come from?")}>
                <div className="dc-choices dc-choices-grid">
                  {SOURCES.map(([key, text]) => (
                    <Choice checked={form.sources_of_funds.includes(key)} key={key} onChange={() => toggleSource(key)} type="checkbox">
                      {t(text)}
                    </Choice>
                  ))}
                </div>
                {form.sources_of_funds.includes("savings") || form.sources_of_funds.includes("other") ? (
                  <div className="dc-follow-up dc-grid">
                    {form.sources_of_funds.includes("savings") ? (
                      <TextField
                        error={fieldError("savings_origin")}
                        field="savings_origin"
                        label={t("Where do the savings come from?")}
                        onChange={(value) => set("savings_origin", value)}
                        value={form.savings_origin}
                      />
                    ) : null}
                    {form.sources_of_funds.includes("other") ? (
                      <TextField
                        error={fieldError("source_other_text")}
                        field="source_other_text"
                        label={t("Explain the other source")}
                        onChange={(value) => set("source_other_text", value)}
                        value={form.source_other_text}
                      />
                    ) : null}
                  </div>
                ) : null}
              </Question>

              <Question
                error={fieldError("pep_status")}
                field="pep_status"
                hint={t("For example a head of state, a member of parliament, a senior judge or a board member of a state company.")}
                number={next()}
                title={t("Are you, a close family member or a close associate a politically exposed person?")}
              >
                <div className="dc-choices">
                  {PEP.map(([key, text]) => (
                    <Choice checked={form.pep_status === key} key={key} name="pep_status" onChange={() => set("pep_status", key)} type="radio">
                      {t(text)}
                    </Choice>
                  ))}
                </div>
                {form.pep_status === "yes" ? (
                  <div className="dc-follow-up dc-grid">
                    {(
                      [
                        ["pep_person", "Person"],
                        ["pep_relation", "Relation to you"],
                        ["pep_function", "Function"],
                        ["pep_country", "Country"]
                      ] as const
                    ).map(([key, text]) => (
                      <TextField error={fieldError(key)} field={key} key={key} label={t(text)} onChange={(value) => set(key, value)} value={form[key]} />
                    ))}
                  </div>
                ) : null}
              </Question>

              <div className={`dc-question${fieldErrors.yearly_volume_band ? " has-error" : ""}`} data-dc-field="yearly_volume_band">
                <div className="dc-legend">
                  <span aria-hidden="true" className="dc-number">{next()}</span>
                  <label className="dc-question-title" htmlFor={volumeId}>{t("Expected yearly investment volume")}</label>
                </div>
                <p className="dc-hint">{t("The amount you expect to invest on Banxum in one year, in your account currency.")}</p>
                <div className="dc-answer">
                  <select
                    aria-describedby={fieldErrors.yearly_volume_band ? volumeErrorId : undefined}
                    aria-invalid={fieldErrors.yearly_volume_band ? true : undefined}
                    className={`form-select dc-select${fieldErrors.yearly_volume_band ? " is-invalid" : ""}`}
                    id={volumeId}
                    onChange={(event) => set("yearly_volume_band", event.target.value)}
                    value={form.yearly_volume_band}
                  >
                    <option value="">{t("Choose")}</option>
                    {BANDS.map(([key, text]) => (
                      <option key={key} value={key}>
                        {t(text)}
                      </option>
                    ))}
                  </select>
                  <FieldError id={volumeErrorId}>{fieldError("yearly_volume_band")}</FieldError>
                </div>
              </div>

              {/* Investor GTC v3.37 clause 22.2 (2026-12-07): some projects secured on Swiss real
                  property are open only to tax residents of Switzerland. */}
              <div className={`dc-question${fieldErrors.tax_residence_country ? " has-error" : ""}`} data-dc-field="tax_residence_country">
                <div className="dc-legend">
                  <span aria-hidden="true" className="dc-number">{next()}</span>
                  <label className="dc-question-title" htmlFor={taxResidenceId}>{t("Country of tax residence")}</label>
                </div>
                <p className="dc-hint">{t("The country where you pay your taxes. Some projects are open only to tax residents of Switzerland.")}</p>
                <div className="dc-answer">
                  <select
                    aria-describedby={fieldErrors.tax_residence_country ? taxResidenceErrorId : undefined}
                    aria-invalid={fieldErrors.tax_residence_country ? true : undefined}
                    className={`form-select dc-select${fieldErrors.tax_residence_country ? " is-invalid" : ""}`}
                    id={taxResidenceId}
                    onChange={(event) => set("tax_residence_country", event.target.value)}
                    value={form.tax_residence_country}
                  >
                    <option value="">{t("Choose")}</option>
                    {TAX_RESIDENCES.map(([key, text]) => (
                      <option key={key} value={key}>
                        {t(text)}
                      </option>
                    ))}
                  </select>
                  <FieldError id={taxResidenceErrorId}>{fieldError("tax_residence_country")}</FieldError>
                </div>
              </div>

              {error ? (
                <p className="dc-error" role="alert">
                  {error}
                </p>
              ) : null}
              <div className="dc-actions">
                <button className="btn btn-primary" disabled={mutation.isPending || (status.isError && !isFixturePreview)} type="submit">
                  {mutation.isPending ? t("Saving...") : t("Save declarations")}
                </button>
                {current ? (
                  <button
                    className="btn btn-outline-light"
                    onClick={() => {
                      setDraft({});
                      setFieldErrors({});
                      setError("");
                      setEditing(false);
                    }}
                    type="button"
                  >
                    {t("Cancel")}
                  </button>
                ) : null}
              </div>
            </fieldset>
          </form>
        </PsPanel>
      ) : null}
    </div>
  );
}
