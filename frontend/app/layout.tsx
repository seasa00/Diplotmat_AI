import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "diplomat. — Made for office survivors",
  description: "พิมพ์อย่างที่คิด ส่งอย่างมืออาชีพ",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="th">
      <body>{children}</body>
    </html>
  );
}
