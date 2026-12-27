import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Inter } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";

const text = Inter({ subsets: ["latin", "latin-ext"], variable: "--font" });
/** Numbers and short labels: what comes from an instrument. */
const mono = IBM_Plex_Mono({ subsets: ["latin", "latin-ext"], weight: ["300", "400", "500"], variable: "--mono" });

const title = "Enchentes RS", description = "Nível dos rios do Rio Grande do Sul, previsão de até 48 horas e o que a água alcança em cada cidade. Não substitui a Defesa Civil.";
export const metadata: Metadata = {
  metadataBase: new URL("https://painel-enchentes-rs.vercel.app"),
  title,
  description,
  openGraph: { title, description, url: "/", siteName: title, locale: "pt_BR", type: "website" },
  // It is a study: whoever looks for help in a flood has to find the Defesa Civil first, and not this page.
  robots: { index: false },
  // The page is already dark; this keeps the Dark Reader extension from recolouring it.
  other: { "darkreader-lock": "true" },
};
export const viewport: Viewport = { themeColor: "#0b0d0f", colorScheme: "dark" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="pt-BR" className={`${text.variable} ${mono.variable}`}><body>{children}</body></html>;
}
