import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  // Local development remains frictionless; production must be protected.
  if (process.env.NODE_ENV !== "production") {
    return NextResponse.next();
  }

  const expectedUser = process.env.WORKSPACE_USERNAME;
  const expectedPassword = process.env.WORKSPACE_PASSWORD;

  if (!expectedUser || !expectedPassword) {
    return new NextResponse("GraphMind workspace authentication is not configured.", {
      status: 503,
    });
  }

  const authorization = request.headers.get("authorization") || "";
  const [scheme, encoded] = authorization.split(" ", 2);

  if (scheme === "Basic" && encoded) {
    try {
      const decoded = atob(encoded);
      const separator = decoded.indexOf(":");
      const username = separator >= 0 ? decoded.slice(0, separator) : "";
      const password = separator >= 0 ? decoded.slice(separator + 1) : "";

      if (username === expectedUser && password === expectedPassword) {
        return NextResponse.next();
      }
    } catch {
      // Invalid base64 credentials are treated as an unauthenticated request.
    }
  }

  return new NextResponse("Authentication required.", {
    status: 401,
    headers: {
      "WWW-Authenticate": 'Basic realm="GraphMind Workspace", charset="UTF-8"',
      "Cache-Control": "no-store",
    },
  });
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
