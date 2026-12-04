//IP of Webby-Soft SRL.
// source-seal: SVAgQkVMT05HUyBUTyBXRUJCWS1TT0ZUIFNSTC4=
import QRCode from "qrcode";

import "./adminStyles";
import { AuthenticatorApps, AuthenticatorStep } from "../portal/screens/account/parts/AuthenticatorApps";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode, type Ref } from "react";
import type {
  AdminDashboardQueueItem,
  AdminDashboardQueues
} from "../api/generated/banxumApi";
import {
  useV1AuthMeRetrieve,
  useV1AuthAdminLoginConfirmCreate,
  useV1AuthAdminLoginEnrollCreate,
  useV1AuthAdminLoginStartCreate,
  useV1AuthLogoutCreate,
  useV1AdminOpsReconciliationBreakTasksSyncCreate,
  v1AuthMeRetrieve
} from "../api/generated/banxumApi";
import { clearReadonlyImpersonation } from "../api/client/impersonation";
import { ApiClientError } from "../api/client/httpClient";
import {
  clearSessionExpiredNotice,
  hasSessionExpiredNotice,
  onSessionExpired
} from "../api/client/sessionExpiry";
import { isFixturePreview } from "../investorPortal/data";
import { formatDate, formatDateTime } from "../investorPortal/format";
import {
  Banner,
  Button,
  Card,
  Chip,
  Empty,
  Field,
  Icon,
  Modal,
  Money,
  Stat,
  type Tone
} from "../investorPortal/ui";
import {
  CompliancePanel,
  FinanceOpsPanel,
  LoansPanel,
  QaDevModePanel,
  ReportsPanel,
  SettingsPanel,
  UserAccountsPanel,
  WithdrawalExecutionForm
} from "./AdminModulePanels";
import { AdminBusinessDateProvider } from "./AdminBusinessDateProvider";
import { AdminSessionUserContext, type AdminSessionUser } from "./adminSessionUser";
import { fallbackAdminBusinessDate } from "./adminBusinessDate";
import { AdminSkin } from "./AdminSkin";
import { AdminTasksPanel } from "./AdminTasksPanel";
import { adminHref, navigateAdmin, openAdminSection, useAdminLocation, useAdminParam, type AdminSection } from "./adminRoute";
import { isWithdrawalQueueItem, objectTypeLabel, uniqueQueueItems, useAdminOperationsDashboardData } from "./data";

const platformName = import.meta.env.VITE_PLATFORM_BRAND_NAME ?? "BANXUM";
const operatorName = import.meta.env.VITE_LEGAL_OPERATOR_NAME ?? "Garanta Finanzgruppe AG";
// 18.5: admins sign in with the password and an authenticator app. Nothing of the flow is stored:
// the step lives in memory, so a reload starts again at the password.
type AdminLoginStep = "credentials" | "code" | "enroll";

type QueueKey = keyof AdminDashboardQueues;

const queueDefinitions: Array<{
  key: QueueKey;
  label: string;
  shortLabel: string;
  group: string;
  description: string;
}> = [
  {
    key: "admin_tasks",
    label: "Admin tasks",
    shortLabel: "Tasks",
    group: "General",
    description: "Open internal tasks, SLA follow-ups and operational notes."
  },
  {
    key: "kyc_reviews",
    label: "KYC reviews",
    shortLabel: "KYC",
    group: "Compliance",
    description: "Didit-routed manual review cases requiring Garanta decisions."
  },
  {
    key: "bank_operations_pending",
    label: "Bank exceptions",
    shortLabel: "Bank",
    group: "Finance",
    description: "Unmatched or pending bank/PSP operations that block ledger allocation."
  },
  {
    key: "withdrawals_requested",
    label: "Withdrawals",
    shortLabel: "Withdrawals",
    group: "Finance",
    description: "Investor withdrawals waiting for external execution and finalization."
  },
  {
    key: "forced_withdrawals_requested",
    label: "Forced withdrawals",
    shortLabel: "Forced",
    group: "Finance",
    description: "Automatic returns of money not invested by day 56, requested on day 57 (earlier for the calendar)."
  },
  {
    key: "balance_ageing_actions",
    label: "Balance ageing",
    shortLabel: "Ageing",
    group: "Finance",
    description: "Balance lots near or past their return date (day 57) or the 60-day holding limit."
  },
  {
    key: "funding_loans",
    label: "Funding loans",
    shortLabel: "Funding",
    group: "Marketplace",
    description: "Published loans approaching deadline or close review."
  },
  {
    key: "servicing_due",
    label: "Servicing due",
    shortLabel: "Servicing",
    group: "Servicing",
    description: "Installments and borrower repayment actions inside the due window."
  },
  {
    key: "loan_risk",
    label: "Loan risk",
    shortLabel: "Risk",
    group: "Servicing",
    description: "Late/default/recovery loans needing notes, status review or recovery work."
  },
  {
    key: "secondary_listing_approvals",
    label: "Secondary approvals",
    shortLabel: "Secondary",
    group: "Marketplace",
    description: "Non-performing or non-standard secondary-market listings pending approval."
  },
  {
    key: "fx_settlement_deltas",
    label: "FX settlement",
    shortLabel: "FX",
    group: "Finance",
    description: "Internal FX activity that needs external settlement declaration."
  },
  {
    key: "failed_emails",
    label: "Failed emails",
    shortLabel: "Emails",
    group: "Comms",
    description: "Dead-lettered transactional emails requiring operational review."
  },
  {
    key: "reconciliation_breaks",
    label: "Reconciliation breaks",
    shortLabel: "Recon",
    group: "Finance",
    description: "Ledger/bank, sign anomaly, or investor-balance integrity breaks."
  }
];

