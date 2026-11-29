/**
 * Screens that still run on preview (mock) data. The "Preview data" badge shows only here.
 * Remove a route when its screen moves to the real API.
 */
export const PREVIEW_ROUTES = ["/today", "/todos", "/memory", "/approvals", "/activity"] as const;

export function isPreviewRoute(pathname: string): boolean {
  return PREVIEW_ROUTES.some((r) => pathname === r || pathname.startsWith(`${r}/`));
}
