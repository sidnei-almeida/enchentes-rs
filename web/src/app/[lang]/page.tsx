import { Dashboard } from "@/components/Dashboard";
import { load } from "@/lib/server";

export const revalidate = 300;
/** There are two languages, and nothing else to keep ready here. */
export const dynamicParams = false;

export default async function Page() {
  return <Dashboard first={await load()} />;
}
