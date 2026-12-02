/**
 * IP of Webby-Soft SRL.
 * The action of an admin task, inside the task (regression 2026-12-02).
 *
 * A task is a note in a queue; the work is done on the record that the task names. For each kind
 * of task this file shows the controls of that record in the task, with the record selected. Where
 * the work is a full screen (a loan, the finance queues), the task gives a link that opens the
 * screen on that record. "Resolve" never does the work: a task that mirrors a record closes when
 * the record is done, and the server refuses to close it before.
 */
import { useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiClientError } from "../api/client/httpClient";
import { useV1KycAdminComplianceInvestorsRetrieve, type AdminTask } from "../api/generated/banxumApi";
import { isFixturePreview } from "../investorPortal/data";
import { Banner, Button } from "../investorPortal/ui";
import {
  AccountAccessForm,
  ManualKycDecisionForm,
  SwissCreditorModePanel,
  WithdrawalExecutionForm
} from "./AdminModulePanels";
import { ReviewFile } from "./ComplianceDeclarations";
import { PayoutInstructionTaskBlock } from "./PayoutIbans";
import { ReturnFailureTaskBlock, SettlementCalendarsCard } from "./ReturnsAndCalendars";
import { adminHref, navigateAdmin, type AdminSection } from "./adminRoute";
import { useKycManualReviewsData } from "./data";

function errorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  return "The request failed. Try again.";
}

/** A screen of the admin console, opened on the record of the task. */
type ScreenLink = { label: string; section: AdminSection; segments?: string[]; params?: Record<string, string> };

function ScreenLinks({ links }: { links: ScreenLink[] }) {
  return (
    <div className="row gap-8 wrap admin-task-links">
      {links.map((link, index) => (
        <Button
          key={link.label}
          onClick={() => navigateAdmin(adminHref(link.section, link.segments ?? [], link.params))}
          size="sm"
          variant={index === 0 ? "default" : "ghost"}
        >
          {link.label}
        </Button>
      ))}
    </div>
  );
}

function ActionSection({ title, closesWhen, children }: { title: string; closesWhen?: string; children: ReactNode }) {
  return (
    <section aria-label="Action of this task" className="admin-drawer-action admin-task-action">
      <h4>{title}</h4>
      {closesWhen ? <p className="muted">This task closes when {closesWhen}. You do not resolve it by hand.</p> : null}
      {children}
    </section>
  );
}

/** The account of a task (investor or user): the screens of that account, with the account selected. */
export function TaskAccountLinks({ userId }: { userId: string }) {
  return (
    <ScreenLinks
      links={[
        { label: "Open account access", section: "users", segments: [userId, "access"] },
        { label: "Help messages of the investor", section: "users", segments: [userId, "messages"] },
        { label: "Documents of the account", section: "users", segments: [userId, "documents"] },
        { label: "Compliance file", section: "compliance", params: { investor: userId } }
      ]}
    />
  );
}

/** 18.10: the declaration review of the task: the investor's file and the decision. */
function DeclarationReviewTaskBlock({ task, onChanged }: { task: AdminTask; onChanged: () => void }) {
  const investorId = task.subject_user_id ?? "";
  const file = useV1KycAdminComplianceInvestorsRetrieve(investorId, {
    query: { enabled: !isFixturePreview && Boolean(investorId), retry: false }
  });
  const openCompliance: ScreenLink = { label: "Open Compliance > Declaration reviews", section: "compliance", params: { review: task.related_object_id } };
  if (isFixturePreview) return <Banner tone="info" title="Declaration review">Shown with live data only.</Banner>;
  if (!investorId) {
    return (
      <>
        <p className="muted">The investor of this review could not be read. Decide the review in Compliance.</p>
        <ScreenLinks links={[openCompliance]} />
      </>
    );
  }
  if (file.error) {
    const noRole = file.error instanceof ApiClientError && file.error.status === 403;
    return (
      <>
        <Banner tone={noRole ? "warn" : "bad"} title={noRole ? "You need the compliance role" : "Could not load the review"}>
          {noRole
            ? "Only an admin with the Compliance role, or its deputy, reads the investor's file and decides the review. A superadmin gives the role in Compliance > Staff roles. The new investments of the investor stay paused until the review is closed."
            : errorMessage(file.error)}
        </Banner>
        <ScreenLinks links={[{ label: "Open Compliance", section: "compliance" }]} />
      </>
    );
  }
  if (!file.data) return <p className="muted">Loading the review...</p>;
  const review = file.data.reviews.find((item) => item.id === task.related_object_id);
  if (!review) {
    return (
      <>
        <p className="muted">This review is not in the investor&apos;s file. Open the file in Compliance.</p>
        <ScreenLinks links={[{ label: "Compliance file", section: "compliance", params: { investor: investorId } }]} />
      </>
    );
  }
  return (
    <>
      <div className="admin-detail-grid">
        <div className="admin-review-row"><span>Why the review opened</span><strong>{review.trigger_labels.join("; ") || review.opened_reason || "-"}</strong></div>
        <div className="admin-review-row"><span>Effect</span><strong>{review.status === "closed" ? "None: the review is closed." : review.necessary ? "New investments of the investor are paused until the review is closed." : "Investments continue."}</strong></div>
      </div>
      <ReviewFile onDone={onChanged} review={review} />
    </>
  );
}

