import {
  Activity,
  Blocks,
  CalendarClock,
  ChartSpline,
  ClipboardCheck,
  FileText,
  FlaskConical,
  FolderInput,
  Gauge,
  History,
  KeyRound,
  LayoutDashboard,
  type LucideIcon,
  Network,
  Server,
  ServerCog,
  Settings,
} from "lucide-react";
import { t } from "../i18n";
import type { Permission } from "../types/api";

export interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  /** Shown only to holders of this permission; without one, to everyone signed in. */
  permission?: Permission;
  /** Present while the module is not built: renders a "planned" page instead of a feature. */
  planned?: { phase: number; purpose: string; features: string[] };
}

export interface NavSection {
  label: string;
  items: NavItem[];
}

export const navigation: NavSection[] = [
  {
    label: t("Analysis"),
    items: [
      {
        label: t("Overview"),
        path: "/",
        icon: LayoutDashboard,
        permission: "capacity.view",
      },
      {
        label: t("Clusters"),
        path: "/clusters",
        icon: Server,
        permission: "capacity.view",
      },
      {
        label: t("Capacity forecast"),
        path: "/forecast",
        icon: ChartSpline,
        permission: "forecasts.view",
      },
      {
        label: t("Application growth"),
        path: "/growth",
        icon: Blocks,
        permission: "growth.view",
      },
      {
        label: t("Resource optimization"),
        path: "/optimization",
        icon: Gauge,
        permission: "optimization.view",
      },
      {
        label: t("Model performance"),
        path: "/models",
        icon: Activity,
        permission: "models.view",
      },
    ],
  },
  {
    label: t("Data"),
    items: [
      {
        label: t("Synthetic data"),
        path: "/synthetic",
        icon: FlaskConical,
        permission: "synthetic.manage",
      },
      {
        label: t("Business events"),
        path: "/events",
        icon: CalendarClock,
        permission: "events.view",
      },
      {
        label: t("Import data"),
        path: "/data/import",
        icon: FolderInput,
        permission: "data.import",
      },
      {
        label: t("Import history"),
        path: "/data/history",
        icon: History,
        permission: "data.view",
      },
      {
        label: t("Data quality"),
        path: "/data/quality",
        icon: ClipboardCheck,
        permission: "data.view",
      },
    ],
  },
  {
    label: t("Administration"),
    items: [
      {
        label: t("Cluster management"),
        path: "/settings/clusters",
        icon: ServerCog,
        permission: "clusters.manage",
      },
      {
        label: t("EgressIP pools"),
        path: "/settings/network",
        icon: Network,
        permission: "capacity.view",
      },
      {
        label: t("Access control"),
        path: "/settings/access",
        icon: KeyRound,
        permission: "access.manage",
      },
      {
        label: t("Reports"),
        path: "/reports",
        icon: FileText,
        permission: "capacity.view",
        planned: {
          phase: 12,
          purpose: t(
            "Share capacity findings with people who do not use OPIP.",
          ),
          features: [t("Automated management reports")],
        },
      },
      { label: t("Settings"), path: "/settings", icon: Settings },
    ],
  },
];

/** The first page the user may open, for the start page of someone without the overview. */
export function firstAllowed(can: (permission: Permission) => boolean): string {
  for (const section of navigation) {
    for (const item of section.items) {
      if (!item.planned && (!item.permission || can(item.permission)))
        return item.path;
    }
  }
  return "/settings";
}
