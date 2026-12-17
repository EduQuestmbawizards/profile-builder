import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Profile Builder",
  description: "Personalised college profile report and roadmap builder",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
