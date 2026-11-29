#!/usr/bin/env node
/**
 * Regression gate for the deployed locale entry routes.
 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const failures = [];
const routes = [
  {
    path: "src/app/zh/page.tsx",
    view: "@/components/workspace/WorkspacePage",
    lang: "zh",
  },
  {
    path: "src/app/en/page.tsx",
    view: "@/components/workspace/WorkspacePage",
    lang: "en",
  },
  {
    path: "src/app/zh/login/page.tsx",
    view: "@/components/auth/LoginPageView",
    lang: "zh",
  },
  {
    path: "src/app/en/login/page.tsx",
    view: "@/components/auth/LoginPageView",
    lang: "en",
  },
  {
    path: "src/app/zh/register/page.tsx",
    view: "@/components/auth/RegisterPageView",
    lang: "zh",
  },
  {
    path: "src/app/en/register/page.tsx",
    view: "@/components/auth/RegisterPageView",
    lang: "en",
  },
];

for (const route of routes) {
  const filePath = join(root, route.path);
  if (!existsSync(filePath)) {
    failures.push(`missing route file: ${route.path}`);
    continue;
  }
  const source = readFileSync(filePath, "utf8");
  if (!source.includes(route.view)) failures.push(`${route.path} must import ${route.view}`);
  if (!source.includes(`forcedLang="${route.lang}"`)) {
    failures.push(`${route.path} must pass forcedLang="${route.lang}"`);
  }
}

if (failures.length) {
  console.error("LOCALE_ROUTES_CHECK FAILED");
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}

console.log("LOCALE_ROUTES_CHECK PASS — zh/en root, login, and register routes are present");
