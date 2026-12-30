import type { Metadata } from "next";
import "./globals.css";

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
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Outfit:wght@500;600;700;800&display=swap"
        />
      </head>
      <body
        className="min-h-screen bg-[#F8FAFC] font-sans text-[#1e293b] antialiased selection:bg-teal-100 selection:text-teal-900"
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
