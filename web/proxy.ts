import { NextResponse } from "next/server";

// Next 16 renamed the middleware convention to `proxy`. This file must export a
// function named `proxy` (or a default); anything else fails the build.
//
// The focused front end is opt-in. With PB_FOCUSED_UI unset or 0 every request
// passes through untouched, so the existing journey keeps serving `/` and every
// existing spec keeps exercising the same markup.
const FOCUSED_PATHS = new Set(["/", "/intake"]);

export function proxy(request: NextRequestLike) {
  if (process.env.PB_FOCUSED_UI !== "1") return NextResponse.next();

  const { pathname } = new URL(request.url);
  if (!FOCUSED_PATHS.has(pathname)) return NextResponse.next();

  // A rewrite, not a redirect: the browser keeps showing `/`, and the focused
  // route is served from the same URL the legacy journey used.
  return NextResponse.rewrite(new URL("/start", request.url));
}

// Only the `url` property is read above; the proxy receives the full
// NextRequest at runtime. Declaring the narrow shape keeps this file
// testable without importing the server request type into a client bundle.
interface NextRequestLike {
  readonly url: string;
}