const navItems: Array<{ id: AdminSection; label: string; icon: Parameters<typeof Icon>[0]["name"] }> = [
  { id: "dashboard", label: "Daily dashboard", icon: "dashboard" },
  { id: "tasks", label: "Tasks", icon: "checkCircle" },
  { id: "users", label: "Users", icon: "portfolio" },
  { id: "compliance", label: "Compliance", icon: "shield" },
  { id: "finance", label: "Finance ops", icon: "balance" },
  { id: "loans", label: "Loans", icon: "market" },
  { id: "reports", label: "Reports", icon: "docs" },
  { id: "qa", label: "QA mode", icon: "clock" },
  { id: "settings", label: "Superadmin settings", icon: "settings" }
];

function priorityTone(priority: string): Tone {
  if (["urgent", "critical"].includes(priority)) return "bad";
  if (priority === "high") return "warn";
  if (priority === "low") return "neutral";
  return "info";
}

function statusTone(status: string): Tone {
  if (["approved", "active", "reconciled", "finalized", "settled", "completed"].includes(status)) {
    return "ok";
  }
  if (["urgent", "break", "integrity_break", "dead_letter", "defaulted", "penalty_mode"].includes(status)) {
    return "bad";
  }
  if (["late", "manual_review", "pending_review", "approval_requested", "withdraw_only"].includes(status)) {
    return "warn";
  }
  if (["requested", "due", "unsettled", "published", "open"].includes(status)) return "info";
  return "neutral";
}

function labelize(value: string | null | undefined) {
  if (!value) return "-";
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function metadataEntries(metadata: unknown) {
  if (!metadata || typeof metadata !== "object" || Array.isArray(metadata)) return [];
  return Object.entries(metadata as Record<string, unknown>).map(([key, value]) => ({
    key,
    value: Array.isArray(value) ? value.join(", ") : String(value)
  }));
}

function errorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  return "The request failed. Try again or check the backend session.";
}

function refetchLive(refetch: () => Promise<unknown>) {
  if (!isFixturePreview) void refetch();
}

function queueCount(queues: AdminDashboardQueues | undefined, key: QueueKey) {
  return queues?.[key]?.length ?? 0;
}

function allQueueItems(queues: AdminDashboardQueues | undefined) {
  if (!queues) return [];
  // Forced withdrawals are also listed under "withdrawals_requested"; count each item once.
  return uniqueQueueItems(queueDefinitions.flatMap((definition) => queues[definition.key]));
}

function dueLabel(item: AdminDashboardQueueItem) {
  if (item.due_at) return formatDateTime(item.due_at);
  if (item.due_date) return formatDate(item.due_date);
  return "-";
}

function itemIsOverdue(item: AdminDashboardQueueItem, asOfDate: string) {
  if (!item.due_date && !item.due_at) return false;
  const due = item.due_at ? item.due_at.slice(0, 10) : item.due_date;
  return !!due && due < asOfDate && !["completed", "finalized", "settled"].includes(item.status);
}

function isAdminPortalUser(user: { account_type?: string; status?: string } | undefined) {
  return Boolean(
    user &&
      ["admin", "superadmin"].includes(user.account_type ?? "") &&
      user.status === "active"
  );
}

/** The admin console below its skin (html.bxa; audit S4-9: styles.css styles nothing outside it). */
export function AdminApp() {
  return (
    <AdminSkin>
      <AdminConsoleApp />
    </AdminSkin>
  );
}

