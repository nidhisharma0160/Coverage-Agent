import type { Metadata } from "next";
import { Playfair_Display, Vend_Sans } from "next/font/google";
import { MotionProvider } from "@/components/MotionProvider";
import { NavBar } from "@/components/NavBar";
import "./globals.css";

// Brand type: Vend Sans for titles/body (rigid, used by the logo), Playfair
// Display for headlines and italic accent words. Exposed as CSS variables
// (--font-vend, --font-playfair) that globals.css builds its stacks from.
const vendSans = Vend_Sans({
  subsets: ["latin"],
  variable: "--font-vend",
});

const playfair = Playfair_Display({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-playfair",
});

export const metadata: Metadata = {
  title: "Coverage Agent - AI Insurance Verification",
  description:
    "Coverage Agent is an AI assistant that checks dental insurance eligibility, follows up on missing benefits, and validates coverage, with a read-only case dashboard and audit trail.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${vendSans.variable} ${playfair.variable}`}>
      <body>
        <MotionProvider>
          <NavBar />
          {children}
          <footer className="siteFooter">
            Coverage Agent is a prototype. All case data on this site is
            synthetic; the insurer phone step is simulated, not a real call.
            Simulated insurers. No affiliation with any carrier.
          </footer>
        </MotionProvider>
      </body>
    </html>
  );
}
