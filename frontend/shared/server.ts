import { NextRequest, NextResponse } from "next/server"

type Role = "DOCTOR" | "PATIENT"
const gateway = process.env.BRAINED_API_URL ?? "http://127.0.0.1:8080/api/v1"
const tokenUrl = process.env.BRAINED_TOKEN_URL ??
  "http://localhost:8180/realms/brained/protocol/openid-connect/token"
const cookieName = (role: Role) => `brained_${role.toLowerCase()}`
const failure = (status: number) => new NextResponse(null, { status })

function fromPortal(request: NextRequest) {
  const host = request.headers.get("host")
  return host !== null && request.headers.get("origin") === `${request.nextUrl.protocol}//${host}`
}

export function makeSessionRoutes(role: Role) {
  return {
    async POST(request: NextRequest) {
      if (!fromPortal(request)) return failure(403)

      try {
        const { username, password } = await request.json()
        if (typeof username !== "string" || typeof password !== "string") {
          return failure(400)
        }
        const body = new URLSearchParams({
          client_id: "brained-local",
          grant_type: "password",
          username,
          password,
        })
        const response = await fetch(tokenUrl, { method: "POST", body, cache: "no-store" })
        if (!response.ok) return failure(response.status >= 500 ? 502 : 401)

        const { access_token, expires_in } = await response.json()
        const payload = JSON.parse(Buffer.from(access_token.split(".")[1], "base64url").toString())
        const roles = payload.realm_access?.roles
        if (!roles?.includes(role) || roles.includes("ADMIN")) return failure(403)

        const session = failure(204)
        session.cookies.set(cookieName(role), access_token, {
          httpOnly: true,
          sameSite: "strict",
          secure: request.nextUrl.protocol === "https:",
          path: "/api",
          maxAge: expires_in,
        })
        return session
      } catch {
        return failure(502)
      }
    },
    DELETE(request: NextRequest) {
      if (!fromPortal(request)) return failure(403)
      const response = failure(204)
      response.cookies.set(cookieName(role), "", { path: "/api", maxAge: 0 })
      return response
    },
  }
}

export function makeProxy(role: Role) {
  return async (request: NextRequest, context: { params: Promise<{ segments: string[] }> }) => {
    if (request.method !== "GET" && !fromPortal(request)) return failure(403)
    const token = request.cookies.get(cookieName(role))?.value
    if (!token) return failure(401)

    const { segments } = await context.params
    if (!["patients", "exams", "analyses"].includes(segments[0]) ||
        segments.some((part) => part === "." || part === "..")) {
      return failure(404)
    }
    const endpoint = `${gateway}/${segments.map(encodeURIComponent).join("/")}${request.nextUrl.search}`
    const headers = new Headers({ Authorization: `Bearer ${token}` })
    const contentType = request.headers.get("content-type")
    if (contentType) headers.set("Content-Type", contentType)

    try {
      const upstream = await fetch(endpoint, {
        method: request.method,
        headers,
        body: request.method === "POST" ? await request.arrayBuffer() : undefined,
        cache: "no-store",
        redirect: "error",
      })
      const responseHeaders = new Headers({ "Cache-Control": "no-store" })
      const upstreamType = upstream.headers.get("content-type")
      if (upstreamType) responseHeaders.set("Content-Type", upstreamType)
      return new Response(upstream.body, { status: upstream.status, headers: responseHeaders })
    } catch {
      return failure(502)
    }
  }
}
