import { CircleX, Inbox } from "lucide-react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError } from "../services/api";
import { Rich } from "./Rich";
import { t } from "../i18n";

export function LoadingState({ label }: { label: string }) {
  return (
    <div role="status" className="space-y-3 p-5">
      <span className="sr-only">{label}</span>
      {[0, 1, 2].map((row) => (
        <div key={row} className="h-5 animate-pulse rounded bg-line/60" />
      ))}
    </div>
  );
}

interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  /** Announced to screen readers while loading. */
  label: string;
  children: (data: T) => ReactNode;
}

/** Shows the loading and error states of a query, and its data once there is some. */
export function QueryView<T>({ query, label, children }: QueryViewProps<T>) {
  if (query.isPending) return <LoadingState label={label} />;
  if (query.error) {
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }
  return children(query.data);
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const refused = error instanceof ApiError && error.status !== null && error.status < 500;
  return (
    <div role="alert" className="flex flex-col items-start gap-3 p-5 sm:flex-row sm:items-center">
      <CircleX className="size-5 shrink-0 text-bad" aria-hidden="true" />
      <div className="flex-1">
        <p className="font-medium">{error.message}</p>
        {!refused && (
          <p className="text-sm text-muted">
            <Rich
              text={t("Run <a>docker compose ps</a> to check that every container is healthy.")}
            >
              {(command) => <code>{command}</code>}
            </Rich>
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={onRetry}
        className="rounded border border-line px-3 py-1.5 text-sm font-medium hover:bg-canvas"
      >
        {t("Try again")}
      </button>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex gap-4 p-5 sm:p-6">
      <Inbox className="mt-0.5 size-5 shrink-0 text-muted" aria-hidden="true" />
      <div>
        <p className="font-medium">{title}</p>
        <p className="mt-1 max-w-xl text-sm text-muted">{children}</p>
      </div>
    </div>
  );
}
