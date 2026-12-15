import { NextRequest, NextResponse } from "next/server";

const LOCALES = ["zh", "en", "ja", "de"];
const DEFAULT_LOCALE = "zh";
// Keep in sync with UI_LANG_DETECT_COOKIE in frontend/src/lib/i18n.ts.
const LOCALE_COOKIE = "excelpilot_ui_lang_detect";

const PUBLIC_FILE = /\.(.*)$/;

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (LOCALES.some((locale) => pathname === `/${locale}` || pathname.startsWith(`/${locale}/`))) {
    return NextResponse.next();
  }
  // Admin pages keep their own locale-less operations UI; API, build assets
  // and public files never redirect.
  if (
    pathname.startsWith("/admin") ||
    pathname.startsWith("/api") ||
    pathname.startsWith("/_next") ||
    PUBLIC_FILE.test(pathname)
  ) {
    return NextResponse.next();
  }
  const cookieLocale = request.cookies.get(LOCALE_COOKIE)?.value;
  const locale = LOCALES.includes(cookieLocale ?? "") ? (cookieLocale as string) : DEFAULT_LOCALE;
  const url = request.nextUrl.clone();
  url.pathname = `/${locale}${pathname === "/" ? "" : pathname}`;
  // Temporary redirect so a later cookie change can never be pinned by caches.
  return NextResponse.redirect(url, 307);
}

export const config = {
  matcher: ["/((?!admin|api|_next|.*\\..*).*)"],
};
