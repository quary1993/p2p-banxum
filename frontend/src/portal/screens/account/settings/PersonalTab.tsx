// IP of Webby-Soft SRL.
// Profile & Settings -> Personal details (design: .ps-personal-grid with Contact details and
// Identity, the "Verification details" disclosure with "Next review by" (the 18.10 re-verification
// date) and the "Accepted agreements" row to Documents). Verified data is read-only with "Contact
// support to change" (U33-DEC-26); the address (Contact details), date of birth and nationality
// (Identity) are shown when Didit verified them (18.3, Vlad E-08), never asked for or invented.
// Verification details follow the design: identity verified (date and the checks of the Didit
// decision), self-declaration (date and summary), approval by compliance (only after a manual
// approval), next periodic review, and the Update / Verify again rows. Declarations have their own
// tab (18.10).
import { useV1KycDeclarationsRetrieve, useV1KycStatusRetrieve } from "../../../../api/generated/banxumApi";
import { t, useT } from "../../../../i18n";
import { useReverificationDate } from "../../../../investorPortal/complianceBlock";
import { isFixturePreview } from "../../../../investorPortal/data";
import { formatDate } from "../../../../investorPortal/format";
import { NiIcon, PortalLink } from "../../../components";
import { supportMailto } from "../accountLinks";
import { PsPanel, PsStatus } from "../parts/ui";
import { declarationSummary } from "./declarationLabels";
import type { SettingsSection } from "./settingsTabs";
import { investorTypeLabel, kycStatusView, type AccountData } from "./useAccountData";

const historyIcon = { done: "check-circle", pending: "clock", action: "alert-circle", calendar: "calendar" } as const;

// The checks of the Didit decision, in the design's words.
const CHECK_NAMES: Record<string, string> = {
  id_document: "identity document",
  liveness: "liveness check (confirming a real person is present)",
  face_match: "face match",
  aml_screening: "anti-money-laundering checks",
  proof_of_address: "proof of address"
};

/** "Identity document, face match and proof of address." (design sentence). */
function checksSentence(names: string[]) {
  if (names.length === 0) return "";
  const list = names.length === 1 ? names[0] : t("{items} and {last}", { items: names.slice(0, -1).join(", "), last: names[names.length - 1] });
  return `${list.charAt(0).toUpperCase()}${list.slice(1)}.`;
}

// Didit gives ISO 3166 alpha-3 codes; the common ones read as names, others stay as the code.
const NATIONALITIES: Record<string, string> = {
  CHE: "Swiss", CH: "Swiss", LIE: "Liechtenstein", LI: "Liechtenstein", DEU: "German", DE: "German",
  AUT: "Austrian", AT: "Austrian", FRA: "French", FR: "French", ITA: "Italian", IT: "Italian", ROU: "Romanian", RO: "Romanian"
};

function nationalityName(code: string) {
  if (!code) return "";
  return t(NATIONALITIES[code.toUpperCase()] ?? code.toUpperCase());
}

function HistoryItem({ tone, title, status, description }: { tone: keyof typeof historyIcon; title: string; status: string; description?: string }) {
  return (
    <li className={tone === "calendar" ? "acc-history-done" : `acc-history-${tone}`}>
      <span>
        <NiIcon name={historyIcon[tone]} />
        {title}
      </span>
      <div>
        {status}
        {description ? <small>{description}</small> : null}
      </div>
    </li>
  );
}

