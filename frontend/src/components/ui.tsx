import { CircleX, FlaskConical } from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from "react";
import type { DatasetRef } from "../types/api";
import { t } from "../i18n";

const BUTTON =
  "inline-flex items-center justify-center gap-2 rounded border px-3 py-1.5 text-sm font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50";
const VARIANTS = {
  primary: "border-ink bg-ink text-surface enabled:hover:opacity-85",
  secondary: "border-line bg-surface hover:bg-canvas",
  danger: "border-bad text-bad hover:bg-bad/10",
};
type Variant = keyof typeof VARIANTS;

/** The same look for links that start an action. */
export const buttonClass = (variant: Variant = "secondary") => `${BUTTON} ${VARIANTS[variant]}`;

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

export function Button({ variant = "secondary", type = "button", ...props }: ButtonProps) {
  return <button type={type} className={buttonClass(variant)} {...props} />;
}

export const inputClass =
  "w-full rounded border border-line bg-surface px-3 py-1.5 aria-invalid:border-bad";

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: string;
  children: (props: {
    id: string;
    className: string;
    "aria-invalid": boolean;
    "aria-describedby": string | undefined;
  }) => ReactNode;
}

export function Field({ label, hint, error, children }: FieldProps) {
  const id = useId();
  const note = `${id}-note`;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label}
      </label>
      {children({
        id,
        className: inputClass,
        "aria-invalid": Boolean(error),
        "aria-describedby": error || hint ? note : undefined,
      })}
      {(error ?? hint) && (
        <p id={note} className={`mt-1 text-sm ${error ? "text-bad" : "text-muted"}`}>
          {error ?? hint}
        </p>
      )}
    </div>
  );
}

/** A failed action. Failed page loads use ErrorState, which can retry. */
export function ActionError({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="flex gap-2 text-sm text-bad">
      <CircleX className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      {error.message}
    </p>
  );
}

export function SyntheticBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded bg-synthetic/12 px-1.5 py-0.5 text-xs font-semibold whitespace-nowrap text-synthetic">
      <FlaskConical className="size-3" aria-hidden="true" />
      {t("SYNTHETIC")}
    </span>
  );
}

/** Says where data comes from, wherever data is shown. */
export function SourceLabel({ dataset }: { dataset: Pick<DatasetRef, "kind"> | null }) {
  if (!dataset) return <span className="text-muted">{t("No data")}</span>;
  return dataset.kind === "synthetic" ? <SyntheticBadge /> : <span>{t("Collected files")}</span>;
}

interface TableProps {
  label: string;
  // Text, or a header with a control in it.
  columns: ReactNode[];
  children: ReactNode;
}

export function Table({ label, columns, children }: TableProps) {
  return (
    <div className="overflow-x-auto">
      <table aria-label={label} className="w-full text-left text-sm [&_td]:px-5 [&_td]:py-3">
        <thead className="text-muted">
          <tr>
            {columns.map((column, index) => (
              <th key={index} scope="col" className="px-5 py-3 font-medium whitespace-nowrap">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line border-t border-line">{children}</tbody>
      </table>
    </div>
  );
}

export function RowHeader({ children }: { children: ReactNode }) {
  return (
    <th scope="row" className="px-5 py-3 font-medium">
      {children}
    </th>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-4 p-5 sm:grid-cols-3 lg:grid-cols-4">
      {items.map(([name, value]) => (
        <div key={name}>
          <dt className="text-sm text-muted">{name}</dt>
          <dd className="font-medium break-words tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

interface ConfirmProps {
  title: string;
  action: string;
  children: ReactNode;
  onConfirm: () => void;
  onClose: () => void;
}

export function ConfirmDialog({ title, action, children, onConfirm, onClose }: ConfirmProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-label={title}
      onClose={onClose}
      className="m-auto w-full max-w-md rounded-md border border-line bg-surface p-5 text-ink backdrop:bg-black/50"
    >
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="mt-2 text-muted">{children}</div>
      <div className="mt-5 flex justify-end gap-3">
        <Button onClick={onClose}>{t("Keep")}</Button>
        <Button
          variant="danger"
          onClick={() => {
            onConfirm();
            onClose();
          }}
        >
          {action}
        </Button>
      </div>
    </dialog>
  );
}
