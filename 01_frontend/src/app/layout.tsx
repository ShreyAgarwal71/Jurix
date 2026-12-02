import type { Metadata } from "next";
import { Geist, Geist_Mono, Source_Serif_4 } from "next/font/google";
import "./globals.css";
import { ClerkProvider } from "@clerk/nextjs";
import { GlossaryScope } from "./components/glossary";
import { SiteShell } from "./components/site-shell";
import { ThemeSync } from "./components/theme-sync";
import { THEME_SCRIPT } from "@/lib/theme";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const serif = Source_Serif_4({
  variable: "--font-jx-serif",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Jurix",
  description: "Jurisdiction-scoped legal research with plain-language explanations and traceable sources.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} ${serif.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col">
        <ClerkProvider>
          <ThemeSync />
          <SiteShell><GlossaryScope>{children}</GlossaryScope></SiteShell>
        </ClerkProvider>
      </body>
    </html>
  );
}
