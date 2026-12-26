import { Dashboard } from "@/components/Dashboard";
import { load } from "@/lib/server";

export const revalidate = 300;

export default async function Page() {
  return <Dashboard first={await load()} />;
}
