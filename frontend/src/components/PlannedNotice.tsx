import { Construction } from "lucide-react";
import type { ReactNode } from "react";
import { t } from "../i18n";

/** Marks functionality that does not exist yet, so nobody mistakes it for a broken feature. */
export function PlannedNotice({ phase, children }: { phase: number; children: ReactNode }) {
  return (
    <div className="flex gap-3 rounded-md border border-dashed border-muted/60 px-5 py-4">
      <Construction className="mt-0.5 size-5 shrink-0 text-muted" aria-hidden="true" />
      <p>
        <strong className="font-semibold">{t("Planned for phase {phase}.", { phase })}</strong>{" "}
        {children}
      </p>
    </div>
  );
}