function AdminConsoleApp() {
  const queryClient = useQueryClient();
  const [qaBusinessDate, setQaBusinessDate] = useState("");
  const [restoredTarget] = useState<"seed" | "snapshot" | null>(() => {
    const value = new URLSearchParams(window.location.search).get("qa_restored");
    return value === "seed" || value === "snapshot" ? value : null;
  });
  useEffect(() => {
    if (!restoredTarget) return;
    const url = new URL(window.location.href);
    url.searchParams.delete("qa_restored");
    window.history.replaceState(null, "", url);
  }, [restoredTarget]);
  const [localAuthState, setLocalAuthState] = useState<"unknown" | "authenticated" | "signed_out">(
    isFixturePreview ? "authenticated" : "unknown"
  );
  const finishLogout = () => {
    queryClient.clear();
    clearReadonlyImpersonation();
    clearSessionExpiredNotice();
    setLocalAuthState(isFixturePreview ? "authenticated" : "signed_out");
  };
  // An API call answered 401 session_expired: back to the login screen, which says why.
  useEffect(
    () =>
      onSessionExpired(() => {
        queryClient.clear();
        clearReadonlyImpersonation();
        setLocalAuthState("signed_out");
      }),
    [queryClient]
  );
  // Sign out fails closed: local state is cleared only when the server ended the session.
  const [logoutError, setLogoutError] = useState("");
  const logoutMutation = useV1AuthLogoutCreate({
    mutation: {
      onSuccess: () => {
        setLogoutError("");
        finishLogout();
      },
      onError: async () => {
        try {
          const current = await v1AuthMeRetrieve();
          if (current?.user) setLogoutError("Sign out failed. You are still signed in. Try again.");
          else finishLogout();
        } catch (checkError) {
          if (checkError instanceof ApiClientError && [401, 403].includes(checkError.status)) finishLogout();
          else setLogoutError("Sign out failed. You may still be signed in. Try again.");
        }
      }
    }
  });
  const sessionQuery = useV1AuthMeRetrieve({
    query: {
      enabled: !isFixturePreview && localAuthState !== "signed_out",
      retry: false,
      refetchOnWindowFocus: false,
      // Notices an expired session within a minute, even on an idle screen.
      refetchInterval: (query) =>
        isAdminPortalUser(query.state.data?.user) &&
        !(query.state.error instanceof ApiClientError && [401, 403].includes(query.state.error.status))
          ? 60_000
          : false,
      staleTime: 30_000
    }
  });
  const hasSessionAdmin = isAdminPortalUser(sessionQuery.data?.user);
  // The signed-in admin, for "Assign to me" in a task (QA 2026-12-04).
  const sessionUserId = isFixturePreview ? "preview-admin" : (sessionQuery.data?.user?.id ?? "");
  const sessionUserName = isFixturePreview ? "Preview admin" : (sessionQuery.data?.user?.full_name || sessionQuery.data?.user?.email || "");
  const sessionUser = useMemo<AdminSessionUser | null>(
    () => (sessionUserId ? { id: sessionUserId, name: sessionUserName } : null),
    [sessionUserId, sessionUserName]
  );
  const sessionExpired = sessionQuery.error instanceof ApiClientError && [401, 403].includes(sessionQuery.error.status);
  const authenticated =
    isFixturePreview || (!sessionExpired && (localAuthState === "authenticated" || hasSessionAdmin));
  // The platform (QA) business date from the server. The browser date is never used outside the
  // fixture preview: forms take their default booking/value dates from it when they first render.
  const platformBusinessDate = qaBusinessDate || sessionQuery.data?.platform_business_date ||
    (isFixturePreview ? fallbackAdminBusinessDate : "");

  if (!authenticated && sessionQuery.isLoading && sessionQuery.errorUpdatedAt === 0 && localAuthState === "unknown") {
    return (
      <main className="admin-login">
        <section className="admin-login-card">
          <div className="admin-wordmark">
            <span className="brand-mark">{platformName.slice(0, 1)}</span>
            <div className="col" style={{ gap: 0 }}>
              <strong>{platformName} Admin</strong>
              <span>{operatorName}</span>
            </div>
          </div>
          <Empty icon="clock" title="Checking admin session">
            Restoring your existing secure session.
          </Empty>
        </section>
      </main>
    );
  }

  if (!authenticated) {
    return (
      <>
      {restoredTarget ? <Banner tone="ok" title="QA database restored">The {restoredTarget} was restored successfully. Sign in again to continue.</Banner> : null}
      <AdminLogin
        onAuthenticated={() => {
          setLocalAuthState("authenticated");
          void sessionQuery.refetch();
        }}
      />
      </>
    );
  }

  if (!platformBusinessDate) {
    const loadFailed = sessionQuery.isError && !sessionQuery.isFetching;
    return (
      <main className="admin-login">
        <section className="admin-login-card">
          <div className="admin-wordmark">
            <span className="brand-mark">{platformName.slice(0, 1)}</span>
            <div className="col" style={{ gap: 0 }}>
              <strong>{platformName} Admin</strong>
              <span>{operatorName}</span>
            </div>
          </div>
          {loadFailed ? (
            <Banner
              actions={<Button size="sm" variant="primary" onClick={() => void sessionQuery.refetch()}>Retry</Button>}
              tone="bad"
              title="Could not load the platform date"
            >
              Forms need the platform business date. Retry to load it.
            </Banner>
          ) : (
            <Empty icon="clock" title="Loading the platform date">
              Forms use the platform business date, not this computer's date.
            </Empty>
          )}
        </section>
      </main>
    );
  }

  return (
    <AdminBusinessDateProvider businessDate={platformBusinessDate}>
      <AdminSessionUserContext.Provider value={sessionUser}>
      <AdminShell
        qaControlsAvailable={isFixturePreview || sessionQuery.data?.qa_controls_available === true}
        qaControlsKnown={isFixturePreview || sessionQuery.data !== undefined}
        isSuperadmin={isFixturePreview || sessionQuery.data?.user?.account_type === "superadmin"}
        restoredTarget={restoredTarget}
        onQaRestored={(target) => {
          queryClient.clear();
          clearReadonlyImpersonation();
          window.location.assign(adminHref("qa", [], { qa_restored: target }));
        }}
        onQaClockChange={setQaBusinessDate}
        isLoggingOut={logoutMutation.isPending}
        logoutError={logoutError}
        onLogout={() => {
          if (isFixturePreview) {
            finishLogout();
            return;
          }
          setLogoutError("");
          logoutMutation.mutate();
        }}
      />
      </AdminSessionUserContext.Provider>
    </AdminBusinessDateProvider>
  );
}

function AdminLoginQr({ uri }: { uri: string }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let mounted = true;
    QRCode.toDataURL(uri, { errorCorrectionLevel: "M", margin: 1, width: 180 })
      .then((next) => mounted && setSrc(next))
      .catch(() => mounted && setSrc(""));
    return () => {
      mounted = false;
    };
  }, [uri]);
  return src ? <img alt="QR code for your authenticator app" height={164} src={src} width={164} /> : null;
}

