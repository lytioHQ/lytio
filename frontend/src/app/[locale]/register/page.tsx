import RegisterPageView from "@/components/auth/RegisterPageView";
import { notFound } from "next/navigation";
import { isUILanguage } from "@/lib/i18n";

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!isUILanguage(locale)) notFound();
  return <RegisterPageView forcedLang={locale} />;
}