function KycCaseTaskBlock({ caseId }: { caseId: string }) {
  const cases = useKycManualReviewsData().data ?? [];
  return <ManualKycDecisionForm cases={cases} defaultCaseId={caseId} />;
}

function calendarOfTask(objectId: string): { currency: "CHF" | "EUR"; year: number } | null {
  const [currency, year] = objectId.split(":");
  if ((currency !== "CHF" && currency !== "EUR") || !/^\d{4}$/.test(year ?? "")) return null;
  return { currency, year: Number(year) };
}

const LOAN_HINTS: Record<string, { hint: string; action?: string; closesWhen?: string }> = {
  LoanFundingCloseFailure: {
    hint: "Repair the cause named in the notes, then retry the funding close in Manage. The reservations stay locked and unchanged.",
    closesWhen: "the funding close succeeds"
  },
  PausedSubscriptionRound: {
    hint: "A paused round is past its deadline. Resume the subscription or close the paused round in Manage.",
    closesWhen: "the round is resumed or closed"
  },
  OriginatorSubscriptionActivationPending: {
    hint: "Record the Loan Originator settlement, so that the subscribed holdings activate.",
    closesWhen: "the subscription is activated or cancelled"
  },
  LoanDefault: {
    hint: "Decide in Manage > Late payments whether to declare the default.",
    action: "late_payments"
  },
  SwissBorrowerUidMissing: {
    hint: "Record the Swiss UID of the borrower (Loans > Borrowers > Edit). The loan opens with its borrower."
  },
  Loan: { hint: "The loan of this task." }
};

const FINANCE_HINTS: Record<string, string> = {
  ReconciliationSnapshot: "Check the break in Finance ops (reconciliation snapshot and pending finance operations).",
  LoanOriginatorSettlementQueue: "Record the settlement in Finance ops > Loan Originator settlement queue.",
  BalanceLotReturnDeadline: "Money is at the end of its 60 days. Create and execute the return in Finance ops.",
  BankOperation: "Review the bank operation in Finance ops > Pending finance operations."
};

