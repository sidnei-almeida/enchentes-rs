import { loadPass } from "@/lib/server";

export const dynamic = "force-dynamic";
/** The water that the radar saw over a place in one pass, as a shape for the map. A pass never changes. */
export async function GET(request: Request) {
  const asked = new URL(request.url).searchParams, slug = asked.get("place") ?? "", at = Number(asked.get("at"));
  if (!/^[a-z-]{3,40}$/.test(slug) || !Number.isSafeInteger(at) || at <= 0) return Response.json({ grid: 5, packed: [] }, { status: 400 });
  const shape = await loadPass(slug, at);
  return shape ? new Response(shape, { headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=3600, s-maxage=604800" } }) : Response.json({ grid: 5, packed: [] }, { status: 404 });
}
