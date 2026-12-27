import type { Metadata } from "next";
import Link from "next/link";
import { Name } from "@/components/Emblem";

export const metadata: Metadata = { title: "Página não encontrada" };

export default function NotFound() {
  return (
    <main className="lost">
      <Name />
      <h1>Esta página não existe</h1>
      <p>O endereço pode ter mudado ou estar incompleto.</p>
      <Link href="/">Ir para o painel</Link>
    </main>
  );
}