export function PersonalTab({ account, section }: { account: AccountData; section: SettingsSection | null }) {
  const t = useT();
  const reviewDate = useReverificationDate();
  const kyc = kycStatusView(account.kycStatus);
  const verified = account.kycStatus === "approved";
  const changeHref = supportMailto({
    subject: t("Change of personal details"),
    body: t("Please tell us which detail should change. We will verify your identity before we change anything."),
    reference: account.reference
  });
  // The same queries as the account data and the compliance hooks (shared cache, no extra request).
  const kycDetails = useV1KycStatusRetrieve({ query: { enabled: !isFixturePreview && !account.readonly, retry: false, staleTime: 0 } }).data;
  const declaration = useV1KycDeclarationsRetrieve({ query: { enabled: !isFixturePreview, retry: false, staleTime: 30_000 } }).data?.declaration ?? null;
  const verifiedAt = kycDetails?.verified_at ?? null;
  const checks = (kycDetails?.verification_checks ?? []).map((key) => t(CHECK_NAMES[key] ?? key));
  const complianceApprovedAt = kycDetails?.compliance_approved_at ?? null;
  const reverificationRequested = account.kycStatus === "reverification_required";
  const identityRows = [
    { label: t("Full name"), value: account.name },
    { label: t("Date of birth"), value: account.verifiedBirthDate ? formatDate(account.verifiedBirthDate) : "" },
    { label: t("Nationality"), value: nationalityName(account.verifiedNationality) },
    { label: t("Investor type"), value: investorTypeLabel(account.accountType) ? t(investorTypeLabel(account.accountType)) : "" },
    { label: t("Investor ID"), value: account.reference ?? "" }
  ].filter((row) => row.value);

  return (
    <>
      <div className="ps-personal-grid">
        <PsPanel title={t("Contact details")}>
          <div className="ps-panel-body ps-contact-list">
            {account.email ? (
              <div className="ps-contact-row">
                <div>
                  <span>{t("Email")}</span>
                  <strong>{account.email}</strong>
                </div>
              </div>
            ) : null}
            {account.phoneVerified !== undefined ? (
              <div className="ps-contact-row">
                <div>
                  <span>{t("Phone")}</span>
                  <strong>
                    {account.phoneVerified
                      ? account.phoneLastDigits
                        ? t("Verified · ending in {digits}", { digits: account.phoneLastDigits })
                        : t("Verified")
                      : t("Not verified yet")}
                  </strong>
                </div>
              </div>
            ) : null}
            {account.verifiedAddress ? (
              <div className="ps-contact-row">
                <div>
                  <span>{t("Address")}</span>
                  <strong>{account.verifiedAddress}</strong>
                </div>
              </div>
            ) : null}
            {/* U33-DEC-26: no free editing; one "Contact support to change" access instead of the design's Edit buttons. */}
            <div className="ps-contact-row acc-contact-change">
              <a className="btn btn-outline-light" href={changeHref}>{t("Contact support to change")}</a>
            </div>
          </div>
        </PsPanel>
        <PsPanel
          status={account.kycStatus ? (verified ? <PsStatus>{t("Verified")}</PsStatus> : <PsStatus muted>{t("Verification pending")}</PsStatus>) : null}
          title={t("Identity")}
        >
          <div className="ps-panel-body">
            {identityRows.length > 0 ? (
              <dl className="ps-identity-grid">
                {identityRows.map((row) => (
                  <div key={row.label}>
                    <dt>{row.label}</dt>
                    <dd>{row.value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
            <p className="ps-panel-note">{t("These details come from your verified identity document or account registration. Contact support if they need to change.")}</p>
          </div>
        </PsPanel>
      </div>

      <details className="ps-disclosure ps-verification" id="settings-verification" open={section === "verification" || undefined}>
        <summary>
          <span>
            <strong>{t("Verification details")}</strong>
            {/* Design: "Next review by {date}" (18.10 re-verification date); else the identity check status. */}
            {reviewDate ? (
              <small>{t("Next review by {date}", { date: formatDate(reviewDate) })}</small>
            ) : kyc.label ? (
              <small>{t("Identity check: {status}", { status: t(kyc.label) })}</small>
            ) : null}
          </span>
          <NiIcon name="chevron-down" />
        </summary>
        <div className="ps-disclosure-body">
          <ol className="ps-check-history">
            {verified ? (
              <HistoryItem
                description={checksSentence(checks) || undefined}
                status={verifiedAt ? formatDate(verifiedAt) : t("Done")}
                title={t("Identity verified")}
                tone="done"
              />
            ) : kyc.label ? (
              <HistoryItem description={t(kyc.description)} status={t(kyc.label)} title={t("Identity check with Didit")} tone={kyc.tone} />
            ) : null}
            {declaration ? (
              <HistoryItem
                description={`${declarationSummary(declaration).join("; ")}.`}
                status={formatDate(declaration.submitted_at)}
                title={t("Self-declaration")}
                tone="done"
              />
            ) : account.kycStatus ? (
              <HistoryItem description={t("Complete your declarations before your next investment.")} status={t("Not done yet")} title={t("Self-declaration")} tone="action" />
            ) : null}
            {verified && complianceApprovedAt ? (
              <HistoryItem status={formatDate(complianceApprovedAt)} title={t("Approved by compliance")} tone="done" />
            ) : null}
            {reviewDate ? (
              <HistoryItem
                description={t("We will ask you to confirm your details.")}
                status={t("By {date}", { date: formatDate(reviewDate) })}
                title={t("Next periodic review")}
                tone="calendar"
              />
            ) : null}
          </ol>
          <div className="ps-update-rows">
            {account.kycStatus ? (
              <div className="card-inner">
                <div className="between-center flex-wrap flex-md-nowrap g-3">
                  <div className="bxm-row-text">
                    <h6>{t("Self-declaration")}</h6>
                    <p>{t("Update your source of funds, expected amounts or political exposure when your situation changes.")}</p>
                  </div>
                  <div className="bxm-row-actions">
                    {declaration ? <span className="bxm-row-note">{t("Last updated {date}", { date: formatDate(declaration.submitted_at) })}</span> : null}
                    <PortalLink className="btn btn-outline-light" params={{ tab: "declarations" }} to="settings">{declaration ? t("Update") : t("Complete")}</PortalLink>
                  </div>
                </div>
              </div>
            ) : null}
            {verified || reverificationRequested ? (
              <div className="card-inner">
                <div className="between-center flex-wrap flex-md-nowrap g-3">
                  <div className="bxm-row-text">
                    <h6>{t("Identity document")}</h6>
                    <p>{t("Update it when your document expires or your name changes.")}</p>
                  </div>
                  <div className="bxm-row-actions">
                    {verified && verifiedAt ? <span className="bxm-row-note">{t("Verified {date}", { date: formatDate(verifiedAt) })}</span> : null}
                    {/* A new identity check opens only when our team asks for it (Didit re-verification). */}
                    {reverificationRequested ? (
                      <PortalLink className="btn btn-outline-light" to="kyc">{t("Verify again")}</PortalLink>
                    ) : (
                      <a className="btn btn-outline-light" href={changeHref}>{t("Contact support")}</a>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="card-inner">
                <div className="between-center flex-wrap flex-md-nowrap g-3">
                  <div className="bxm-row-text">
                    <h6>{t("Identity verification")}</h6>
                    <p>{t("See the status of your identity check and continue it with Didit when needed.")}</p>
                  </div>
                  <div className="bxm-row-actions">
                    <PortalLink className="btn btn-outline-light" to="kyc">{t("Open verification")}</PortalLink>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </details>

      {/* Design: one row to the accepted agreements in Documents (#/documents/legal). */}
      <PortalLink className="ps-disclosure rss-agreements-link" id="settings-agreements" params={{ tab: "platform" }} to="documents">
        <strong>{t("Accepted agreements")}</strong>
        <span>
          {t("View in Documents")} <NiIcon name="arrow-right" />
        </span>
      </PortalLink>
    </>
  );
}
