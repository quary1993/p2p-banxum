// IP of Webby-Soft SRL.
/*
 * U33 About page (design source site/src/public/about.html): the Swiss group and its
 * affiliations, who does what (your decision; Banxum across the life of the loan, in four steps
 * from the assessment to the recovery), the planned co-investment and the conversation band.
 *
 * The co-investment block is the design's "planned" version: "Banxum plans to invest its own
 * capital in the loans offered", without amounts or proportions. It does not say "in every
 * opportunity" (U33-DEC-15: the "Banxum invests" label of an opportunity shows only for a real,
 * confirmed participation). The security text is the design's (U33-DEC-38 changed on 30/11/2026).
 */
import { useT } from "../../../i18n";
import { useSiteTitle } from "../../context";
import { Ni, PublicLink } from "../ui";

const LOGO = "/brand/banxum-logo.svg";

export function About() {
  const t = useT();
  useSiteTitle(t("About Banxum"));
  return (
    <>
      <section aria-labelledby="group-title" className="group-intro">
        <div className="group-copy">
          <h1 id="group-title">
            {t("An international")}
            <br />{" "}
            {t("financial group")}
            <br />{" "}
            <span>{t("based in Switzerland.")}</span>
          </h1>
          <p>
            {t("Connecting investors with business loans")}
            <br /> {t("backed by real assets.")}
          </p>
        </div>
        <aside aria-labelledby="institution-title" className="institution-card">
          <div className="institution-country">
            <span aria-hidden="true" className="swiss-flag" />
            <h2 id="institution-title">{t("Switzerland")}</h2>
          </div>
          <p className="affiliation-label">{t("Affiliations of our Swiss operating company")}</p>
          <a
            aria-label={t("VQF — Self-regulatory organisation recognised by FINMA. Opens VQF website in a new tab.")}
            className="affiliation-row"
            href="https://www.vqf.ch/en/faq"
            rel="noopener noreferrer"
            target="_blank"
          >
            <div>
              <strong>VQF</strong>
              <span>{t("Self-regulatory organisation")}</span>
              <small>{t("Recognised by FINMA")}</small>
            </div>
            <Ni glyph="arrow" />
          </a>
          <a
            aria-label={t("FINOS — Swiss financial ombudsman. Opens FINOS website in a new tab.")}
            className="affiliation-row"
            href="https://www.finos.ch"
            rel="noopener noreferrer"
            target="_blank"
          >
            <div>
              <strong>FINOS</strong>
              <span>{t("Swiss financial ombudsman")}</span>
            </div>
            <Ni glyph="arrow" />
          </a>
        </aside>
      </section>
      <section aria-labelledby="service-title" className="service-section">
        <h2 id="service-title">
          {t("You choose the investment.")}
          <br />{" "}
          <span>{t("We manage the loan.")}</span>
        </h2>
        <div className="responsibility-board">
          <div className="investor-choice">
            <p className="role-label">{t("YOUR DECISION")}</p>
            <h3>{t("You")}</h3>
            <div className="choice-line">
              <span>{t("Loan")}</span>
              <strong>{t("You choose")}</strong>
            </div>
            <div className="choice-line">
              <span>{t("Amount")}</span>
              <strong>{t("You decide")}</strong>
            </div>
            <p className="choice-note">
              {t("Every investment")}
              <br /> {t("needs your approval.")}
            </p>
          </div>
          <div className="banxum-responsibility">
            <div className="manager-heading">
              <img alt="Banxum" src={LOGO} width="102" />
              <span>{t("Across the life of your loan")}</span>
            </div>
            <ol className="management-stages four-stages">
              <li>
                <div className="stage-node">
                  <span>01</span>
                </div>
                <h3>{t("Assessment")}</h3>
                <p>
                  {t("The business, collateral")}
                  <br /> {t("and loan terms.")}
                </p>
                <span className="stage-timing">{t("Before you invest")}</span>
              </li>
              <li>
                <div className="stage-node">
                  <span>02</span>
                </div>
                <h3>
                  {t("Loan")}
                  <br /> {t("administration")}
                </h3>
                <p>
                  {t("Documentation and")}
                  <br /> {t("borrower follow-up.")}
                </p>
              </li>
              <li>
                <div className="stage-node">
                  <span>03</span>
                </div>
                <h3>
                  {t("Payment")}
                  <br /> {t("collection")}
                </h3>
                <p>
                  {t("Payments collected")}
                  <br /> {t("for your account.")}
                </p>
              </li>
              <li>
                <div className="stage-node">
                  <span>04</span>
                </div>
                <h3>{t("Recovery")}</h3>
                <p>
                  {t("Proceedings and")}
                  <br /> {t("collateral enforcement.")}
                </p>
                <span className="stage-timing">{t("When needed")}</span>
              </li>
            </ol>
          </div>
        </div>
        <div aria-labelledby="co-investment-title" className="co-investment">
          <div className="co-investment-copy">
            <h3 id="co-investment-title">{t("Co-investment")}</h3>
            <p>
              {t("Banxum plans to invest its own capital")}
              <br /> {t("in the loans offered.")}
            </p>
          </div>
          <div
            aria-label={t("Planned co-investment: investors and Banxum provide capital to the same business loan. No amounts or proportions are shown.")}
            className="co-investment-flow"
            role="img"
          >
            <div className="capital-sources">
              <span>{t("Investors")}</span>
              <span className="planned-source">
                Banxum <small>{t("Planned")}</small>
              </span>
            </div>
            <div aria-hidden="true" className="capital-merge">
              <i />
              <i />
              <b />
            </div>
            <div className="shared-loan">
              <strong>{t("Business loan")}</strong>
            </div>
          </div>
        </div>
      </section>
      <section aria-labelledby="conversation-title" className="conversation">
        <h2 id="conversation-title">{t("Talk to Banxum.")}</h2>
        <PublicLink className="button-primary" href="/contact">
          {t("Request a conversation")} <Ni glyph="arrow" />
        </PublicLink>
      </section>
    </>
  );
}
