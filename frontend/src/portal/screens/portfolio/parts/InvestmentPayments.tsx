// IP of Webby-Soft SRL.
// "Payments" of the investment page (design .r71-payments.r84-payments): interest to be received, the
// next payment and the "All payments" schedule with the design's Upcoming / Paid / All payments filters
// and "Download schedule" (CSV, design data-action="export-schedule").
// The API gives the investor's share of every remaining payment and, since 18.3, of every payment
// already received (`received_payments`). Received money without such rows (older records) stays one
// "Received to date" row; nothing is reconstructed in the browser.
import { useId, useState } from "react";

import type { Holding, HoldingReceivedPayment } from "../../../../api/generated/banxumApi";
import { useT } from "../../../../i18n";
import { formatDate, formatMoneyMinor, useNumberFormat } from "../../../../investorPortal/format";
import { NiIcon } from "../../../components";
import {
  hasProjection,
  holdingState,
  installmentCounts,
  interestReceivedMinor,
  isOverdueRow,
  nextPayment,
  principalAfterRows,
  principalReturnedMinor,
  projectedInterestMinor,
  boughtAccruedOutstandingMinor,
  interestPartsByRow
} from "./investmentModel";
import { downloadSchedule, hasScheduleRows } from "./investmentsCsv";
import { cadenceText } from "./labels";

type ScheduleFilter = "upcoming" | "paid" | "all";
const FILTERS: Array<[ScheduleFilter, string]> = [["upcoming", "Upcoming"], ["paid", "Paid"], ["all", "All payments"]];

