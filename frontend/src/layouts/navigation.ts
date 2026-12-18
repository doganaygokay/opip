import {
  Activity,
  CalendarClock,
  ChartSpline,
  ClipboardCheck,
  FileText,
  FlaskConical,
  FolderInput,
  Gauge,
  History,
  LayoutDashboard,
  type LucideIcon,
  Server,
  ServerCog,
  Settings,
} from "lucide-react";
import { t } from "../i18n";

export interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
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
      { label: t("Overview"), path: "/", icon: LayoutDashboard },
      { label: t("Clusters"), path: "/clusters", icon: Server },
      { label: t("Capacity forecast"), path: "/forecast", icon: ChartSpline },
      { label: t("Resource optimization"), path: "/optimization", icon: Gauge },
      { label: t("Model performance"), path: "/models", icon: Activity },
    ],
  },
  {
    label: t("Data"),
    items: [
      { label: t("Synthetic data"), path: "/synthetic", icon: FlaskConical },
      { label: t("Business events"), path: "/events", icon: CalendarClock },
      { label: t("Import data"), path: "/data/import", icon: FolderInput },
      { label: t("Import history"), path: "/data/history", icon: History },
      { label: t("Data quality"), path: "/data/quality", icon: ClipboardCheck },
    ],
  },
  {
    label: t("Administration"),
    items: [
      { label: t("Cluster management"), path: "/settings/clusters", icon: ServerCog },
      {
        label: t("Reports"),
        path: "/reports",
        icon: FileText,
        planned: {
          phase: 12,
          purpose: t("Share capacity findings with people who do not use OPIP."),
          features: [t("Automated management reports")],
        },
      },
      { label: t("Settings"), path: "/settings", icon: Settings },
    ],
  },
];
