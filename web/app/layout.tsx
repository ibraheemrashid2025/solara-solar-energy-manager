import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Solara | Solar Energy Manager",
  description: "Explore solar generation, battery decisions, and the cost–reliability trade-off of reinforcement learning.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