/** The controls of the task's record, or a link to its screen; null for a task without a known record. */
export function TaskActionBlock({ task, onChanged }: { task: AdminTask; onChanged: () => void }) {
  const queryClient = useQueryClient();
  const objectType = task.related_object_type;
  const objectId = task.related_object_id;
  const subjectId = task.subject_user_id ?? "";
  const refresh = () => {
    void queryClient.invalidateQueries();
    onChanged();
  };

  if (!objectType || !objectId) return null;

  if (objectType === "InvestorPayoutInstruction" && task.task_type === "payout_instruction_verification") {
    return <PayoutInstructionTaskBlock instructionId={objectId} />;
  }

  if (objectType === "ComplianceReview") {
    return (
      <ActionSection closesWhen="the review is closed" title="Decide the declaration review">
        <DeclarationReviewTaskBlock onChanged={refresh} task={task} />
      </ActionSection>
    );
  }

  if (objectType === "KycVerificationCase") {
    return (
      <ActionSection closesWhen="a decision is recorded for the case" title="Decide the KYC case">
        <KycCaseTaskBlock caseId={objectId} />
        <ScreenLinks links={[{ label: "Open Compliance > KYC manual review", section: "compliance", params: { case: objectId } }]} />
      </ActionSection>
    );
  }

  if (objectType === "SettlementCalendarYear") {
    const calendar = calendarOfTask(objectId);
    return (
      <ActionSection closesWhen="the year is confirmed" title="Check and confirm the settlement calendar">
        {calendar ? <SettlementCalendarsCard initialCurrency={calendar.currency} initialYear={calendar.year} /> : <SettlementCalendarsCard />}
      </ActionSection>
    );
  }

  if (objectType === "BalanceReturnFailure") {
    return (
      <ActionSection closesWhen="no money of the failed return is left on the balance" title="Act on the failed return">
        <ReturnFailureTaskBlock failureId={objectId} onDone={refresh} />
        <ScreenLinks links={[{ label: "Open Finance ops > Failed returns", section: "finance" }]} />
      </ActionSection>
    );
  }

  if (objectType === "InvestorWithdrawalRequest" || objectType === "ForcedReturnNotMade") {
    return (
      <ActionSection title="Execute or cancel the withdrawal">
        <p className="muted">Finalize only after the external bank payment has executed. Cancel before execution to release the reserved balance.</p>
        <WithdrawalExecutionForm allowLookup={false} initialWithdrawalId={objectId} onCompleted={refresh} />
        <ScreenLinks links={[{ label: "Open Finance ops on this withdrawal", section: "finance", params: { withdrawal: objectId } }]} />
      </ActionSection>
    );
  }

  if (objectType === "SwissCreditorRegime") {
    return (
      <ActionSection title="Resolve the Swiss creditor mode">
        <p className="muted">New investments and closes of this borrower stop at their checks until the mode fits the facts again.</p>
        <SwissCreditorModePanel uid={objectId} />
      </ActionSection>
    );
  }

  const loan = LOAN_HINTS[objectType];
  if (loan) {
    return (
      <ActionSection closesWhen={loan.closesWhen} title="Work on the loan">
        <p className="muted">{loan.hint}</p>
        <ScreenLinks
          links={[
            { label: "Open the loan in Manage", section: "loans", segments: [objectId, "manage", ...(loan.action ? [loan.action] : [])] },
            { label: "Show the loan in the list", section: "loans", params: { loan: objectId } }
          ]}
        />
      </ActionSection>
    );
  }

  if (FINANCE_HINTS[objectType]) {
    return (
      <ActionSection title="Work in Finance ops">
        <p className="muted">{FINANCE_HINTS[objectType]}</p>
        <ScreenLinks links={[{
          label: "Open Finance ops", section: "finance",
          params: objectType === "LoanOriginatorSettlementQueue" ? { settlement: objectId } : undefined
        }]} />
      </ActionSection>
    );
  }

  if (objectType === "InvestorMonthlyStatement") {
    return (
      <ActionSection title="Check the monthly statement">
        <p className="muted">The daily job generates the statement again. Resolve this task when the statement is in the investor&apos;s Reports.</p>
      </ActionSection>
    );
  }

  if (objectType === "BorrowerEntity") {
    return (
      <ActionSection title="Work on the borrower">
        <ScreenLinks links={[{ label: "Open the borrower in Loans", section: "loans", params: { borrower: objectId } }]} />
      </ActionSection>
    );
  }

  if (objectType === "AdminAuthenticatorReset") {
    return (
      <ActionSection title="Read this notice">
        <p className="muted">No work in another screen is necessary. Read the notes, then resolve the task.</p>
      </ActionSection>
    );
  }

  if (subjectId && (objectType === "InvestorSupportRequest" || task.task_type === "account_access_review")) {
    // U33-DEC-28: a closure request leads to the investor's account and messages. The account
    // status is changed here, with the account selected.
    return (
      <ActionSection title={objectType === "InvestorSupportRequest" ? "Handle the request of the investor" : "Review the account access"}>
        <p className="muted">Read the messages of the investor (below), then change the account status here if the request needs it.</p>
        <AccountAccessForm defaultUserId={subjectId} defaultUserQuery={subjectId} />
      </ActionSection>
    );
  }

  return null;
}
