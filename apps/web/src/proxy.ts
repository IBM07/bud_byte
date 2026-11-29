import { NextResponse, type NextRequest } from "next/server";

/**
 * Session guard (Next 16 "proxy", formerly middleware). It only checks that the `bb_session`
 * cookie exists, to avoid a flash of the app for signed-out visitors. The API is the real
 * authority: an expired or revoked cookie gets a 401 there and the pages redirect to
 * /sign-in?expired=1 (which is why that URL is exempt from the signed-in redirect below).
 */
export function proxy(request: NextRequest) {
  const { pathname, search, searchParams } = request.nextUrl;
  const signedIn = request.cookies.has("bb_session");

  if (pathname === "/sign-in") {
    if (signedIn && !searchParams.has("expired")) {
      return NextResponse.redirect(new URL("/today", request.url));
    }
    return NextResponse.next();
  }

  if (!signedIn) {
    const url = new URL("/sign-in", request.url);
    url.searchParams.set("next", `${pathname}${search}`);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

// Everything else (/, /status, assets, /api rewrites) stays public.
export const config = {
  matcher: [
    "/sign-in",
    "/onboarding/:path*",
    "/today/:path*",
    "/chat/:path*",
    "/todos/:path*",
    "/memory/:path*",
    "/approvals/:path*",
    "/activity/:path*",
    "/settings/:path*",
  ],
};
