import type { ReactNode } from "react";
import { createBrowserRouter, Navigate } from "react-router-dom";

import { AppLayout } from "@/components/layout/AppLayout";
import type { GuardedPath } from "@/features/auth/permissions";
import { RequireAuth } from "@/features/auth/RequireAuth";
import { RequirePermission } from "@/features/auth/RequirePermission";
import { AcceptInvitePage } from "@/features/auth/AcceptInvitePage";
import { AccountPage } from "@/features/auth/AccountPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { ResetPasswordPage } from "@/features/auth/ResetPasswordPage";
import { VerifyEmailPage } from "@/features/auth/VerifyEmailPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { ItemsListPage } from "@/features/items/ItemsListPage";
import { ItemDetailPage } from "@/features/items/ItemDetailPage";
import { ItemFormPage } from "@/features/items/ItemFormPage";
import { RenewItemPage } from "@/features/items/RenewItemPage";
import { CalendarPage } from "@/features/calendar/CalendarPage";
import { NotificationsPage } from "@/features/notifications/NotificationsPage";
import { TeamPage } from "@/features/team/TeamPage";
import { LocationsPage } from "@/features/locations/LocationsPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { AuditLogPage } from "@/features/audit/AuditLogPage";
import { ImportExportPage } from "@/features/import-export/ImportExportPage";
import { OnboardingPage } from "@/features/onboarding/OnboardingPage";

const guard = (page: GuardedPath, element: ReactNode) => (
  <RequirePermission page={page}>{element}</RequirePermission>
);

// Screens map 1:1 to PRD §12.1 "Key screens".
export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  { path: "/verify-email", element: <VerifyEmailPage /> },
  { path: "/accept-invite", element: <AcceptInvitePage /> },
  {
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      { path: "/account", element: <AccountPage /> },
      { path: "/onboarding", element: guard("/onboarding", <OnboardingPage />) },
      { path: "/dashboard", element: <DashboardPage /> },
      { path: "/items", element: <ItemsListPage /> },
      { path: "/items/new", element: guard("/items/new", <ItemFormPage />) },
      { path: "/items/:itemId", element: <ItemDetailPage /> },
      { path: "/items/:itemId/edit", element: <ItemFormPage /> },
      { path: "/items/:itemId/renew", element: <RenewItemPage /> },
      { path: "/calendar", element: <CalendarPage /> },
      { path: "/notifications", element: <NotificationsPage /> },
      { path: "/team", element: guard("/team", <TeamPage />) },
      { path: "/locations", element: guard("/locations", <LocationsPage />) },
      { path: "/settings", element: guard("/settings", <SettingsPage />) },
      { path: "/audit", element: guard("/audit", <AuditLogPage />) },
      { path: "/import-export", element: guard("/import-export", <ImportExportPage />) },
    ],
  },
]);
