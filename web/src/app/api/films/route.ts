import { loadFilms } from "@/lib/server";

export const dynamic = "force-dynamic";
/** The floods of one gauge, hour by hour. The one of today grows at every run, so nothing is kept for longer than the river of now is. */
export async function GET(request: Request) {
  const gauge = new URL(request.url).searchParams.get("gauge") ?? "";
  if (!/^\d{8}$/.test(gauge)) return Response.json([], { status: 400 });
  return Response.json(await loadFilms(gauge), { headers: { "Cache-Control": "public, max-age=0, s-maxage=300" } });
}
