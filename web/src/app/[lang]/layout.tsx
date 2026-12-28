import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Inter } from "next/font/google";
import { notFound } from "next/navigation";
import "maplibre-gl/dist/maplibre-gl.css";
import { Speaks } from "@/components/Say";
import { isLang, LANGS, speak } from "@/lib/say";
import "../globals.css";

const text = Inter({ subsets: ["latin", "latin-ext"], variable: "--font" });
/** Numbers and short labels: what comes from an instrument. */
const mono = IBM_Plex_Mono({ subsets: ["latin", "latin-ext"], weight: ["300", "400", "500"], variable: "--mono" });
type Props = { params: Promise<{ lang: string }> };

export const generateStaticParams = () => LANGS.map((lang) => ({ lang }));

const title = "Flood Watch RS";
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params, { t } = speak(isLang(lang) ? lang : "en");
  const description = t("Nível dos rios do Rio Grande do Sul, previsão de até 48 horas e o que a água alcança em cada cidade. Não substitui a Defesa Civil.", "River levels in Rio Grande do Sul, Brazil, forecasts up to 48 hours ahead and what the water reaches in each town. It does not replace the alerts of Defesa Civil.");
  return {
    metadataBase: new URL("https://flood-watch-rs.vercel.app"),
    title,
    description,
    // The plain address answers in Portuguese to whoever asks for no language, as search engines do, so English is found at its own.
    alternates: { canonical: t("/", "/en"), languages: { "pt-BR": "/", en: "/en", "x-default": "/" } },
    openGraph: { title, description, url: t("/", "/en"), siteName: title, locale: t("pt_BR", "en_GB"), type: "website", images: [{ url: "/opengraph-image.jpg", width: 1200, height: 630, alt: t("Rio Grande do Sul em relevo, feito de fios brancos sobre preto, com uma mancha de inundação contornada em âmbar", "Rio Grande do Sul in relief, made of white threads on black, with a flooded area outlined in amber") }] },
    twitter: { card: "summary_large_image" },
    // It is a study: whoever looks for help in a flood has to find the Defesa Civil first, and not this page.
    robots: { index: false },
    // The page is already dark; this keeps the Dark Reader extension from recolouring it.
    other: { "darkreader-lock": "true" },
  };
}
export const viewport: Viewport = { themeColor: "#0b0d0f", colorScheme: "dark" };

export default async function Layout({ children, params }: Props & { children: React.ReactNode }) {
  const { lang } = await params; if (!isLang(lang)) notFound();
  return <html lang={lang === "pt" ? "pt-BR" : "en"} className={`${text.variable} ${mono.variable}`}><body><Speaks first={lang}>{children}</Speaks></body></html>;
}
