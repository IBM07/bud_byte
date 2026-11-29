import { redirect } from "next/navigation";

import { getMe } from "@/lib/data";

/**
 * Sends visitors whose session expired (cookie present, API says 401) back to sign in.
 * Renders nothing. An unreachable API is not treated as "signed out": screens show their own error.
 */
export async function SessionGuard() {
  let me;
  try {
    me = await getMe();
  } catch {
    return null;
  }
  if (!me) redirect("/sign-in?expired=1");
  return null;
}
