import { load } from "@/lib/server";

// Kept for five minutes at most and never served older than that: whoever asks after hours waits for the river of now.
export const dynamic = "force-dynamic";
export const GET = async () => Response.json(await load(), { headers: { "Cache-Control": "public, max-age=0, s-maxage=300" } });
