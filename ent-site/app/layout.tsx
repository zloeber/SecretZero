import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SecretZero Enterprise",
  description:
    "Declarative credential lifecycle infrastructure for AI agents, applications, and infrastructure.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