export function InvestmentPayments({ holding }: { holding: Holding }) {
  const t = useT();
  const { format } = useNumberFormat();
  const scheduleId = useId();
  const titleId = useId();
  const state = holdingState(holding);
  const currency = holding.currency;
  const money = (amount: number) => `${currency} ${formatMoneyMinor(amount, currency)}`;
  const projectable = hasProjection(holding);
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState<ScheduleFilter>("all");
  const next = nextPayment(holding);
  const future = projectedInterestMinor(holding);
  // 18.7 (QA 2026-12-04): the accrued interest bought in the price of a Loan Originator offer.
  // The schedule rows are the cash to come; the part that gives back the price is named.
  const boughtOutstanding = boughtAccruedOutstandingMinor(holding);
  const boughtReturnByRow = new Map(interestPartsByRow(holding).map((part) => [part.row.loan_installment_id, part.boughtReturnMinor]));
  const rows = principalAfterRows(holding);
  const counts = installmentCounts(holding);
  const receivedInterest = interestReceivedMinor(holding);
  const receivedPrincipal = principalReturnedMinor(holding);
  const hasReceived = receivedInterest + receivedPrincipal > 0;
  const paidRows: HoldingReceivedPayment[] = holding.received_payments ?? [];
  // Received money without per-payment rows (records from before 18.3) stays one total row.
  const showReceivedTotal = hasReceived && paidRows.length === 0;
  // The payments received gave the bought interest back, the oldest first (as the server counts it).
  const boughtReturnByPaid = new Map<HoldingReceivedPayment, number>();
  let boughtLeft = holding.bought_accrued_interest_minor ?? 0;
  for (const payment of [...paidRows].sort((left, right) => left.paid_on.localeCompare(right.paid_on))) {
    const part = Math.min(boughtLeft, Math.max(0, payment.interest_minor));
    boughtLeft -= part;
    if (part > 0) boughtReturnByPaid.set(payment, part);
  }
  const showPaid = filter !== "upcoming";
  const showUpcoming = filter !== "paid" && projectable;
  const paidCount = paidRows.length + (showReceivedTotal ? 1 : 0);
  const filterEmpty = filter === "paid" && paidCount === 0
    ? t("No payments received yet.")
    : filter === "upcoming" && (!projectable || rows.length === 0)
      ? t("No upcoming payments.")
      : "";
  const cadence = cadenceText(holding.loan.repayment_type, holding.loan.payment_frequency);
  const emptyText = state === "repaid" || state === "sold"
    ? state === "sold" ? t("No more payments. You sold this investment.") : t("All payments have been received.")
    : state === "default" || state === "writtenOff"
      ? t("No scheduled payments. This loan is in default.")
      : rows.length === 0 ? t("No scheduled payments.") : "";

  const table = (
    <div className="r50-schedule-body">
      {cadence ? <p className="r71-cadence">{cadence}</p> : null}
      <div className="ps-heading">
        <div>
          <h3 className="h6" id={titleId}>{t("Payment schedule")}</h3>
          <p>{t("All amounts relate to your investment · {currency}.", { currency })}</p>
        </div>
        {hasScheduleRows(holding) ? (
          <button className="link ps-download" onClick={() => downloadSchedule(holding, format, t)} type="button">
            <NiIcon name="download" />
            <span>{t("Download schedule")}</span>
          </button>
        ) : null}
        {counts.total > 0 ? (
          <span className="rid-payment-count">{t("{received} of {total} payments received · {currency}", { received: counts.received, total: counts.total, currency })}</span>
        ) : null}
      </div>
      {state === "default" || state === "writtenOff" ? (
        <p className="ps-notice">{t("This loan is in default. The original payment dates no longer apply; see the recovery updates above.")}</p>
      ) : null}
      {/* Without upcoming payments (default, repaid, sold) there is nothing to filter. */}
      {projectable && rows.length > 0 && state !== "default" && state !== "writtenOff" ? (
        <div aria-label={t("Payment schedule filters")} className="ps-filters" role="group">
          {FILTERS.map(([key, label]) => (
            <button aria-pressed={filter === key} className={`ps-filter${filter === key ? " active" : ""}`} key={key} onClick={() => setFilter(key)} type="button">{t(label)}</button>
          ))}
        </div>
      ) : null}
      {filterEmpty ? <p className="ps-empty">{filterEmpty}</p> : null}
      <div aria-label={t("All payments for this investment, {currency}", { currency })} className="ps-content" role="region" tabIndex={0}>
        <table className="ps-table m82-owned-schedule" data-mobile-table="true">
          <caption className="visually-hidden">{t("All payments for your investment, {currency}.", { currency })}</caption>
          <thead>
            <tr>
              <th scope="col">{t("Due date")}</th>
              <th scope="col">{t("Principal")}</th>
              <th scope="col">{t("Interest")}</th>
              <th scope="col">{t("Total")}</th>
              <th scope="col">{t("Status")}</th>
              <th scope="col"><span className="visually-hidden">{t("Payment details")}</span></th>
            </tr>
          </thead>
          <tbody>
            {showPaid ? paidRows.map((payment, index) => {
              const date = payment.due_date ?? payment.paid_on;
              return (
                <tr data-payment-number={payment.installment_number ?? undefined} data-payment-status="paid" key={`${payment.installment_number ?? "p"}-${payment.paid_on}-${index}`}>
                  <td>
                    {formatDate(date)}
                    {payment.due_date && payment.paid_on !== payment.due_date ? <small>{t("Paid on {date}", { date: formatDate(payment.paid_on) })}</small> : null}
                  </td>
                  <td data-m82-label={t("Principal")}>{formatMoneyMinor(payment.principal_minor, currency)}</td>
                  <td data-m82-label={t("Interest")}>
                    {formatMoneyMinor(payment.interest_minor, currency)}
                    {boughtReturnByPaid.has(payment) ? (
                      <small>{t("Includes {amount} accrued interest that you paid in the price", { amount: formatMoneyMinor(boughtReturnByPaid.get(payment) ?? 0, currency) })}</small>
                    ) : null}
                    {payment.penalty_minor > 0 ? <small>{t("+ {amount} late-payment penalty", { amount: formatMoneyMinor(payment.penalty_minor, currency) })}</small> : null}
                  </td>
                  <td data-m82-label={t("Total")}><strong>{formatMoneyMinor(payment.total_minor, currency)}</strong></td>
                  <td><span className="ps-paid"><NiIcon name="check" />{t("Paid")}</span></td>
                  <td>
                    <details className="ps-details">
                      <summary aria-label={t("Payment details for {date}", { date: formatDate(date) })}>
                        <NiIcon name="chevron-down" />
                      </summary>
                      <div>
                        <span>{t("Outstanding principal after this payment")}</span>
                        <strong>{money(payment.principal_after_minor)}</strong>
                        {payment.fee_minor > 0 ? (
                          <>
                            <span>{t("Credited to your Banxum balance after fees")}</span>
                            <strong>{money(payment.credited_minor)}</strong>
                          </>
                        ) : null}
                      </div>
                    </details>
                  </td>
                </tr>
              );
            }) : null}
            {showPaid && showReceivedTotal ? (
              <tr data-payment-status="paid">
                <td>
                  {t("Received to date")}
                  {counts.received > 0 ? <small>{counts.received === 1 ? t("1 payment") : t("{count} payments", { count: counts.received })}</small> : null}
                </td>
                <td data-m82-label={t("Principal")}>{formatMoneyMinor(receivedPrincipal, currency)}</td>
                <td data-m82-label={t("Interest")}>{formatMoneyMinor(receivedInterest, currency)}</td>
                <td data-m82-label={t("Total")}><strong>{formatMoneyMinor(receivedPrincipal + receivedInterest, currency)}</strong></td>
                <td><span className="ps-paid"><NiIcon name="check" />{t("Paid")}</span></td>
                <td />
              </tr>
            ) : null}
            {showUpcoming
              ? rows.map(({ row, principalAfterMinor }) => {
                  const overdue = isOverdueRow(row);
                  const isNext = next?.loan_installment_id === row.loan_installment_id;
                  return (
                    <tr className={isNext ? "ps-next" : ""} data-payment-number={row.installment_number} data-payment-status={overdue ? "late" : "scheduled"} key={row.loan_installment_id}>
                      <td>
                        {formatDate(row.due_date)}
                        {isNext ? <small>{t("Next payment")}</small> : null}
                      </td>
                      <td data-m82-label={t("Principal")}>{formatMoneyMinor(row.projected_principal_minor, currency)}</td>
                      <td data-m82-label={t("Interest")}>
                        {formatMoneyMinor(row.projected_interest_minor, currency)}
                        {(boughtReturnByRow.get(row.loan_installment_id) ?? 0) > 0 ? (
                          <small>{t("Includes {amount} accrued interest that you paid in the price", { amount: formatMoneyMinor(boughtReturnByRow.get(row.loan_installment_id) ?? 0, currency) })}</small>
                        ) : null}
                      </td>
                      <td data-m82-label={t("Total")}><strong>{formatMoneyMinor(row.projected_total_minor, currency)}</strong></td>
                      <td>
                        {overdue ? (
                          <span className="ps-overdue">{row.days_past_due === 1 ? t("Overdue · 1 day") : t("Overdue · {days} days", { days: row.days_past_due })}</span>
                        ) : row.status === "pending" ? (
                          <span className="ps-scheduled">{t("Pending")}</span>
                        ) : row.status === "due" ? (
                          <span className="ps-scheduled">
                            {row.days_past_due === 1 ? t("Due · 1 day") : row.days_past_due > 1 ? t("Due · {days} days", { days: row.days_past_due }) : t("Due")}
                          </span>
                        ) : (
                          <span className="ps-scheduled">{t("Scheduled")}</span>
                        )}
                      </td>
                      <td>
                        <details className="ps-details">
                          <summary aria-label={t("Payment details for {date}", { date: formatDate(row.due_date) })}>
                            <NiIcon name="chevron-down" />
                          </summary>
                          <div>
                            <span>{t("Outstanding principal after this payment")}</span>
                            <strong>{money(principalAfterMinor)}</strong>
                          </div>
                        </details>
                      </td>
                    </tr>
                  );
                })
              : null}
          </tbody>
        </table>
      </div>
      {rows.length + paidCount > 6 && projectable ? <p className="p73-schedule-foot">{t("Scroll to see all {count} payments", { count: rows.length + paidCount })}</p> : null}
    </div>
  );

  if (!projectable) {
    return (
      <section className="r71-payments p73-payments">
        <h2>{t("Payments")}</h2>
        <section aria-labelledby={titleId} className="nk-block bxm-payment-schedule rid-schedule">
          <div className="card card-bordered">
            {emptyText ? <p className="ps-empty">{emptyText}</p> : null}
            {hasReceived || counts.total > 0 ? (
              <details className="ps-full r50-motion-schedule" onToggle={(event) => setOpen(event.currentTarget.open)} open={open}>
                <summary aria-expanded={open}>
                  <span className="ps-show-label">{t("View payment schedule")}</span>
                  <span className="ps-hide-label">{t("Hide payment schedule")}</span>
                  <NiIcon name="chevron-down" />
                </summary>
                {table}
              </details>
            ) : null}
          </div>
        </section>
      </section>
    );
  }

  return (
    <section className="r71-payments p73-payments r84-payments" data-r84="true">
      <header className="r84-payments-head">
        <h2>{t("Payments")}</h2>
        <button aria-controls={scheduleId} aria-expanded={open} className="r84-schedule-link" onClick={() => setOpen((value) => !value)} type="button">
          {open ? t("Hide payment schedule") : t("View payment schedule")}
          <NiIcon name={open ? "chevron-up" : "chevron-down"} />
        </button>
      </header>
      <div className="r84-payment-summary">
        <div className="r84-future">
          <span className="r84-label">{t("Interest to be received")}</span>
          <div className="r84-amount"><small>{currency}</small><strong>{formatMoneyMinor(future ?? 0, currency)}</strong></div>
          <span className="r84-projected">{t("Projected")}</span>
          {boughtOutstanding > 0 ? (
            <span className="r84-bought-note">
              {t("Net of {amount} accrued interest that you paid in the price. It comes back with the next payment and is not earnings.", { amount: money(boughtOutstanding) })}
            </span>
          ) : null}
        </div>
        <div className="r84-next">
          <span className="r84-label">{t("Next payment")}</span>
          {next ? (
            <>
              <strong className="r84-date">{formatDate(next.due_date)}</strong>
              <span className="r84-next-amount">{money(next.projected_total_minor)}</span>
            </>
          ) : (
            <strong className="r84-date">{t("No scheduled payment")}</strong>
          )}
        </div>
      </div>
      {emptyText ? <p className="ps-empty">{emptyText}</p> : null}
      <section aria-labelledby={titleId} className="nk-block bxm-payment-schedule rid-schedule">
        <div className="card card-bordered">
          <details className="ps-full r50-motion-schedule" id={scheduleId} onToggle={(event) => setOpen(event.currentTarget.open)} open={open}>
            <summary aria-expanded={open} className="r84-native-summary">
              <span className="r71-schedule-action">
                <span className="ps-show-label">{t("View payment schedule")}</span>
                <span className="ps-hide-label">{t("Hide payment schedule")}</span>
                <NiIcon name="chevron-down" />
              </span>
            </summary>
            {table}
          </details>
        </div>
      </section>
    </section>
  );
}
