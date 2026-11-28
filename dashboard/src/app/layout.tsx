import type { Metadata } from "next";
import { Geist, Geist_Mono, Playfair_Display } from "next/font/google";
import "./globals.css";

// Fonts: Geist = body text, Geist Mono = numbers/code, Playfair = headings
// (landing site ka serif look dashboard me bhi rakhna tha).
const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const playfair = Playfair_Display({
  variable: "--font-playfair",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "MoneyMate Dashboard",
  description: "AI-powered expense tracker dashboard.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} ${playfair.variable} h-full antialiased`}
    >
      {/* Beige background + dark text poore app ka base hai, isliye yahin set
          kiya hai - har page me dobara likhne ki zarurat nahi. */}
      <body className="min-h-full flex flex-col font-sans bg-[#F3F1ED] text-[#1F1C18]">
        {children}
      </body>
    </html>
  );
}
