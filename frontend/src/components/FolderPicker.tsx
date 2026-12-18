import { CornerLeftUp, Folder } from "lucide-react";
import { useState } from "react";
import { useFolders } from "../hooks/useClusters";
import { QueryView } from "./QueryState";
import { Button } from "./ui";
import { t } from "../i18n";

interface FolderPickerProps {
  onSelect: (path: string) => void;
  onClose: () => void;
}

/** Browses folders below the import root, the only place the backend can read from. */
export function FolderPicker({ onSelect, onClose }: FolderPickerProps) {
  const [path, setPath] = useState<string>();
  const listing = useFolders(path);
  const row = "flex w-full items-center gap-2 px-4 py-2 text-left text-sm hover:bg-canvas";
  return (
    <section aria-label={t("Browse folders")} className="rounded border border-line">
      <QueryView query={listing} label={t("Loading folders")}>
        {({ root, path: current, folders, truncated }) => (
          <>
            <p className="border-b border-line px-4 py-2 text-sm font-medium break-all">
              {current}
            </p>
            <ul className="max-h-64 overflow-y-auto">
              {current !== root && (
                <li>
                  <button
                    type="button"
                    className={row}
                    onClick={() => {
                      setPath(current.slice(0, current.lastIndexOf("/")));
                    }}
                  >
                    <CornerLeftUp className="size-4 text-muted" aria-hidden="true" />
                    {t("Parent folder")}
                  </button>
                </li>
              )}
              {folders.map((folder) => (
                <li key={folder.path}>
                  <button
                    type="button"
                    className={row}
                    onClick={() => {
                      setPath(folder.path);
                    }}
                  >
                    <Folder className="size-4 text-muted" aria-hidden="true" />
                    <span className="flex-1 break-all">{folder.name}</span>
                    {folder.has_batches && <span className="text-muted">{t("Has batches")}</span>}
                  </button>
                </li>
              ))}
            </ul>
            {folders.length === 0 && (
              <p className="px-4 py-3 text-sm text-muted">
                {t(
                  "No folders in here. On this computer the import root is data\\incoming, unless OPIP_IMPORT_ROOT in .env names another folder.",
                )}
              </p>
            )}
            {truncated && (
              <p className="px-4 py-2 text-sm text-muted">
                {t("Not every folder is listed. Type the path instead.")}
              </p>
            )}
            <div className="flex justify-end gap-3 border-t border-line px-4 py-3">
              <Button onClick={onClose}>{t("Close")}</Button>
              <Button
                variant="primary"
                disabled={current === root}
                onClick={() => {
                  onSelect(current);
                  onClose();
                }}
              >
                {t("Use this folder")}
              </Button>
            </div>
          </>
        )}
      </QueryView>
    </section>
  );
}
