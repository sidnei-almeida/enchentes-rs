import type { Metadata, Viewport } from "next";
import { Red_Hat_Display, Red_Hat_Text } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";

const text = Red_Hat_Text({ subsets: ["latin", "latin-ext"], variable: "--font" });
/** Titles and the great numbers, in light weights. */
const show = Red_Hat_Display({ subsets: ["latin", "latin-ext"], variable: "--show" });

export const metadata: Metadata = {
  title: "Enchentes RS",
  description: "Nível dos rios do Rio Grande do Sul, previsão de até 48 horas e o que a água alcança em cada cidade. Não substitui a Defesa Civil.",
  robots: { index: false },
};
export const viewport: Viewport = { themeColor: "#0b0b0c", colorScheme: "dark" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="pt-BR" className={`${text.variable} ${show.variable}`}><body>{children}</body></html>;
}
