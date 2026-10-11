import type { Metadata } from "next";
import { NavBar } from "@/components/NavBar";
import "./globals.css";

export const metadata: Metadata = {
  title: "Coverage Agent — AI Insurance Verification",
  description:
    "Coverage Agent is an AI assistant that checks dental insurance eligibility, follows up on missing benefits, and validates coverage — with a read-only case dashboard and audit trail.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <NavBar />
        {children}
        <footer className="siteFooter">
          Coverage Agent is a prototype. All case data on this site is
          synthetic; the insurer phone step is simulated, not a real call.
          Simulated insurers. No affiliation with any carrier.
        </footer>
      </body>
    </html>
  );
}
