// The signed-in account: who it is, signing in and out. Signing in stores a session
// token in this browser; every request then sends it (see api.ts).

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { api, getSession, setSession } from "./api";
import { prefs } from "./prefs";
import type { Account } from "./types";

/** The signed-in account, or null when signed out or the session has expired. */
export function useAccount(): { account: Account | null; loading: boolean } {
  const session = getSession();
  const me = useQuery({
    queryKey: ["me", session], enabled: !!session, retry: false, staleTime: 60_000,
    queryFn: async () => {
      try {
        const account = await api.me();
        prefs.setTimezone(account.timezone);
        return account;
      } catch {
        setSession("");          // expired or removed: forget it
        prefs.setTimezone(null);
        return null;
      }
    },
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
