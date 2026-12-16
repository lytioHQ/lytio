import WorkspacePage from "@/components/workspace/WorkspacePage";
import { notFound } from "next/navigation";
import { isUILanguage } from "@/lib/i18n";

export default async function Page({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!isUILanguage(locale)) notFound();
  return <WorkspacePage forcedLang={locale} />;
}
