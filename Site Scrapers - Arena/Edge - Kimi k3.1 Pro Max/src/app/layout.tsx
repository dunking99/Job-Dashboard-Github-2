import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Seven Job-Site Connectors | PersonalJobFinder",
  description: "Seven stand-alone, tested Python job-site connectors with an offline validation ledger and persistent run planner."
};

export const viewport: Viewport = { themeColor: "#e9eae3", colorScheme: "light" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
