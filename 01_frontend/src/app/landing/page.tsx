import type { Metadata } from "next";
import { Encode_Sans, Imperial_Script, Oranienbaum } from "next/font/google";
import { Landing } from "./_components/landing";
import "./landing.css";

const display = Oranienbaum({ weight: "400", subsets: ["latin"], variable: "--font-lp-display" });
const script = Imperial_Script({ weight: "400", subsets: ["latin"], variable: "--font-lp-script" });
const label = Encode_Sans({ subsets: ["latin"], axes: ["wdth"], variable: "--font-lp-label" });

export const metadata: Metadata = {
  title: "Jurix — plain answers, cited, from the actual law",
};

export default function LandingPage() {
  return (
    <div className={`${display.variable} ${script.variable} ${label.variable}`}>
      <Landing />
    </div>
  );
}
