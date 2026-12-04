// IP of Webby-Soft SRL.
import { createContext, useContext } from "react";

/**
 * The signed-in admin (QA 2026-12-04: "Assign to me" in a task). AdminApp gives the user of
 * /auth/me; a panel rendered alone (a test) has no user, and then shows no "Assign to me".
 */
export type AdminSessionUser = { id: string; name: string };

export const AdminSessionUserContext = createContext<AdminSessionUser | null>(null);

export function useAdminSessionUser() {
  return useContext(AdminSessionUserContext);
}
