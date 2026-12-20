import { CircleCheck, CircleHelp, CircleSlash, TriangleAlert } from "lucide-react";
import type { NodeRole, NodeState } from "../types/api";
import { formatBytes, formatCores, formatCount, formatPercent, formatTime } from "../utils/format";
import { RowHeader, Table } from "./ui";
import { t } from "../i18n";

const STATUS = {
  ready: { icon: CircleCheck, label: t("Ready"), color: "text-ok" },
  not_ready: { icon: TriangleAlert, label: t("Not ready"), color: "text-bad" },
  removed: { icon: CircleSlash, label: t("Removed"), color: "text-muted" },
  unknown: { icon: CircleHelp, label: t("Unknown"), color: "text-muted" },
};
const ROLES: Record<NodeRole, string> = {
  "control-plane": t("Control plane"),
  infra: t("Infra"),
  worker: t("Worker"),
  other: t("Other"),
};
const COLUMNS = [
  t("Node"),
  t("Role"),
  t("Status"),
  t("CPU request"),
  t("CPU usage"),
  t("Memory request"),
  t("Memory usage"),
  t("Pods"),
  t("Last seen"),
];

function Share({ node, used, capacity, format }: ShareProps) {
  const value = node.values[used];
  const total = node.values[capacity];
  if (value === undefined) return <span className="text-muted">{t("No data")}</span>;
  return (
    <>
      {total ? formatPercent((value / total) * 100) : t("Unknown share")}
      <p className="text-muted">{format(value)}</p>
    </>
  );
}

interface ShareProps {
  node: NodeState;
  used: string;
  capacity: string;
  format: (value: number) => string;
}

interface NodeTableProps {
  nodes: NodeState[];
  selected: string;
  onSelect: (node: string) => void;
}

export function NodeTable({ nodes, selected, onSelect }: NodeTableProps) {
  const cores = (value: number) => t("{value} cores", { value: formatCores(value) });
  return (
    <Table label={t("Nodes")} columns={COLUMNS}>
      {nodes.map((node) => {
        const { icon: Icon, label, color } = STATUS[node.status];
        return (
          <tr key={node.node} className="align-top whitespace-nowrap tabular-nums">
            <RowHeader>
              <button
                type="button"
                aria-label={t("Show history of {node}", { node: node.node })}
                aria-pressed={selected === node.node}
                className="text-observed underline-offset-4 hover:underline aria-pressed:underline"
                onClick={() => {
                  onSelect(node.node);
                }}
              >
                {node.node}
              </button>
            </RowHeader>
            <td>{ROLES[node.role]}</td>
            <td>
              <span className={`inline-flex items-center gap-1.5 font-medium ${color}`}>
                <Icon className="size-4" aria-hidden="true" />
                {label}
              </span>
            </td>
            {node.status === "removed" ? (
              <td colSpan={5} className="text-muted">
                {t("Other nodes kept reporting after its last measurement.")}
              </td>
            ) : (
              <>
                <td>
                  <Share
                    node={node}
                    used="node_cpu_request"
                    capacity="node_cpu_allocatable"
                    format={cores}
                  />
                </td>
                <td>
                  <Share
                    node={node}
                    used="node_cpu_usage"
                    capacity="node_cpu_allocatable"
                    format={cores}
                  />
                </td>
                <td>
                  <Share
                    node={node}
                    used="node_memory_request"
                    capacity="node_memory_allocatable"
                    format={formatBytes}
                  />
                </td>
                <td>
                  <Share
                    node={node}
                    used="node_memory_usage"
                    capacity="node_memory_allocatable"
                    format={formatBytes}
                  />
                </td>
                <td>
                  <Share
                    node={node}
                    used="node_pods"
                    capacity="node_pods_max"
                    format={formatCount}
                  />
                </td>
              </>
            )}
            <td>{formatTime(node.last_seen)}</td>
          </tr>
        );
      })}
    </Table>
  );
}
