"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/AuthContext";
import { useUiLang } from "@/lib/useUiLang";
import { localeHref, t, UILanguage } from "@/lib/i18n";
import { Button, Card } from "@/components/ui";
import registerLogo from "../../../../public/logo/lytio-primary-dark.svg";

const inputClasses =
  "editorial-input rounded-[2px] text-base placeholder:text-secondary";

export default function RegisterPage({ forcedLang }: { forcedLang?: UILanguage }) {
  const { register: doRegister } = useAuth();
  const router = useRouter();
  const { uiLang } = useUiLang(forcedLang);
  const T = (key: string, params?: Record<string, string | number>) => t(uiLang, key, params);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (password.length < 6) { setError(T("auth.register.passwordMin")); return; }
    setLoading(true);
    try {
      await doRegister(name, email, password);
      router.push(localeHref(forcedLang, "/"));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : T("auth.register.fallbackError"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="editorial-page min-h-screen overflow-x-clip">
      <div className="grid min-h-screen lg:grid-cols-[0.82fr_1.18fr]">
        <section className="editorial-band editorial-band--navy relative overflow-hidden px-6 py-12 lg:px-10 lg:py-16">
          <div className="editorial-container relative z-10 flex h-full flex-col justify-center">
            <img
              src={registerLogo.src}
              alt="Lytio"
              className="h-[48px] max-w-[160px] object-contain md:h-[56px]"
            />
            <div className="mt-8 flex items-center gap-4">
              <span aria-hidden className="editorial-rule" />
              <p className="editorial-eyebrow">{T("auth.register.title")}</p>
            </div>
            <h1 className="mt-6 max-w-[520px] text-[36px] font-semibold leading-[1.08] text-[#FAF7EF] md:text-[46px]">
              {T("auth.register.title")}
            </h1>
          </div>
        </section>

        <section className="editorial-band editorial-band--warm flex items-center justify-center px-4 py-12 md:px-8 lg:px-10 lg:py-16">
          <div className="editorial-container w-full max-w-md">
            <div className="mb-8">
              <h2 className="text-[28px] font-semibold leading-[1.2] text-[#12263D]">
                {T("auth.register.title")}
              </h2>
            </div>

            <Card variant="editorial" className="p-6 md:p-8">
              <form onSubmit={handleSubmit} className="space-y-5">
                {error && (
                  <div className="rounded-[2px] border border-[#D08C8C] bg-[#FDEBEB] px-4 py-2.5 text-sm text-[#8F2C2C]">{error}</div>
                )}

                <div>
                  <label className="editorial-label" htmlFor="register-name">{T("auth.register.name")}</label>
                  <input
                    id="register-name"
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                    className={inputClasses}
                    placeholder={T("auth.register.namePlaceholder")}
                  />
                </div>

                <div>
                  <label className="editorial-label" htmlFor="register-email">{T("auth.register.email")}</label>
                  <input
                    id="register-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    className={inputClasses}
                    placeholder={T("auth.register.emailPlaceholder")}
                  />
                </div>

                <div>
                  <label className="editorial-label" htmlFor="register-password">{T("auth.register.password")}</label>
                  <input
                    id="register-password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={6}
                    className={inputClasses}
                    placeholder={T("auth.register.passwordPlaceholder")}
                  />
                </div>

                <Button
                  type="submit"
                  variant="editorial"
                  disabled={loading}
                  className="w-full"
                >
                  {loading ? T("auth.register.creating") : T("auth.register.create")}
                </Button>
              </form>
            </Card>

            <p className="mt-5 text-center text-sm text-[#596877]">
              {T("auth.register.hasAccount")}{" "}
              <Link href={localeHref(forcedLang, "/login")} className="font-medium text-[#785B37] hover:underline">
                {T("auth.register.signIn")}
              </Link>
            </p>
            <p className="mt-4 text-center text-sm text-[#596877]">
              {T("auth.register.exploreFirst")}{" "}
              <Link href={localeHref(forcedLang, "/demo")} className="font-medium text-[#785B37] hover:underline">
                {T("auth.tryDemo")}
              </Link>
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
