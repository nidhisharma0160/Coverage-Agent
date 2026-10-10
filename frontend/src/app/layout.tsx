import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Coverage Agent — Case Dashboard",
  description:
    "Read-only dashboard for Coverage Agent dental benefit verification cases.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
