import { ArrowRight, Eye, EyeOff, LoaderCircle, LogOut } from "lucide-react";
import { type ReactNode, type SyntheticEvent, useEffect, useState } from "react";
import { Navigate } from "react-router";
import { useCan, useLogin, useLoginState, useLogout, useMe } from "../hooks/useAccess";
import { firstAllowed } from "../layouts/navigation";
import { api, ApiError } from "../services/api";
import type { Permission } from "../types/api";
import { BrandMark } from "./Brand";
import { ErrorState, LoadingState } from "./QueryState";
import { ActionError, Field } from "./ui";
import { t } from "../i18n";

/** Flight routes over a night sky: decoration only, hidden from assistive technology. */
function Routes() {
  // Routes meet at a hub, as the clusters of a group share their work.
  const hub = { x: 600, y: 420 };
  const ends = [
    { x: 180, y: 170 },
    { x: 140, y: 620 },
    { x: 800, y: 110 },
    { x: 820, y: 600 },
    { x: 470, y: 70 },
  ];
  return (
    <svg
      viewBox="0 0 840 640"
      preserveAspectRatio="xMidYMid slice"
      className="absolute inset-0 size-full"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id="login-glow" cx="50%" cy="52%" r="55%">
          <stop offset="0" stopColor="var(--hero-horizon)" stopOpacity="0.9" />
          <stop offset="1" stopColor="var(--hero-night)" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="840" height="640" fill="url(#login-glow)" />
      {/* Parallels and meridians of a globe seen from far away. */}
      {[120, 220, 320, 420, 520].map((y) => (
        <ellipse
          key={y}
          cx="420"
          cy={y}
          rx={380 - Math.abs(y - 320) * 0.6}
          ry="18"
          fill="none"
          stroke="white"
          strokeOpacity="0.06"
        />
      ))}
      {[-240, -120, 0, 120, 240].map((dx) => (
        <ellipse
          key={dx}
          cx={420 + dx * 0.15}
          cy="320"
          rx={Math.abs(dx) * 0.9 + 8}
          ry="300"
          fill="none"
          stroke="white"
          strokeOpacity="0.05"
        />
      ))}
      {ends.map((end, index) => {
        const mid = { x: (end.x + hub.x) / 2, y: Math.min(end.y, hub.y) - 90 - index * 12 };
        const path = `M${String(end.x)} ${String(end.y)} Q${String(mid.x)} ${String(mid.y)} ${String(hub.x)} ${String(hub.y)}`;
        return (
          <g key={path}>
            <path d={path} fill="none" stroke="white" strokeOpacity="0.14" strokeWidth="1.5" />
            <path
              d={path}
              fill="none"
              stroke="var(--hero-accent)"
              strokeOpacity="0.9"
              strokeWidth="2"
              strokeLinecap="round"
              strokeDasharray="2 22"
              style={{ animation: `route-flow ${String(3 + index)}s linear infinite` }}
            />
            <circle cx={end.x} cy={end.y} r="3.5" fill="white" fillOpacity="0.7" />
          </g>
        );
      })}
      <circle cx={hub.x} cy={hub.y} r="18" fill="var(--hero-accent)" fillOpacity="0.18" />
      <circle cx={hub.x} cy={hub.y} r="6" fill="var(--hero-accent)" />
    </svg>
  );
}

function Organisation({ name, logo }: { name: string | null; logo: boolean }) {
  const [failed, setFailed] = useState(false);
  const shown = logo && !failed;
  if (!name && !shown) return null;
  return (
    <div className="flex items-center gap-3">
      {shown && (
        <img
          src={api.logoUrl}
          alt={name ?? ""}
          className="h-10 w-auto max-w-48 object-contain"
          onError={() => {
            setFailed(true);
          }}
        />
      )}
      {name && <span className="text-lg font-semibold tracking-wide">{name}</span>}
    </div>
  );
}

