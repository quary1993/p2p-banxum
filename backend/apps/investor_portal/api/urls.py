from __future__ import annotations

from django.urls import path

from backend.apps.investor_portal.api.views import (
    InvestorActivityView,
    InvestorBalancesView,
    InvestorDashboardView,
    InvestorDepositInstructionsView,
    InvestorDocumentDownloadView,
    InvestorDocumentsView,
    InvestorFxHistoryView,
    InvestorNotificationReadView,
    InvestorNotificationsClearView,
    InvestorNotificationsReadAllView,
    InvestorNotificationsView,
    InvestorPortalFeaturesView,
    InvestorPortfolioView,
    InvestorPrimaryOrdersView,
    InvestorReportDownloadView,
    InvestorReportSummaryView,
    InvestorReportsView,
    InvestorSecondaryMarketActivityView,
    InvestorSupportRequestView,
    InvestorTransactionsExportView,
    InvestorTransactionsView,
)

urlpatterns = [
    path(
        "support-requests/",
        InvestorSupportRequestView.as_view(),
        name="investor-portal-support-requests",
    ),
    path("dashboard/", InvestorDashboardView.as_view(), name="investor-portal-dashboard"),
    path("balances/", InvestorBalancesView.as_view(), name="investor-portal-balances"),
    path(
        "deposit-instructions/",
        InvestorDepositInstructionsView.as_view(),
        name="investor-portal-deposit-instructions",
    ),
    path("documents/", InvestorDocumentsView.as_view(), name="investor-portal-documents"),
    path(
        "documents/download/",
        InvestorDocumentDownloadView.as_view(),
        name="investor-portal-document-download",
    ),
    path(
        "notifications/",
        InvestorNotificationsView.as_view(),
        name="investor-portal-notifications",
    ),
    path(
        "notifications/read-all/",
        InvestorNotificationsReadAllView.as_view(),
        name="investor-portal-notifications-read-all",
    ),
    path(
        "notifications/clear/",
        InvestorNotificationsClearView.as_view(),
        name="investor-portal-notifications-clear",
    ),
    path(
        "notifications/<str:notification_id>/read/",
        InvestorNotificationReadView.as_view(),
        name="investor-portal-notification-read",
    ),
    path("portfolio/", InvestorPortfolioView.as_view(), name="investor-portal-portfolio"),
    path("activity/", InvestorActivityView.as_view(), name="investor-portal-activity"),
    path("reports/", InvestorReportsView.as_view(), name="investor-portal-reports"),
    path(
        "reports/summary/",
        InvestorReportSummaryView.as_view(),
        name="investor-portal-report-summary",
    ),
    path(
        "reports/<uuid:report_id>/download/",
        InvestorReportDownloadView.as_view(),
        name="investor-portal-report-download",
    ),
    path(
        "transactions/", InvestorTransactionsView.as_view(), name="investor-portal-transactions"
    ),
    path(
        "transactions/export/",
        InvestorTransactionsExportView.as_view(),
        name="investor-portal-transactions-export",
    ),
    path("primary-orders/", InvestorPrimaryOrdersView.as_view(), name="investor-portal-orders"),
    path(
        "secondary-market/",
        InvestorSecondaryMarketActivityView.as_view(),
        name="investor-portal-secondary-market",
    ),
    path("fx/", InvestorFxHistoryView.as_view(), name="investor-portal-fx"),
    path("features/", InvestorPortalFeaturesView.as_view(), name="investor-portal-features"),
]
