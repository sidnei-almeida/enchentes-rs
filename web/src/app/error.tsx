"use client";

import { Name } from "@/components/Emblem";

export default function Failed({ reset }: { reset: () => void }) {
  return (
    <main className="lost">
      <Name />
      <h1>O painel não abriu</h1>
      <p>Não foi possível ler os rios agora. Isso não quer dizer que está tudo calmo: em perigo, ligue <b>199</b>, a Defesa Civil.</p>
      <button type="button" onClick={reset}>Tentar de novo</button>
    </main>
  );
}
