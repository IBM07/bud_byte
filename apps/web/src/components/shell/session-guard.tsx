import { redirect } from "next/navigation";

import { getMe } from "@/lib/data";

import { TimezoneSync } from "./timezone-sync";

/**
 * Sends visitors whose session expired (cookie present, API says 401) back to sign in, and
 * keeps the account's time zone in step with the browser's. An unreachable API is not treated
 * as "signed out": screens show their own error.
 */
export async function SessionGuard() {
  let me;
  try {
    me = await getMe();
  } catch {
    return null;
  }
  if (!me) redirect("/sign-in?expired=1");
  return <TimezoneSync saved={me.timezone} confirmed={me.timezone_confirmed} />;
}
