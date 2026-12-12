import type { Metadata } from "next";
import { cookies } from "next/headers";
import "./globals.css";

export const metadata: Metadata = {
  title: "Lytio — Sales performance review from Excel",
  description: "Lytio helps small sales teams turn Excel sales data into clear insights, follow-up actions, and next-period verification.",
  metadataBase: new URL("https://lytio.co"),
  openGraph: {
    title: "Lytio — Sales performance review from Excel",
    description: "Lytio helps small sales teams turn Excel sales data into clear insights, follow-up actions, and next-period verification.",
    url: "https://lytio.co",
    siteName: "Lytio",
    locale: "en_US",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "Lytio — Sales performance review from Excel",
    description: "Lytio helps small sales teams turn Excel sales data into clear insights, follow-up actions, and next-period verification.",
  },
};

import { AuthProvider } from "@/lib/AuthContext";
import FeedbackWidget from "@/components/FeedbackWidget";
import ErrorMonitor from "@/components/ErrorMonitor";
import HtmlLangSync from "@/components/HtmlLangSync";
import PageViewTracker from "@/components/analytics/PageViewTracker";
import { isUILanguage, UI_LANG_DETECT_COOKIE } from "@/lib/i18n";
import { InitialUiLangProvider } from "@/lib/InitialUiLangContext";

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const cookieStore = await cookies();
  const detected = cookieStore.get(UI_LANG_DETECT_COOKIE)?.value;
  const htmlLang = isUILanguage(detected) ? detected : "zh";

  return (
    <html lang={htmlLang}>
      <body className="min-h-screen bg-canvas text-ink antialiased">
        <InitialUiLangProvider initialUiLang={htmlLang}>
          <AuthProvider>
            {children}
            <PageViewTracker />
            <FeedbackWidget />
            <ErrorMonitor />
            <HtmlLangSync />
          </AuthProvider>
        </InitialUiLangProvider>
      </body>
    </html>
  );
}