function LoginPage() {
  const login = useLogin();
  const state = useLoginState();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    document.title = `${t("Sign in")} | OPIP`;
  }, []);

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    login.mutate({ username: username.trim(), password });
  };
  const brandName = state.data?.brand_name ?? null;
  const brandLogo = state.data?.brand_logo ?? false;
  const features = [
    t("Capacity forecasts for every cluster"),
    t("Right-sized requests from measured use"),
    t("Room for new applications, group by group"),
  ];

  return (
    <main className="grid min-h-dvh bg-canvas lg:grid-cols-[1.15fr_1fr]">
      <section
        aria-label={t("About OPIP")}
        className="relative hidden overflow-hidden bg-hero-night text-white lg:flex lg:flex-col lg:justify-between lg:p-12"
      >
        <Routes />
        {/* Keeps the text readable where it crosses the routes. */}
        <div
          className="absolute inset-0 bg-gradient-to-r from-hero-night via-hero-night/70 to-transparent"
          aria-hidden="true"
        />
        <div className="relative">
          <Organisation name={brandName} logo={brandLogo} />
        </div>
        <div className="relative max-w-lg" style={{ animation: "rise-in 0.7s ease-out both" }}>
          <div className="flex items-center gap-4">
            <span className="grid size-14 place-items-center rounded-xl bg-white/10 ring-1 ring-white/20 backdrop-blur">
              <BrandMark className="size-9" />
            </span>
            <span className="text-5xl font-semibold tracking-tight">OPIP</span>
          </div>
          <p className="mt-5 text-2xl font-light leading-snug text-white/90">
            {t("OpenShift Predictive Intelligence Platform")}
          </p>
          <ul className="mt-8 space-y-3 text-white/80">
            {features.map((feature) => (
              <li key={feature} className="flex items-center gap-3">
                <span className="h-px w-6 bg-hero-accent" aria-hidden="true" />
                {feature}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-sm text-white/60">{t("For authorised users only.")}</p>
      </section>

      <section className="flex items-center justify-center px-5 py-10">
        <form
          onSubmit={submit}
          aria-labelledby="login-title"
          className="w-full max-w-md space-y-6 rounded-2xl border border-line bg-surface p-8 shadow-xl shadow-hero-night/10 sm:p-10"
          style={{ animation: "rise-in 0.5s ease-out both" }}
        >
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3 lg:hidden">
              <span className="flex items-center gap-2">
                <span className="grid size-9 place-items-center rounded-lg bg-hero-night">
                  <BrandMark className="size-6" />
                </span>
                <span className="text-xl font-semibold">OPIP</span>
              </span>
              <span className="text-ink">
                <Organisation name={brandName} logo={brandLogo} />
              </span>
            </div>
            <div className="h-1 w-12 rounded-full bg-hero-accent" aria-hidden="true" />
            <h1 id="login-title" className="text-2xl font-semibold">
              {t("Sign in to OPIP")}
            </h1>
            <p className="text-muted">
              {t(
                "Use your company user name and password. What you can see depends on your groups.",
              )}
            </p>
          </div>
          <Field label={t("User name")}>
            {(props) => (
              <input
                {...props}
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                required
                value={username}
                onChange={(event) => {
                  setUsername(event.target.value);
                }}
              />
            )}
          </Field>
          <Field label={t("Password")}>
            {(props) => (
              <div className="relative">
                <input
                  {...props}
                  className={`${props.className} pr-11`}
                  type={visible ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                  }}
                />
                <button
                  type="button"
                  onClick={() => {
                    setVisible(!visible);
                  }}
                  aria-label={visible ? t("Hide the password") : t("Show the password")}
                  aria-pressed={visible}
                  className="absolute inset-y-0 right-0 grid w-11 place-items-center text-muted hover:text-ink"
                >
                  {visible ? (
                    <EyeOff className="size-4" aria-hidden="true" />
                  ) : (
                    <Eye className="size-4" aria-hidden="true" />
                  )}
                </button>
              </div>
            )}
          </Field>
          <ActionError error={login.error} />
          <button
            type="submit"
            disabled={login.isPending}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-hero-night px-4 py-3 dark:bg-hero-horizon font-medium text-white transition hover:bg-hero-horizon disabled:opacity-80"
          >
            {login.isPending ? (
              <>
                <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
                {t("Checking with the directory…")}
              </>
            ) : (
              <>
                {t("Sign in")}
                <ArrowRight className="size-4" aria-hidden="true" />
              </>
            )}
          </button>
        </form>
      </section>
    </main>
  );
}

/** The application once someone is signed in; the login form otherwise. */
export function AuthGate({ children }: { children: ReactNode }) {
  const me = useMe();
  if (me.isPending) {
    return (
      <main className="mx-auto max-w-md p-8">
        <LoadingState label={t("Checking your session")} />
      </main>
    );
  }
  if (me.error instanceof ApiError && me.error.status === 401) return <LoginPage />;
  if (me.error) {
    return (
      <main className="mx-auto max-w-2xl p-8">
        <ErrorState error={me.error} onRetry={() => void me.refetch()} />
      </main>
    );
  }
  return children;
}

/** The page for holders of the permission; a short notice for everyone else. */
export function Allowed({
  permission,
  children,
}: {
  permission?: Permission;
  children: ReactNode;
}) {
  const can = useCan();
  if (!permission || can(permission)) return children;
  return (
    <div className="mx-auto max-w-2xl px-8 py-10">
      <h1 className="text-2xl font-semibold">{t("No access")}</h1>
      <p className="mt-2 text-muted">
        {t(
          "Your roles do not include this page. Ask an OPIP administrator to give one of your groups a role that does.",
        )}
      </p>
    </div>
  );
}

/** The start page, or the first page the user may open. */
export function Home({ children }: { children: ReactNode }) {
  const can = useCan();
  if (can("capacity.view")) return children;
  return <Navigate to={firstAllowed(can)} replace />;
}

export function UserMenu() {
  const { data: me } = useMe();
  const logout = useLogout();
  if (!me || me.login === "none") return null;
  return (
    <div className="flex items-center gap-2">
      <span className="hidden text-sm text-muted sm:inline" title={me.username}>
        {me.display_name ?? me.username}
      </span>
      <button
        type="button"
        onClick={() => {
          logout.mutate();
        }}
        aria-label={t("Sign out")}
        title={t("Sign out")}
        className="rounded p-2 text-muted hover:bg-canvas hover:text-ink"
      >
        <LogOut className="size-5" aria-hidden="true" />
      </button>
    </div>
  );
}
