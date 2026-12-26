import type { Metadata } from "next";
import { Inter, Outfit } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

const outfit = Outfit({
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
  variable: "--font-outfit",
  display: "swap",
});

export const metadata: Metadata = {
  title: "EduQuest Elite Planner — AI Profile Builder",
  description: "Personalised college profile planner, Common Data Set insights, and roadmap builder",
  icons: {
    icon: "/favicon.png",
    shortcut: "/favicon.png",
    apple: "/favicon.png",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${outfit.variable}`} suppressHydrationWarning>
      <body
        className="min-h-screen bg-[#F8FAFC] font-sans text-[#1e293b] antialiased selection:bg-teal-100 selection:text-teal-900"
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
