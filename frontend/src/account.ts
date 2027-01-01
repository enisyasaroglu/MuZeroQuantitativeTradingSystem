// The signed-in account: who it is, signing in and out. Signing in stores a session
// token in this browser; every request then sends it (see api.ts).

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, getSession, setSession } from "./api";
import { prefs } from "./prefs";
import type { Account } from "./types";

/** Who the saved session belongs to, or null if the server no longer accepts it. */
export async function loadAccount(): Promise<Account | null> {
  try {
    const account = await api.me();
    prefs.setTimezone(account.timezone);
    return account;
  } catch (error) {
    // Any other failure (the server is busy or restarting) says nothing about the session: keep it.
    if (!(error instanceof ApiError && (error.status === 401 || error.status === 403))) throw error;
    setSession("");          // expired or removed: forget it
    prefs.setTimezone(null);
    return null;
  }
}

/** The signed-in account, or null when signed out or the session has expired. */
export function useAccount(): { account: Account | null; loading: boolean } {
  const session = getSession();
  const me = useQuery({
    queryKey: ["me", session], enabled: !!session, retry: false, staleTime: 60_000,
    queryFn: loadAccount,
  });
  return { account: me.data ?? null, loading: !!session && me.isLoading };
}

export function useSignIn() {
  const client = useQueryClient();
  return async (username: string, password: string) => {
    const { token, user } = await api.login(username, password);
    setSession(token);
    prefs.setTimezone(user.timezone);
    await client.invalidateQueries();
  };
}

export function useSignOut() {
  const client = useQueryClient();
  return async () => {
    try { await api.logout(); } catch { /* already ended */ }
    setSession("");
    prefs.setTimezone(null);
    await client.invalidateQueries();
  };
}
