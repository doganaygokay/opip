import { CircleCheck, CircleDashed, CircleHelp, CircleX } from "lucide-react";
import type { ComponentState } from "../hooks/useSystemStatus";
import { t } from "../i18n";

const APPEARANCE = {
  checking: { icon: CircleDashed, label: t("Checking"), color: "text-muted" },
  ok: { icon: CircleCheck, label: t("Working"), color: "text-ok" },
  down: { icon: CircleX, label: t("Not working"), color: "text-bad" },
  unknown: { icon: CircleHelp, label: t("Unknown"), color: "text-muted" },
} as const;

export function StatusIndicator({ state, label }: { state: ComponentState; label?: string }) {
  const { icon: Icon, label: defaultLabel, color } = APPEARANCE[state];
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-medium ${color}`}>
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      {label ?? defaultLabel}
    </span>
  );
}
