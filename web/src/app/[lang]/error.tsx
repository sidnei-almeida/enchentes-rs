"use client";

import { Name } from "@/components/Emblem";
import { useSay } from "@/components/Say";

export default function Failed({ reset }: { reset: () => void }) {
  const { t } = useSay();
  return (
    <main className="lost">
      <Name />
      <h1>{t("O painel não abriu", "The dashboard did not open")}</h1>
      <p>{t("Não foi possível ler os rios agora. Isso não quer dizer que está tudo calmo: em perigo, ligue", "The rivers could not be read right now. That does not mean all is calm: in danger in Brazil, call")} <b>199</b>, {t("a Defesa Civil.", "the civil defence.")}</p>
      <button type="button" onClick={reset}>{t("Tentar de novo", "Try again")}</button>
    </main>
  );
}
