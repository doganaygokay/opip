import {
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Sun,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Outlet } from "react-router";
import { UserMenu } from "../components/Login";
import { StatusIndicator } from "../components/StatusIndicator";
import { type ComponentState, useSystemStatus } from "../hooks/useSystemStatus";
import { useRefreshAfterJobs } from "../hooks/useJobs";
import { setTheme, useTheme } from "../hooks/useTheme";
import { storage } from "../utils/storage";
import { Sidebar } from "./Sidebar";
import { type Language, language, LANGUAGES, setLanguage, t } from "../i18n";

const COLLAPSED_KEY = "opip.sidebar-collapsed";
const iconButton = "rounded p-2 text-muted hover:bg-canvas hover:text-ink";

function overallStatus(states: ComponentState[]): {
  state: ComponentState;
  label: string;
} {
  if (states.includes("checking"))
    return { state: "checking", label: t("Checking system") };
  if (states.every((state) => state === "ok"))
    return { state: "ok", label: t("System ready") };
  return { state: "down", label: t("System problem") };
}

function ThemeToggle() {
  const { dark } = useTheme();
  const Icon = dark ? Sun : Moon;
  return (
    <button
      type="button"
      className={iconButton}
      aria-label={dark ? t("Use light theme") : t("Use dark theme")}
      onClick={() => {
        setTheme(dark ? "light" : "dark");
      }}
    >
      <Icon className="size-5" aria-hidden="true" />
    </button>
  );
}

/** Both languages stay visible, each by its own name, so nobody has to read the other one. */
function LanguageSwitch() {
  return (
    <div
      role="group"
      aria-label={t("Language")}
      className="flex rounded border border-line p-0.5"
    >
      {(Object.keys(LANGUAGES) as Language[]).map((code) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-label={LANGUAGES[code]}
          aria-pressed={code === language}
          title={LANGUAGES[code]}
          onClick={() => {
            setLanguage(code);
          }}
          className={`rounded-sm px-2 py-1 text-sm font-medium ${
            code === language
              ? "bg-ink text-surface"
              : "text-muted hover:text-ink"
          }`}
        >
          {code.toUpperCase()}
        </button>
      ))}
    </div>
  );
}

function MobileMenu({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-label={t("Menu")}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose(); // backdrop click
      }}
      className="m-0 h-dvh max-h-none w-72 max-w-[85vw] backdrop:bg-black/50 lg:hidden"
    >
      <button
        type="button"
        aria-label={t("Close menu")}
        onClick={onClose}
        className="absolute top-2 right-2 rounded p-2 text-white/80 hover:text-white"
      >
        <X className="size-5" aria-hidden="true" />
      </button>
      <Sidebar onNavigate={onClose} />
    </dialog>
  );
}

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(
    () => storage.get(COLLAPSED_KEY) === "true",
  );
  const [menuOpen, setMenuOpen] = useState(false);
  useRefreshAfterJobs();
  const { backend, database, schema } = useSystemStatus();
  const overall = overallStatus([backend, database, schema]);
  const CollapseIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  const toggleCollapsed = () => {
    setCollapsed(!collapsed);
    storage.set(COLLAPSED_KEY, String(!collapsed));
  };

  return (
    <div className="flex min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:m-2 focus:bg-surface focus:px-3 focus:py-2"
      >
        {t("Skip to content")}
      </a>
      <aside
        className={`sticky top-0 hidden h-dvh shrink-0 transition-[width] lg:block ${collapsed ? "w-15" : "w-68"}`}
      >
        <Sidebar collapsed={collapsed} />
      </aside>
      {menuOpen && (
        <MobileMenu
          onClose={() => {
            setMenuOpen(false);
          }}
        />
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 flex h-14 items-center gap-2 border-b border-line bg-surface px-3 sm:px-5">
          <button
            type="button"
            className={`${iconButton} lg:hidden`}
            aria-label={t("Open menu")}
            onClick={() => {
              setMenuOpen(true);
            }}
          >
            <Menu className="size-5" aria-hidden="true" />
          </button>
          <button
            type="button"
            className={`${iconButton} hidden lg:block`}
            aria-label={collapsed ? t("Expand sidebar") : t("Collapse sidebar")}
            aria-expanded={!collapsed}
            onClick={toggleCollapsed}
          >
            <CollapseIcon className="size-5" aria-hidden="true" />
          </button>
          <div className="flex-1" />
          <StatusIndicator {...overall} />
          <LanguageSwitch />
          <ThemeToggle />
          <UserMenu />
        </header>
        <main id="main" tabIndex={-1} className="flex-1 outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
