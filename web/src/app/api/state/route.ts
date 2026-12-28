import { after } from "next/server";
import { refresh } from "@/lib/ana";
import { contactOf, OVERDUE } from "@/lib/risk";
import { load } from "@/lib/server";

export const dynamic = "force-dynamic";
export const maxDuration = 60;
/** Kept for five minutes at most and never served older than that: whoever asks after hours waits for the river of now.
 * When the readings are overdue the answer goes out as it is, the site asks ANA behind it, and the next question finds them. */
export async function GET() {
  const state = await load(), late = state.read - contactOf(state.places) > OVERDUE;
  if (late) after(() => refresh().catch((error) => console.error("the readings did not come", error)));
  return Response.json(state, { headers: { "Cache-Control": `public, max-age=0, s-maxage=${late ? 15 : 300}` } });
}
