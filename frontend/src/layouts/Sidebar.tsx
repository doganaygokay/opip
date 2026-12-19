import { NavLink } from "react-router";
import { BrandMark } from "../components/Brand";
import { useCan } from "../hooks/useAccess";
import { navigation } from "./navigation";
import { t } from "../i18n";

interface SidebarProps {
  collapsed?: boolean;
  onNavigate?: () => void;
}

export function Sidebar({ collapsed = false, onNavigate }: SidebarProps) {
  const can = useCan();
  const sections = navigation
    .map((section) => ({
      ...section,
      items: section.items.filter(
        (item) => !item.permission || can(item.permission),
      ),
    }))
    .filter((section) => section.items.length > 0);
  return (
    <div className="flex h-full flex-col bg-nav text-white">
      <div
        className={`flex h-14 shrink-0 items-center gap-3 ${collapsed ? "px-4" : "px-5"}`}
      >
        <BrandMark className="size-7 shrink-0" />
        {!collapsed && (
          <span className="text-lg font-semibold tracking-wide">OPIP</span>
        )}
      </div>
      <nav aria-label={t("Main")} className="flex-1 overflow-y-auto px-2 pb-4">
        {sections.map((section) => (
          <div key={section.label} className="mt-4 first:mt-1">
            {collapsed ? (
              <div className="mx-2 mb-2 border-t border-white/15" />
            ) : (
              <p className="px-3 pb-1 text-xs text-white/60">{section.label}</p>
            )}
            <ul>
              {section.items.map(({ label, path, icon: Icon, planned }) => {
                const phase =
                  planned &&
                  t("Phase {phase}", { phase: String(planned.phase) });
                return (
                  <li key={path}>
                    <NavLink
                      to={path}
                      end={path === "/" || path === "/settings"}
                      onClick={onNavigate}
                      title={collapsed ? label : undefined}
                      className={({ isActive }) =>
                        `flex items-center gap-3 rounded px-3 py-2 text-sm ${
                          isActive
                            ? "bg-white/15 font-medium text-white"
                            : "text-white/80 hover:bg-white/8 hover:text-white"
                        }`
                      }
                    >
                      <Icon className="size-4 shrink-0" aria-hidden="true" />
                      <span className={collapsed ? "sr-only" : "flex-1"}>
                        {label}
                      </span>
                      {phase && !collapsed && (
                        <span
                          className="text-xs text-white/60"
                          title={t("Planned for {phase}", { phase })}
                        >
                          {phase}
                        </span>
                      )}
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
    </div>
  );
}
