import "./globals.css";
import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import { ThemeToggle } from "../components/ThemeToggle";

const geistSans = Geist({ subsets: ["latin"] });
const geistMono = Geist_Mono({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Finance",
  description: "Realtime funds",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={`${geistSans.className} ${geistMono.className} antialiased`}>
        <div className="max-w-6xl mx-auto p-4 flex items-center justify-between">
          <div className="text-lg font-semibold"><Link href="/">Finance</Link></div>
          <div className="flex items-center gap-4">
            <Link href="/funds" className="muted hover:underline">Funds</Link>
            <Link href="/history" className="muted hover:underline">History</Link>
            <ThemeToggle />
          </div>
        </div>
        <div className="max-w-6xl mx-auto p-4">
          {children}
        </div>
      </body>
    </html>
  );
}
