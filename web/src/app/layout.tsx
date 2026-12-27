import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Inter } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";

const text = Inter({ subsets: ["latin", "latin-ext"], variable: "--font" });
/** Numbers and short labels: what comes from an instrument. */
const mono = IBM_Plex_Mono({ subsets: ["latin", "latin-ext"], weight: ["300", "400", "500"], variable: "--mono" });

export const metadata: Metadata = {
  title: "Enchentes RS",
  description: "Nível dos rios do Rio Grande do Sul, previsão de até 48 horas e o que a água alcança em cada cidade. Não substitui a Defesa Civil.",
  robots: { index: false },
};
export const viewport: Viewport = { themeColor: "#0b0d0f", colorScheme: "dark" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="pt-BR" className={`${text.variable} ${mono.variable}`}><body>{children}</body></html>;
}
