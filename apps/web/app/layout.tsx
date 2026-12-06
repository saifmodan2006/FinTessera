import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.FINTESSERA_PUBLIC_URL ?? "http://127.0.0.1:3017"),
  title: "FinTessera",
  description: "Intelligent Automation. Trusted Accounting.",
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