/**
 * Admin sign-in (18.5): password, then the code of the admin's authenticator app. The first
 * sign-in (or after a super admin reset the app) sets up the app: the email code proves the
 * mailbox, the first app code proves the new app. No SMS for admins.
 */
function AdminLogin({ onAuthenticated }: { onAuthenticated: () => void }) {
  const [step, setStep] = useState<AdminLoginStep>("credentials");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [emailCode, setEmailCode] = useState("");
  const setupEmailInput = useRef<HTMLInputElement>(null);
  const setupAppInput = useRef<HTMLInputElement>(null);
  const [challengeId, setChallengeId] = useState("");
  const [enrollment, setEnrollment] = useState<{ codeId: string; enrollmentId: string; secret: string; uri: string; expiresAt: string | null } | null>(null);
  const [showSessionExpired] = useState(hasSessionExpiredNotice);
  const startLogin = useV1AuthAdminLoginStartCreate();
  const confirmLogin = useV1AuthAdminLoginConfirmCreate();
  const enrollLogin = useV1AuthAdminLoginEnrollCreate();

  const finish = () => {
    clearSessionExpiredNotice();
    onAuthenticated();
  };

  function submitCredentials(event: FormEvent) {
    event.preventDefault();
    if (isFixturePreview) {
      setStep("code");
      return;
    }
    startLogin.mutate(
      { data: { email, password } },
      {
        onSuccess: (response) => {
          setPassword("");
          setCode("");
          setEmailCode("");
          if (response.status === "enrollment_required") {
            setEnrollment({
              codeId: response.code_id,
              enrollmentId: response.enrollment_id,
              secret: response.secret,
              uri: response.otpauth_uri,
              expiresAt: response.expires_at
            });
            setStep("enroll");
            return;
          }
          setChallengeId(response.challenge_id);
          setStep("code");
        }
      }
    );
  }

  function submitCode(event: FormEvent) {
    event.preventDefault();
    if (isFixturePreview) {
      finish();
      return;
    }
    confirmLogin.mutate({ data: { challenge_id: challengeId, code } }, { onSuccess: finish, onError: () => setCode("") });
  }

  function submitEnrollment(event: FormEvent) {
    event.preventDefault();
    if (!enrollment || enrollLogin.isPending || emailCode.length !== 6 || code.length !== 6) return;
    enrollLogin.mutate(
      { data: { code_id: enrollment.codeId, email_code: emailCode, enrollment_id: enrollment.enrollmentId, code } },
      {
        onSuccess: finish,
        onError: (failure) => {
          const payload = failure instanceof ApiClientError ? failure.payload : null;
          const reason = payload && typeof payload === "object" && "code" in payload ? payload.code : null;
          if (reason === "enrollment_email_exhausted" || reason === "enrollment_not_found") {
            setEnrollment(null);
            setEmailCode("");
            setCode("");
          } else if (reason === "email_code_invalid") {
            setEmailCode("");
            setCode("");
            setupEmailInput.current?.focus();
          } else if (reason === "authenticator_code_invalid") {
            setCode("");
            setupAppInput.current?.focus();
          }
        }
      }
    );
  }

  function returnToCredentials() {
    setStep("credentials");
    setCode("");
    setEmailCode("");
    setChallengeId("");
    setEnrollment(null);
    startLogin.reset();
    confirmLogin.reset();
    enrollLogin.reset();
  }

  const codeInput = (
    label: string, value: string, onChange: (value: string) => void, hint: string,
    ref?: Ref<HTMLInputElement>, autoComplete = "one-time-code"
  ) => (
    <Field hint={hint} label={label}>
      <input
        className="input"
        ref={ref}
        autoComplete={autoComplete}
        inputMode="numeric"
        maxLength={6}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, "").slice(0, 6))}
        placeholder="000000"
        required={!isFixturePreview}
        value={value}
      />
    </Field>
  );

  return (
    <main className="admin-login">
      <section className="admin-login-card">
        <div className="admin-wordmark">
          <span className="brand-mark">{platformName.slice(0, 1)}</span>
          <div className="col" style={{ gap: 0 }}>
            <strong>{platformName} Admin</strong>
            <span>{operatorName}</span>
          </div>
        </div>
        <div>
          <h1>Admin console</h1>
          <p>
            Internal operational access for finance, compliance and marketplace administration.
          </p>
        </div>
        {showSessionExpired ? (
          <Banner tone="warn" title="Session expired">
            Your session has expired. Please sign in again.
          </Banner>
        ) : null}
        {isFixturePreview ? (
          <Banner tone="info" title="Preview admin data">
            This preview uses dummy operations data and does not call the backend.
          </Banner>
        ) : null}
        {step === "credentials" ? (
          <form className="col gap-16" onSubmit={submitCredentials}>
            <Field label="Admin email">
              <input
                className="input"
                autoComplete="username"
                onChange={(event) => setEmail(event.target.value)}
                placeholder="admin@banxum.com"
                required={!isFixturePreview}
                type="email"
                value={email}
              />
            </Field>
            <Field label="Password">
              <input
                className="input"
                autoComplete="current-password"
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Admin password"
                required={!isFixturePreview}
                type="password"
                value={password}
              />
            </Field>
            {startLogin.error ? (
              <Banner tone="bad" title="Login failed">
                {errorMessage(startLogin.error)}
              </Banner>
            ) : null}
            <Button block disabled={startLogin.isPending} type="submit" variant="primary">
              Continue
            </Button>
          </form>
        ) : step === "code" ? (
          <form className="col gap-16" onSubmit={submitCode}>
            {codeInput("Authenticator code", code, setCode, isFixturePreview ? "Preview accepts any 6 digits." : "The 6-digit code shown in your authenticator app.")}
            {confirmLogin.error ? (
              <Banner tone="bad" title="Code confirmation failed">
                {errorMessage(confirmLogin.error)}
              </Banner>
            ) : null}
            <div className="row gap-8">
              <Button onClick={returnToCredentials} variant="ghost">
                Back
              </Button>
              <Button disabled={(!isFixturePreview && code.length < 6) || confirmLogin.isPending} type="submit" variant="primary">
                Open admin console
              </Button>
            </div>
            <p className="muted" style={{ fontSize: 11.5 }}>Lost your phone? Ask a super admin to reset your authenticator app.</p>
          </form>
        ) : !enrollment ? (
          <div className="col gap-14">
            <Banner tone="bad" title="Restart authenticator setup">
              {errorMessage(enrollLogin.error)} Discard the previous setup key. Scan only the new QR code.
            </Banner>
            <Button onClick={returnToCredentials} variant="primary">Restart setup</Button>
          </div>
        ) : (
          <form className="col gap-16" onSubmit={submitEnrollment}>
            <Banner tone="info" title="Set up your authenticator app">
              Admins sign in with an authenticator app. Install one, scan the code (or type the key), then enter the email code we sent and the first code from the app.
            </Banner>
            <AuthenticatorApps />
            <AuthenticatorStep number={2} title="Scan this code with the app" />
            {enrollment ? (
              <div className="row gap-16" style={{ alignItems: "center" }}>
                <AdminLoginQr uri={enrollment.uri} />
                <div className="col" style={{ gap: 4 }}>
                  <span className="muted" style={{ fontSize: 11.5 }}>Or enter this key</span>
                  <code>{enrollment.secret.replace(/(.{4})/g, "$1 ").trim()}</code>
                </div>
              </div>
            ) : null}
            {codeInput("Email code", emailCode, setEmailCode, enrollment.expiresAt ? `Use the newest setup email. Expires ${formatDateTime(enrollment.expiresAt)}.` : "Use the newest setup email.", setupEmailInput)}
            {codeInput("Code from the app", code, setCode, "The current 6 digits for the QR code shown above.", setupAppInput, "off")}
            {enrollLogin.error ? (
              <Banner tone="bad" title="Set-up failed">
                {errorMessage(enrollLogin.error)}
              </Banner>
            ) : null}
            <div className="row gap-8">
              <Button onClick={returnToCredentials} variant="ghost">
                Back
              </Button>
              <Button disabled={emailCode.length < 6 || code.length < 6 || enrollLogin.isPending} type="submit" variant="primary">
                Activate and open admin console
              </Button>
            </div>
          </form>
        )}
      </section>
    </main>
  );
}

