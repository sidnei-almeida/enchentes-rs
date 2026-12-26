import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";

const archivo = Archivo({ subsets: ["latin", "latin-ext"], axes: ["wdth"], variable: "--font" });

export const metadata: Metadata = {
  title: "Enchentes RS",
  description: "Nível dos rios do Rio Grande do Sul, previsão de até 48 horas e o que a água alcança em cada cidade. Não substitui a Defesa Civil.",
  robots: { index: false },
};
export const viewport: Viewport = { themeColor: "#0c1114", colorScheme: "dark" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="pt-BR" className={archivo.variable}><body>{children}</body></html>;
}
