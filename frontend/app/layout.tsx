import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, Newsreader } from "next/font/google";
import "./globals.css";

const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-mono",
});
const sans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
});
const serif = Newsreader({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  style: ["normal", "italic"],
  variable: "--font-serif",
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  title: "DISCHARGE//AGENT — Clinical Vitals Terminal",
  description:
    "Agentic AI that drafts clinically-safe discharge summaries — live supervisor trace + zero-fabrication guardrails.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${mono.variable} ${sans.variable} ${serif.variable}`}>
      <body>
        <div className="atmosphere" aria-hidden />
        <div className="scanlines" aria-hidden />
        <div className="grain" aria-hidden />
        <div className="relative z-10 h-screen">{children}</div>
      </body>
    </html>
  );
}