function AdminShell({
  qaControlsAvailable,
  qaControlsKnown,
  isSuperadmin,
  restoredTarget,
  onQaRestored,
  onQaClockChange,
  isLoggingOut,
  logoutError = "",
  onLogout
}: {
  qaControlsAvailable: boolean;
  qaControlsKnown: boolean;
  isSuperadmin: boolean;
  restoredTarget: "seed" | "snapshot" | null;
  onQaRestored: (target: "seed" | "snapshot") => void;
  onQaClockChange: (businessDate: string) => void;
  isLoggingOut: boolean;
  logoutError?: string;
  onLogout: () => void;
}) {
  // The open section lives in the URL (/admin/<section>/...), so a reload or
  // Back/Forward keeps the admin on the same screen.
  const selectedNav = useAdminLocation().section;
  // Superadmin settings (document templates) are for superadmins only; the backend
  // refuses every action there for a regular admin (audit SECURITY-06).
  const visibleNavItems = navItems.filter(
    (item) => (item.id !== "qa" || qaControlsAvailable) && (item.id !== "settings" || isSuperadmin)
  );

  useEffect(() => {
    if (restoredTarget && selectedNav === "dashboard" && qaControlsAvailable) {
      navigateAdmin(adminHref("qa"), { replace: true });
    }
  }, [qaControlsAvailable, restoredTarget, selectedNav]);

  useEffect(() => {
    // Wait for the session before leaving /admin/qa, so a reload does not lose the route.
    if (qaControlsKnown && !qaControlsAvailable && selectedNav === "qa") {
      navigateAdmin(adminHref("dashboard"), { replace: true });
    }
  }, [qaControlsAvailable, qaControlsKnown, selectedNav]);

  useEffect(() => {
    if (qaControlsKnown && !isSuperadmin && selectedNav === "settings") {
      navigateAdmin(adminHref("dashboard"), { replace: true });
    }
  }, [isSuperadmin, qaControlsKnown, selectedNav]);

  return (
    <div className="admin-app">
      <aside className="admin-sidebar" aria-label="Admin console navigation">
        <div className="admin-brand">
          <span className="brand-mark">{platformName.slice(0, 1)}</span>
          <div className="col" style={{ gap: 0 }}>
            <strong>{platformName}</strong>
            <span>Admin console</span>
          </div>
        </div>
        <nav className="admin-nav">
          {visibleNavItems.map((item) => (
            <button
              aria-current={selectedNav === item.id ? "page" : undefined}
              className={selectedNav === item.id ? "active" : ""}
              key={item.id}
              onClick={() => openAdminSection(item.id)}
              type="button"
            >
              <Icon name={item.icon} size={16} />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="admin-sidebar-foot">
          <Chip dot={false} tone="ok">Admin session</Chip>
          <Button disabled={isLoggingOut} icon="logout" onClick={onLogout} size="sm" variant="ghost">
            {isLoggingOut ? "Signing out..." : "Sign out"}
          </Button>
        </div>
      </aside>
      <main className="admin-main">
        <header className="admin-topbar">
          <div>
            <p className="eyebrow">Internal operations</p>
            <h1>
              {selectedNav === "dashboard"
                ? "Admin operations"
                : navItems.find((item) => item.id === selectedNav)?.label ?? labelize(selectedNav)}
            </h1>
          </div>
          <div className="row gap-8 wrap">
            {isFixturePreview ? <Chip dot={false} tone="info">Preview data</Chip> : null}
            <Chip dot={false} tone="neutral">{operatorName}</Chip>
          </div>
        </header>
        {logoutError ? (
          <Banner
            actions={<Button disabled={isLoggingOut} size="sm" variant="primary" onClick={onLogout}>Retry sign out</Button>}
            tone="bad"
            title="Sign out failed"
          >
            {logoutError}
          </Banner>
        ) : null}
        {selectedNav === "dashboard" ? <AdminDashboard /> : null}
        {selectedNav === "tasks" ? <AdminTasksPanel /> : null}
        {selectedNav === "users" ? <UserAccountsPanel /> : null}
        {selectedNav === "compliance" ? <CompliancePanel /> : null}
        {selectedNav === "finance" ? <FinanceOpsPanel /> : null}
        {selectedNav === "loans" ? <LoansPanel /> : null}
        {selectedNav === "reports" ? <ReportsPanel /> : null}
        {selectedNav === "qa" && qaControlsAvailable ? <>
          {restoredTarget ? <Banner tone="ok" title="QA database restored">The {restoredTarget} and its saved clock were restored successfully.</Banner> : null}
          <QaDevModePanel onClockChange={onQaClockChange} onRestored={onQaRestored} />
        </> : null}
        {selectedNav === "settings" && isSuperadmin ? <SettingsPanel /> : null}
      </main>
    </div>
  );
}

function AdminDashboard() {
  const dashboardQuery = useAdminOperationsDashboardData();
  const dashboard = dashboardQuery.data;
  const [queueParam, setSelectedQueue] = useAdminParam("queue", "admin_tasks");
  const selectedQueue: QueueKey = queueDefinitions.some((definition) => definition.key === queueParam)
    ? (queueParam as QueueKey)
    : "admin_tasks";
  const [selectedItem, setSelectedItem] = useState<AdminDashboardQueueItem | null>(null);
  const [syncNotice, setSyncNotice] = useState("");
  const reconciliationTaskSync = useV1AdminOpsReconciliationBreakTasksSyncCreate();

  const selectedDefinition = queueDefinitions.find((definition) => definition.key === selectedQueue)!;
  const queueItems = dashboard?.queues[selectedQueue] ?? [];
  const allItems = useMemo(() => allQueueItems(dashboard?.queues), [dashboard]);
  const urgentItems = allItems.filter((item) => priorityTone(item.priority) === "bad");
  const highItems = allItems.filter((item) => ["urgent", "critical", "high"].includes(item.priority));
  const overdueItems = allItems.filter((item) => itemIsOverdue(item, dashboard?.as_of_date ?? "1970-01-01"));
  // "forced_withdrawals_requested" is a subset of "withdrawals_requested".
  const moneyOps = [
    "bank_operations_pending",
    "withdrawals_requested",
    "fx_settlement_deltas",
    "reconciliation_breaks"
  ].reduce((sum, key) => sum + queueCount(dashboard?.queues, key as QueueKey), 0);

  function syncReconciliationBreakTasks() {
    if (isFixturePreview) {
      setSyncNotice(
        "Preview mode: reconciliation task sync would create or reuse tasks for current break snapshots."
      );
      return;
    }
    reconciliationTaskSync.mutate(
      { data: { limit: 100 } },
      {
        onSuccess: (result) => {
          setSyncNotice(
            `Reconciliation tasks synced: ${result.created_count} created, ${result.existing_count} already existed.`
          );
          refetchLive(dashboardQuery.refetch);
        }
      }
    );
  }

  if (dashboardQuery.isLoading && !dashboard) {
    return (
      <div className="admin-content">
        <Card padded>
          <Empty icon="clock" title="Loading admin operations">
            Fetching the latest dashboard queues.
          </Empty>
        </Card>
      </div>
    );
  }

  if (dashboardQuery.error && !dashboard) {
    return (
      <div className="admin-content">
        <Banner
          actions={
            <Button icon="refresh" onClick={() => refetchLive(dashboardQuery.refetch)} size="sm" variant="primary">
              Retry
            </Button>
          }
          tone="bad"
          title="Could not load admin dashboard"
        >
          {errorMessage(dashboardQuery.error)}
        </Banner>
      </div>
    );
  }

  if (!dashboard) return null;

  return (
    <div className="admin-content">
      {isFixturePreview ? (
        <Banner tone="info" title="Preview admin data">
          These queues and amounts are dummy operations data for UI review. They are not platform records.
        </Banner>
      ) : null}
      <section className="admin-kpi-grid" aria-label="Operational summary">
        <Stat raw={String(allItems.length)} label="Open queue items" sub={`As of ${formatDateTime(dashboard.as_of)}`} />
        <Stat raw={String(highItems.length)} label="High priority" sub={`${urgentItems.length} urgent`} />
        <Stat raw={String(overdueItems.length)} label="Overdue SLA" sub={`Window ${dashboard.due_window_days} days`} />
        <Stat raw={String(moneyOps)} label="Finance actions" sub="Bank, FX, withdrawals, reconciliation" />
      </section>

      <div className="admin-dashboard-head">
        <div>
          <h2>Daily queues</h2>
          <p>Short operational queues for finance, compliance, marketplace and servicing work.</p>
        </div>
        <div className="row gap-8 wrap">
          {selectedQueue === "reconciliation_breaks" ? (
            <Button
              disabled={reconciliationTaskSync.isPending}
              icon="checkCircle"
              onClick={syncReconciliationBreakTasks}
              size="sm"
              variant="primary"
            >
              Create tasks
            </Button>
          ) : null}
          <Button icon="refresh" onClick={() => refetchLive(dashboardQuery.refetch)} size="sm">
            Refresh
          </Button>
        </div>
      </div>

      {syncNotice ? (
        <Banner tone="ok" title="Reconciliation task sync">
          {syncNotice}
        </Banner>
      ) : null}
      {reconciliationTaskSync.error ? (
        <Banner tone="bad" title="Could not sync reconciliation tasks">
          {errorMessage(reconciliationTaskSync.error)}
        </Banner>
      ) : null}

      <section className="admin-queue-layout">
        <Card className="admin-queue-tabs">
          <div className="admin-queue-tabs-head">Queues</div>
          {queueDefinitions.map((definition) => {
            const count = queueCount(dashboard.queues, definition.key);
            return (
              <button
                aria-label={`${definition.label}: ${count} open`}
                aria-selected={selectedQueue === definition.key}
                className={selectedQueue === definition.key ? "active" : ""}
                key={definition.key}
                onClick={() => setSelectedQueue(definition.key)}
                type="button"
              >
                <span>
                  <strong>{definition.shortLabel}</strong>
                  <small>{definition.group}</small>
                </span>
                <em>{count}</em>
              </button>
            );
          })}
        </Card>
        <Card className="admin-queue-panel">
          <div className="admin-panel-head">
            <div>
              <h3>{selectedDefinition.label}</h3>
              <p>{selectedDefinition.description}</p>
            </div>
            <Chip dot={false} tone={queueItems.length ? "info" : "neutral"}>
              {queueItems.length} open
            </Chip>
          </div>
          {queueItems.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Status</th>
                    <th>Priority</th>
                    <th>Due</th>
                    <th>Amount</th>
                    <th>Object</th>
                  </tr>
                </thead>
                <tbody>
                  {queueItems.map((item) => (
                    <tr
                      className={itemIsOverdue(item, dashboard.as_of_date) ? "is-overdue" : ""}
                      key={item.id}
                      onClick={() => setSelectedItem(item)}
                    >
                      <td>
                        <button className="admin-row-button" type="button">
                          <strong>{item.title}</strong>
                          <span>{item.kind}</span>
                        </button>
                      </td>
                      <td><Chip status={item.status} tone={statusTone(item.status)}>{labelize(item.status)}</Chip></td>
                      <td><Chip dot={false} tone={priorityTone(item.priority)}>{labelize(item.priority)}</Chip></td>
                      <td className="mono">{dueLabel(item)}</td>
                      <td>
                        {item.amount_minor === null ? (
                          <span className="muted">-</span>
                        ) : (
                          <Money amountMinor={item.amount_minor} currency={item.currency} />
                        )}
                      </td>
                      <td>
                        <span className="admin-object">{objectTypeLabel(item.object_type)}</span>
                        <span className="mono muted">{item.object_id}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="checkCircle" title="No items in this queue">
              The dashboard API did not return active work for this queue.
            </Empty>
          )}
        </Card>
      </section>

      <section className="admin-section">
        <div className="admin-dashboard-head">
          <div>
            <h2>Currency operations</h2>
            <p>Balance ageing, withdrawals, pending bank operations and unsettled FX by currency.</p>
          </div>
        </div>
        <Card>
          {dashboard.currency_summaries.length ? (
            <div className="table-wrap admin-table-wrap">
              <table className="admin-table admin-currency-table">
                <thead>
                  <tr>
                    <th>Currency</th>
                    <th>Available</th>
                    <th>Investable</th>
                    <th>Withdraw-only</th>
                    <th>Overdue</th>
                    <th>Frozen</th>
                    <th>Penalty</th>
                    <th>Pending withdrawals</th>
                    <th>Pending bank ops</th>
                    <th>FX unsettled</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.currency_summaries.map((summary) => (
                    <tr key={summary.currency}>
                      <td><Chip dot={false} tone="accent">{summary.currency}</Chip></td>
                      <td><Money amountMinor={summary.available_balance_minor} currency={summary.currency} /></td>
                      <td><Money amountMinor={summary.investable_available_minor} currency={summary.currency} /></td>
                      <td><Money amountMinor={summary.withdraw_only_available_minor} currency={summary.currency} /></td>
                      <td><Money amountMinor={summary.overdue_available_minor} currency={summary.currency} /></td>
                      <td><Money amountMinor={summary.frozen_available_minor} currency={summary.currency} /></td>
                      <td><Money amountMinor={summary.penalty_mode_available_minor} currency={summary.currency} /></td>
                      <td>
                        {/* pending_withdrawal_minor already includes forced withdrawals. */}
                        <Money amountMinor={summary.pending_withdrawal_minor} currency={summary.currency} />
                      </td>
                      <td><Money amountMinor={summary.pending_bank_operation_minor} currency={summary.currency} /></td>
                      <td>
                        <div className="col gap-4">
                          <span><span className="muted">Sold </span><Money amountMinor={summary.fx_unsettled_sold_minor} currency={summary.currency} /></span>
                          <span><span className="muted">Bought </span><Money amountMinor={summary.fx_unsettled_bought_minor} currency={summary.currency} /></span>
                          <span><span className="muted">Fee </span><Money amountMinor={summary.fx_unsettled_fee_minor} currency={summary.currency} /></span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty icon="balance" title="No currency summaries">
              Currency-level operational balances will appear after the backend returns dashboard data.
            </Empty>
          )}
        </Card>
      </section>

      {selectedItem ? (
        <AdminQueueDrawer
          item={selectedItem}
          onClose={() => setSelectedItem(null)}
          queueLabel={selectedDefinition.label}
        />
      ) : null}
    </div>
  );
}

export function AdminQueueDrawer({
  item,
  onClose,
  queueLabel
}: {
  item: AdminDashboardQueueItem;
  onClose: () => void;
  queueLabel: string;
}) {
  const metadata = metadataEntries(item.metadata);
  const queryClient = useQueryClient();
  const isWithdrawal = isWithdrawalQueueItem(item);
  const details = (item.metadata ?? {}) as Record<string, unknown>;
  const text = (key: string) => (typeof details[key] === "string" ? (details[key] as string) : "");
  const isForced = details.is_forced === true;
  const revokedNote = text("destination_revoked");

  return (
    <Modal drawer title={item.title} onClose={onClose}>
      <div className="admin-drawer-body">
        <div className="row gap-8 wrap">
          <Chip dot={false} tone="neutral">{queueLabel}</Chip>
          <Chip status={item.status} tone={statusTone(item.status)}>{labelize(item.status)}</Chip>
          <Chip dot={false} tone={priorityTone(item.priority)}>{labelize(item.priority)}</Chip>
          {isWithdrawal && isForced ? <Chip dot={false} tone="warn">Forced return</Chip> : null}
        </div>
        {isWithdrawal && revokedNote ? (
          <Banner tone="bad" title="Destination IBAN revoked">
            {revokedNote}. Do not pay this out. Cancel the withdrawal: the money goes back to the investor&apos;s balance.
          </Banner>
        ) : null}
        {isWithdrawal ? (
          <div className="admin-detail-grid" data-testid="withdrawal-destination">
            <ReviewRow label="Owner" value={[text("investor_name"), text("investor_email")].filter(Boolean).join(" · ") || text("investor_user_id") || "-"} />
            <ReviewRow label="Investor reference" value={text("investor_reference") || "-"} />
            <ReviewRow label="Destination IBAN" value={<span className="mono">{text("destination_iban") || "-"}</span>} />
            <ReviewRow label="Account name" value={text("destination_account_name") || "-"} />
            {isForced ? <ReviewRow label="Why this IBAN" value={text("destination_reason") || "-"} /> : null}
          </div>
        ) : null}
        <div className="admin-detail-grid">
          <ReviewRow label="Kind" value={item.kind} />
          <ReviewRow label="Object" value={`${objectTypeLabel(item.object_type)} / ${item.object_id}`} />
          <ReviewRow label="Due" value={dueLabel(item)} />
          <ReviewRow
            label="Amount"
            value={
              item.amount_minor === null ? (
                "-"
              ) : (
                <Money amountMinor={item.amount_minor} currency={item.currency} />
              )
            }
          />
        </div>
        {isWithdrawal ? null : <div>
          <h4>Metadata</h4>
          {metadata.length ? (
            <div className="admin-meta">
              {metadata.map((entry) => (
                <ReviewRow key={entry.key} label={labelize(entry.key)} value={entry.value} />
              ))}
            </div>
          ) : (
            <p className="muted">No metadata returned for this dashboard item.</p>
          )}
        </div>}
        {isWithdrawal ? (
          <div className="admin-drawer-action">
            <h4>Execute or cancel withdrawal</h4>
            <p className="muted">
              Finalize only after the external bank payment has executed. Cancel before execution to release the reserved balance.
            </p>
            <WithdrawalExecutionForm
              allowLookup={false}
              initialWithdrawalId={item.object_id}
              onCompleted={() => void queryClient.invalidateQueries()}
            />
          </div>
        ) : null}
      </div>
    </Modal>
  );
}

function ReviewRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="admin-review-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
