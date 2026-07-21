import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Diplomat AI",
  description: "Turn difficult workplace messages into clear, professional drafts.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
