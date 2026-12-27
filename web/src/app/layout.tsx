import type { Metadata, Viewport } from "next";
import { Bitter, Doto, Geist, Geist_Mono } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";

// Great numbers are lights, titles are a thin slab, labels are monospaced, and everything that is read is Geist.
const text = Geist({ subsets: ["latin", "latin-ext"], variable: "--font" });
const show = Bitter({ subsets: ["latin", "latin-ext"], variable: "--show" });
const mono = Geist_Mono({ subsets: ["latin", "latin-ext"], variable: "--mono" });
const dots = Doto({ subsets: ["latin"], axes: ["ROND"], variable: "--dots" });

export const metadata: Metadata = {
  title: "Enchentes RS",
  description: "Nível dos rios do Rio Grande do Sul, previsão de até 48 horas e o que a água alcança em cada cidade. Não substitui a Defesa Civil.",
  robots: { index: false },
};
export const viewport: Viewport = { themeColor: "#000000", colorScheme: "dark" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="pt-BR" className={[text, show, mono, dots].map((f) => f.variable).join(" ")}><body>{children}</body></html>;
}
