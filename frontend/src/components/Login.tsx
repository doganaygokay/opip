import { LogOut } from "lucide-react";
import {
  type ReactNode,
  type SyntheticEvent,
  useEffect,
  useState,
} from "react";
import { Navigate } from "react-router";
import { useCan, useLogin, useLogout, useMe } from "../hooks/useAccess";
import { firstAllowed } from "../layouts/navigation";
import { ApiError } from "../services/api";
import type { Permission } from "../types/api";
import { BrandMark } from "./Brand";
import { ErrorState, LoadingState } from "./QueryState";
import { ActionError, Button, Field } from "./ui";
import { t } from "../i18n";

function LoginPage() {
  const login = useLogin();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  useEffect(() => {
    document.title = `${t("Sign in")} | OPIP`;
  }, []);

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    login.mutate({ username: username.trim(), password });
  };

  return (
    <main className="flex min-h-dvh items-center justify-center bg-canvas px-4">
      <form
        onSubmit={submit}
        aria-labelledby="login-title"
        className="w-full max-w-sm space-y-5 rounded-md border border-line bg-surface p-6"
      >
        <div className="flex items-center gap-3">
          <BrandMark className="size-8 text-ink" />
          <h1 id="login-title" className="text-xl font-semibold">
            {t("Sign in to OPIP")}
          </h1>
        </div>
        <p className="text-sm text-muted">
          {t(
            "Use your company user name and password. What you can see depends on your groups.",
          )}
        </p>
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
            <input
              {...props}
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
              }}
            />
          )}
        </Field>
        <ActionError error={login.error} />
        <Button type="submit" variant="primary" disabled={login.isPending}>
          {login.isPending ? t("Signing in") : t("Sign in")}
        </Button>
      </form>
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
  if (me.error instanceof ApiError && me.error.status === 401)
    return <LoginPage />;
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
