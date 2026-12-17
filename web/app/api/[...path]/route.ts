import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const routes = new Set(["health", "catalog", "day", "results/default", "results/experiments", "results/seeds", "plots/learning-curves", "plots/experiment"]);

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const path = (await context.params).path.join("/");
  if (!routes.has(path)) return Response.json({ detail: "Unknown resource." }, { status: 404 });
  const base = process.env.PYTHON_API_URL || "http://127.0.0.1:8000";
  const url = new URL(path, `${base.replace(/\/$/, "")}/`);
  if (path === "day") {
    for (const key of ["date", "penalty", "seed"]) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) url.searchParams.set(key, value);
    }
  }
  try {
    const upstream = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(30000) });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: { "Content-Type": upstream.headers.get("content-type") || "application/json", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" },
    });
  } catch {
    return Response.json({ detail: "The Python service is unavailable. Start the API on port 8000, then try again." }, { status: 503 });
  }
}
