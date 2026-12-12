#!/usr/bin/env node
/**
 * Demo currency localization gate.
 *
 * This is intentionally a source-level check: it catches a demo call site
 * forgetting demoCurrencyForLang even when the build still succeeds.
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const read = (path) => readFileSync(join(root, path), "utf8");
const failures = [];
const fail = (message) => failures.push(message);

const demoSource = read("src/lib/demo/index.ts");
const landing = read("src/components/landing/LandingPage.tsx");
const demoPage = read("src/app/demo/page.tsx");
const memoryCard = read("src/components/business/BusinessMemoryCard.tsx");
const i18n = read("src/lib/i18n.ts");

for (const [lang, currency] of [
  ["zh", "CNY"],
  ["en", "USD"],
  ["ja", "JPY"],
  ["de", "EUR"],
]) {
  const pattern = new RegExp(`\\b${lang}\\s*:\\s*"${currency}"`, "m");
  if (!pattern.test(demoSource)) fail(`demoCurrencyForLang must return ${currency} for ${lang}`);
}
if (!/export\s+const\s+DEMO_CURRENCY_BY_LANG\s*=\s*\{/.test(demoSource)) {
  fail("demo currency mapping must use DEMO_CURRENCY_BY_LANG");
}
if (!/export\s+function\s+demoCurrencyForLang\s*\([^)]*\)\s*:\s*DemoCurrency\s*\{\s*return\s+DEMO_CURRENCY_BY_LANG\[lang\]\s*;\s*\}/.test(demoSource)) {
  fail("demoCurrencyForLang must return the explicit DEMO_CURRENCY_BY_LANG value");
}

if (!/demoCurrencyForLang\s*\(\s*lang\s*\)/.test(landing)) {
  fail("LandingPage must derive demo currency from demoCurrencyForLang(lang)");
}
for (const call of [
  "formatMetricValue(sales, T, lang, demoCurrency)",
  "buildDemoHealthCard(latest, T, lang, demoCurrency)",
  "buildDemoMetricGrid(latest, T, lang, demoCurrency)",
]) {
  if (!landing.includes(call)) fail(`LandingPage must pass demo currency to ${call}`);
}
for (const call of [
  "formatMetricValue(sales, T, lang)",
  "buildDemoHealthCard(latest, T, lang)",
  "buildDemoMetricGrid(latest, T, lang)",
]) {
  if (landing.includes(call)) fail(`LandingPage has uncategorized demo call without currency: ${call}`);
}

if (!/demoCurrencyForLang\s*\(\s*uiLang\s*\)/.test(demoPage)) {
  fail("DemoPage must derive currency from demoCurrencyForLang(uiLang)");
}
for (const call of [
  "formatCurrencyFull(rawNumeric, uiLang, demoCurrency)",
  "buildDemoHealthCard(period, T, uiLang, demoCurrency)",
  "buildDemoMetricGrid(period, T, uiLang, demoCurrency)",
  "buildDemoExecutiveSummary(period, T, uiLang, demoCurrency)",
  "VerificationSection period={period} T={T} uiLang={uiLang} currency={demoCurrency}".replace(/\s+/g, " "),
  "BusinessMemoryCard projectId=\"demo\" lang={uiLang} demoData={{ data: buildDemoMemory() }} currency={demoCurrency}".replace(/\s+/g, " "),
]) {
  const normalized = call.replace(/\s+/g, " ");
  const normalizedPage = demoPage.replace(/\s+/g, " ");
  if (!normalizedPage.includes(normalized)) fail(`DemoPage must pass demo currency to ${call}`);
}

if (/formatValue\(salesTrend\.previous/.test(memoryCard)) {
  fail("BusinessMemoryCard must not render the demo previous sales value without currency");
}
if (!/currencyDisplayPair\(salesTrend\?\.previous, lang, currency\)/.test(memoryCard)) {
  fail("BusinessMemoryCard must format the previous sales value with demo currency");
}

const sectionStarts = [
  { lang: "zh", marker: "const zh: TranslationDict = {" },
  { lang: "en", marker: "const en: TranslationDict = {" },
  { lang: "ja", marker: "const ja: TranslationDict = {" },
  { lang: "de", marker: "const de: TranslationDict = {" },
];
const sectionEnd = (text, startMarker) => {
  const start = text.indexOf(startMarker);
  if (start < 0) return { start: -1, end: text.length };
  const next = text.slice(start + 1).search(/const (en|ja|de): TranslationDict = \{/);
  return { start, end: next < 0 ? text.length : start + 1 + next };
};

const forbiddenByLang = {
  zh: ["USD", "EUR", "JPY", "$"],
  en: ["CNY", "RMB", "¥", "￥", "元", "EUR", "JPY"],
  ja: ["CNY", "USD", "EUR", "¥", "￥"],
  de: ["CNY", "USD", "JPY", "¥", "￥", "元"],
};
const allowedByLang = {
  zh: ["元"],
  en: ["USD"],
  ja: ["JPY", "円"],
  de: ["EUR", "€"],
};

for (const [index, section] of sectionStarts.entries()) {
  const { start, end } = sectionEnd(i18n, section.marker);
  if (start < 0) {
    fail(`i18n section not found for ${section.lang}`);
    continue;
  }
  const body = i18n.slice(start, end);
  const demoLines = body.split(/\r?\n/).filter((line) => line.includes('"demo.'));
  for (const line of demoLines) {
    const forbidden = forbiddenByLang[section.lang].find((token) => line.includes(token))
      || (section.lang === "ja" && /\d[.,\d]*\s*元/.test(line) ? "元" : null);
    const allowed = allowedByLang[section.lang].some((token) => line.includes(token));
    if (forbidden && !allowed) {
      fail(`${section.lang} demo copy contains wrong currency token "${forbidden}"`);
    }
  }
}

if (failures.length) {
  console.error("DEMO_CURRENCY_CHECK FAILED");
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}

console.log("DEMO_CURRENCY_CHECK PASS — zh=CNY en=USD ja=JPY de=EUR; demo call sites use explicit currency");
