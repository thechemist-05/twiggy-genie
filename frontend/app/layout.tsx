import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, Mukta } from "next/font/google";
import "./globals.css";

const display = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage" });
// Mukta covers Latin and Devanagari in one design, so Hindi does not fall back to another font.
const text = Mukta({
  subsets: ["latin", "devanagari"],
  weight: ["400", "600", "700"],
  variable: "--font-mukta",
});

export const metadata: Metadata = {
  title: { default: "Twiggy Genie", template: "%s · Twiggy Genie" },
  description: "Tell Genie what you feel like eating, in English or Hinglish, and order it.",
};
export const viewport: Viewport = { themeColor: "#1c5a3c" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${text.variable}`}>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
