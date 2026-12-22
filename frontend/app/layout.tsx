import type { Metadata, Viewport } from "next";
import { Anek_Devanagari, Anek_Latin, Hepta_Slab } from "next/font/google";
import "./globals.css";

const display = Hepta_Slab({ subsets: ["latin"], variable: "--font-hepta" });
// One family in two scripts, so a reply in Hindi does not fall back to another design.
const text = Anek_Latin({ subsets: ["latin"], axes: ["wdth"], variable: "--font-anek" });
const hindi = Anek_Devanagari({ subsets: ["devanagari"], variable: "--font-anek-hindi" });

export const metadata: Metadata = {
  title: { default: "Twiggy Genie", template: "%s · Twiggy Genie" },
  description: "Tell Genie what you feel like eating, in English or Hinglish, and order it.",
};
export const viewport: Viewport = { themeColor: "#fff4e6" };

/** Runs before the first paint, so a dark page never flashes light. Light is the default. */
const THEME = `try{if(localStorage.getItem("twiggy_theme")==="dark")document.documentElement.dataset.theme="dark"}catch{}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="en"
      className={`${display.variable} ${text.variable} ${hindi.variable}`}
      suppressHydrationWarning // the script below may add data-theme
      data-scroll-behavior="smooth"
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME }} />
      </head>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
