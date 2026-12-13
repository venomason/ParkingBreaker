import { NextResponse, type NextRequest } from "next/server";

// Next 16 renamed the middleware convention to `proxy`. This file must export a
// function named `proxy` (or a default); anything else fails the build.
//
// The focused front end is opt-in. With PB_FOCUSED_UI unset or 0 every request
// passes through untouched, so the existing journey keeps serving `/` and every
// existing spec keeps exercising the same markup.
//
// The matcher keeps this off `/api/:path*` entirely. The webhook and worker
// routes under /api are audited separately and must never be rewritten.
export const config = {
  matcher: ["/", "/intake", "/start"],
};

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // `/start` is an internal target. When the flag is off it must not be
  // reachable as a public URL, so it is refused here rather than relying on the
  // page to hide itself. The page layout also refuses, because a direct request
  // that never reaches the proxy would otherwise render the focused shell.
  if (process.env.PB_FOCUSED_UI !== "1") {
    if (pathname === "/start") return new NextResponse(null, { status: 404 });
    return NextResponse.next();
  }

  if (pathname !== "/" && pathname !== "/intake") return NextResponse.next();

  // Clone the request URL and swap only the pathname. Rebuilding the URL with
  // `new URL("/start", request.url)` would silently drop the query string, and
  // `?w=<workspace_id>` is how a returning customer opens their private appeal.
  const url = request.nextUrl.clone();
  url.pathname = "/start";

  // A rewrite, not a redirect: the browser keeps showing the original URL, and
  // the focused route is served from the same address the legacy journey used.
  return NextResponse.rewrite(url);
}
