"use client";

import "@xyflow/react/dist/style.css";

import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import {
  AlertTriangle,
  BookOpen,
  Crosshair,
  FileText,
  Filter,
  Maximize2,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";

import { useTheme } from "@/components/ThemeProvider";
import { GATE3_META, LENS_META, severityTone } from "@/lib/format";
import type {
  EvidenceGraph as EvidenceGraphModel,
  EvidenceGraphNode,
  FindingRecord,
  Gate3Status,
  LensId,
} from "@/lib/types";

interface EvidenceNodeData extends Record<string, unknown> {
  nodeType: EvidenceGraphNode["node_type"];
  label: string;
  filePath: string;
  lineStart: number | null;
  severity: number | null;
  isSelected: boolean;
  isDimmed: boolean;
}

type CustomEvidenceNode = Node<EvidenceNodeData, "evidence">;

const NODE_STYLE_MAP: Record<
  EvidenceGraphNode["node_type"],
  {
    tag: string;
    accent: string;
    icon: typeof BookOpen;
  }
> = {
  convention: {
    tag: "Convention",
    accent: "text-blue-700 dark:text-blue-300",
    icon: BookOpen,
  },
  spec: {
    tag: "Specification",
    accent: "text-amber-700 dark:text-amber-300",
    icon: FileText,
  },
  violation: {
    tag: "Violation",
    accent: "text-red-700 dark:text-red-300",
    icon: AlertTriangle,
  },
  proof: {
    tag: "Proof",
    accent: "text-emerald-700 dark:text-emerald-300",
    icon: ShieldCheck,
  },
};

const EvidenceNodeComponent = memo(function EvidenceNode({
  data,
}: NodeProps<CustomEvidenceNode>) {
  const cfg = NODE_STYLE_MAP[data.nodeType];
  const Icon = cfg.icon;
  const sev = data.severity ? severityTone(data.severity) : null;

  return (
    <div
      className={`w-[260px] rounded-lg border bg-[var(--bg-surface)] px-3 py-2.5 transition-opacity duration-150 ${
        data.isSelected
          ? "border-[var(--accent)] shadow-xs"
          : "border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
      } ${data.isDimmed ? "opacity-40 hover:opacity-85" : "opacity-100"}`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-1.5 !w-1.5 !border-0 !bg-[var(--border-strong)]"
      />

      <div className="flex items-center justify-between gap-2">
        <span className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${cfg.accent}`}>
          <Icon className="h-3.5 w-3.5" />
          {cfg.tag}
        </span>

        {sev && data.severity ? (
          <span
            className={`tabular-nums inline-flex items-center gap-1 text-[11px] font-medium ${sev.text}`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${sev.dot}`} />
            S{data.severity}
          </span>
        ) : null}
      </div>

      <div className="mt-1.5 line-clamp-2 text-[13px] font-medium leading-snug text-[var(--ink-primary)]">
        {data.label}
      </div>

      <div className="font-mono-code mt-1.5 truncate text-[11px] text-[var(--ink-tertiary)]">
        {data.filePath}
        {data.lineStart ? `:${data.lineStart}` : ""}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!h-1.5 !w-1.5 !border-0 !bg-[var(--border-strong)]"
      />
    </div>
  );
});

const NODE_TYPES = { evidence: EvidenceNodeComponent };

function FlowCanvas({
  nodes,
  edges,
  graphNodes,
  selectedFindingId,
  focusSelected,
  focusNonce,
  onSelectFinding,
}: {
  nodes: CustomEvidenceNode[];
  edges: Edge[];
  graphNodes: EvidenceGraphNode[];
  selectedFindingId: string | null;
  focusSelected: boolean;
  focusNonce: number;
  onSelectFinding: (findingId: string) => void;
}) {
  const { fitView } = useReactFlow();
  const nodesInitialized = useNodesInitialized();
  const wrapperRef = useRef<HTMLDivElement>(null);
  const [rfNodes, setRfNodes, onNodesChange] = useNodesState<CustomEvidenceNode>(nodes);

  useEffect(() => {
    setRfNodes((prev) => {
      const measuredById = new Map(prev.map((n) => [n.id, n.measured]));
      return nodes.map((n) => {
        const measured = measuredById.get(n.id);
        return measured ? { ...n, measured } : n;
      });
    });
  }, [nodes, setRfNodes]);

  const selectedChainNodes = useMemo(() => {
    if (!focusSelected || !selectedFindingId) return undefined;
    const matched = graphNodes
      .filter((n) => n.finding_id === selectedFindingId)
      .map((n) => ({ id: n.id }));
    return matched.length > 0 ? matched : undefined;
  }, [focusSelected, graphNodes, selectedFindingId]);

  useEffect(() => {
    if (!nodesInitialized) return;
    const raf = requestAnimationFrame(() => {
      void fitView({
        nodes: selectedChainNodes,
        padding: selectedChainNodes ? 0.25 : 0.16,
        maxZoom: 1.05,
        duration: 300,
      });
    });
    return () => cancelAnimationFrame(raf);
  }, [fitView, nodesInitialized, selectedChainNodes, rfNodes.length, focusNonce]);

  useEffect(() => {
    const el = wrapperRef.current;
    if (!el || typeof ResizeObserver === "undefined" || !nodesInitialized) return;
    let prevW = el.clientWidth;
    let prevH = el.clientHeight;
    let raf = 0;
    const ro = new ResizeObserver(() => {
      const nextW = el.clientWidth;
      const nextH = el.clientHeight;
      if (nextW === prevW && nextH === prevH) return;
      prevW = nextW;
      prevH = nextH;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        void fitView({
          nodes: selectedChainNodes,
          padding: selectedChainNodes ? 0.25 : 0.16,
          maxZoom: 1.05,
          duration: 120,
        });
      });
    });
    ro.observe(el);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [fitView, nodesInitialized, selectedChainNodes]);

  return (
    <div ref={wrapperRef} className="h-full w-full">
      <ReactFlow
        nodes={rfNodes}
        edges={edges}
        onNodesChange={onNodesChange}
        nodeTypes={NODE_TYPES}
        minZoom={0.18}
        maxZoom={1.5}
        onNodeClick={(_, node) => {
          const match = graphNodes.find((g) => g.id === node.id);
          if (match) {
            onSelectFinding(match.finding_id);
          }
        }}
      >
        <Background color="var(--grid-dot)" gap={22} size={1} />
        <Controls showInteractive={false} position="bottom-left" />
      </ReactFlow>
    </div>
  );
}

interface EvidenceGraphProps {
  graph: EvidenceGraphModel;
  findings: FindingRecord[];
  selectedFindingId: string | null;
  focusNonce?: number;
  onSelectFinding: (findingId: string) => void;
  lensFilter: LensId | "ALL";
  onLensFilterChange: (val: LensId | "ALL") => void;
  proofFilter: Gate3Status | "ALL";
  onProofFilterChange: (val: Gate3Status | "ALL") => void;
  minSeverity: number;
  onMinSeverityChange: (val: number) => void;
}

export function EvidenceGraph({
  graph,
  findings,
  selectedFindingId,
  focusNonce = 0,
  onSelectFinding,
  lensFilter,
  onLensFilterChange,
  proofFilter,
  onProofFilterChange,
  minSeverity,
  onMinSeverityChange,
}: EvidenceGraphProps) {
  const { theme } = useTheme();
  const [focusMode, setFocusMode] = useState<"auto" | "all">("auto");
  const lastFocusNonceRef = useRef(focusNonce);
  const lastSelectedRef = useRef(selectedFindingId);

  useEffect(() => {
    if (
      focusNonce !== lastFocusNonceRef.current ||
      selectedFindingId !== lastSelectedRef.current
    ) {
      lastFocusNonceRef.current = focusNonce;
      lastSelectedRef.current = selectedFindingId;
      setFocusMode("auto");
    }
  }, [focusNonce, selectedFindingId]);
  const hasActiveFilters =
    lensFilter !== "ALL" || proofFilter !== "ALL" || minSeverity > 1;

  const allowedFindingIds = useMemo(() => {
    const ids = new Set<string>();
    for (const f of findings) {
      if (lensFilter !== "ALL" && f.lens_id !== lensFilter) continue;
      const g3 = f.gate3?.status ?? "PENDING";
      if (proofFilter !== "ALL" && g3 !== proofFilter) continue;
      const sev = f.gate2?.scores?.severity_score ?? f.severity_hint;
      if (sev < minSeverity) continue;
      ids.add(f.id);
    }
    return ids;
  }, [findings, lensFilter, proofFilter, minSeverity]);

  const { nodes, edges, findingCount } = useMemo(() => {
    const filteredNodes = graph.nodes.filter((n) => allowedFindingIds.has(n.finding_id));
    const nodeById = new Map(filteredNodes.map((n) => [n.id, n]));
    const filteredEdges = graph.edges.filter(
      (e) => nodeById.has(e.source) && nodeById.has(e.target),
    );

    const nodesFindingIds = new Set(filteredNodes.map((n) => n.finding_id));
    const orderedFromFindings = findings
      .map((f) => f.id)
      .filter((fid) => nodesFindingIds.has(fid));
    const orderedSet = new Set(orderedFromFindings);
    const remainingIds = Array.from(nodesFindingIds).filter((fid) => !orderedSet.has(fid));
    const findingOrder = [...orderedFromFindings, ...remainingIds];

    // Compute dynamic Y offset per finding cluster so multi-citation findings never collide
    const convTotals = new Map<string, number>();
    for (const n of filteredNodes) {
      if (n.node_type === "convention" || n.node_type === "spec") {
        convTotals.set(n.finding_id, (convTotals.get(n.finding_id) ?? 0) + 1);
      }
    }

    const clusterPos = new Map<string, { x: number; y: number }>();
    const useTwoCols = findingOrder.length > 4;
    const colY = [40, 40];
    for (const fid of findingOrder) {
      const col = useTwoCols ? (colY[0] <= colY[1] ? 0 : 1) : 0;
      const cCount = Math.max(1, convTotals.get(fid) ?? 1);
      const clusterH = Math.max(200, cCount * 106 + 56);
      clusterPos.set(fid, { x: col * 1100, y: colY[col] });
      colY[col] += clusterH;
    }

    const convCountByFinding = new Map<string, number>();
    const flowNodes: CustomEvidenceNode[] = filteredNodes.map((n) => {
      const origin = clusterPos.get(n.finding_id) ?? { x: 0, y: 40 };
      const cTotal = Math.max(1, convTotals.get(n.finding_id) ?? 1);
      const midOffsetY = ((cTotal - 1) * 106) / 2;
      const isSelected = n.finding_id === selectedFindingId;
      const isDimmed = Boolean(selectedFindingId) && !isSelected;

      let x = origin.x + 40;
      let y = origin.y;

      if (n.node_type === "convention" || n.node_type === "spec") {
        const count = convCountByFinding.get(n.finding_id) ?? 0;
        convCountByFinding.set(n.finding_id, count + 1);
        x = origin.x + 40;
        y = origin.y + count * 106;
      } else if (n.node_type === "violation") {
        x = origin.x + 380;
        y = origin.y + midOffsetY;
      } else if (n.node_type === "proof") {
        x = origin.x + 720;
        y = origin.y + midOffsetY;
      }

      const displayLabel =
        n.node_type === "proof" && n.label in GATE3_META
          ? GATE3_META[n.label as Gate3Status].label
          : n.label;

      return {
        id: n.id,
        type: "evidence",
        position: { x, y },
        data: {
          nodeType: n.node_type,
          label: displayLabel,
          filePath: n.file_path,
          lineStart: n.line_start,
          severity: n.severity,
          isSelected,
          isDimmed,
        },
      };
    });

    const accentStroke = theme === "dark" ? "#5B8DEF" : "#1D4ED8";
    const proofStroke = theme === "dark" ? "#34D399" : "#15803D";
    const idleStroke = theme === "dark" ? "#3A4150" : "#B8BDC7";

    const flowEdges: Edge[] = filteredEdges.map((e) => {
      const srcNode = nodeById.get(e.source);
      const isSelected = Boolean(srcNode && srcNode.finding_id === selectedFindingId);
      const isDimmed = Boolean(selectedFindingId) && !isSelected;
      const isProof = e.edge_type === "proves_violation";

      return {
        id: e.id,
        source: e.source,
        target: e.target,
        type: "smoothstep",
        animated: isSelected,
        style: {
          stroke: isSelected ? (isProof ? proofStroke : accentStroke) : idleStroke,
          strokeWidth: isSelected ? 2 : 1.25,
          opacity: isDimmed ? 0.25 : 0.9,
        },
      };
    });

    return { nodes: flowNodes, edges: flowEdges, findingCount: findingOrder.length };
  }, [graph, findings, allowedFindingIds, selectedFindingId, theme]);

  const shouldFocusSelected = focusMode === "auto" && Boolean(selectedFindingId);

  return (
    <div className="relative h-full min-h-[460px] w-full overflow-hidden bg-[var(--bg-canvas)]">
      {/* Compact Floating Toolbar */}
      <div className="pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-wrap items-center justify-between gap-2">
        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 shadow-sm">
          <Filter className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />

          <select
            id="graph-lens-filter"
            name="lensFilter"
            aria-label="Filter by lens"
            value={lensFilter}
            onChange={(e) => onLensFilterChange(e.target.value as LensId | "ALL")}
            className="rounded bg-[var(--bg-subtle)] px-2 py-1 text-xs text-[var(--ink-primary)] focus:outline-none"
          >
            <option value="ALL">All Lenses</option>
            {(Object.keys(LENS_META) as LensId[]).map((id) => (
              <option key={id} value={id}>
                {LENS_META[id].shortLabel}
              </option>
            ))}
          </select>

          <select
            id="graph-proof-filter"
            name="proofFilter"
            aria-label="Filter by proof status"
            value={proofFilter}
            onChange={(e) => onProofFilterChange(e.target.value as Gate3Status | "ALL")}
            className="rounded bg-[var(--bg-subtle)] px-2 py-1 text-xs text-[var(--ink-primary)] focus:outline-none"
          >
            <option value="ALL">All Proofs</option>
            {(["VERIFIED_RED_GREEN", "VERIFIED_RED_ONLY", "SNAP_VERIFIED_STATIC"] as const).map(
              (st) => (
                <option key={st} value={st}>
                  {GATE3_META[st].shortLabel}
                </option>
              ),
            )}
          </select>

          <select
            id="graph-severity-filter"
            name="minSeverity"
            aria-label="Minimum severity"
            value={minSeverity}
            onChange={(e) => onMinSeverityChange(Number(e.target.value))}
            className="tabular-nums rounded bg-[var(--bg-subtle)] px-2 py-1 text-xs text-[var(--ink-primary)] focus:outline-none"
          >
            {[1, 2, 3, 4, 5].map((s) => (
              <option key={s} value={s}>
                Severity {s}+
              </option>
            ))}
          </select>

          {hasActiveFilters ? (
            <button
              type="button"
              onClick={() => {
                onLensFilterChange("ALL");
                onProofFilterChange("ALL");
                onMinSeverityChange(1);
              }}
              title="Reset filters"
              className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
            >
              <RotateCcw className="h-3 w-3" />
              <span className="hidden sm:inline">Reset</span>
            </button>
          ) : null}
        </div>

        {findingCount > 1 ? (
          <button
            type="button"
            onClick={() => setFocusMode((prev) => (prev === "auto" ? "all" : "auto"))}
            className="pointer-events-auto inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs font-medium text-[var(--ink-secondary)] shadow-sm transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]"
          >
            {focusMode === "auto" ? (
              <>
                <Maximize2 className="h-3.5 w-3.5" />
                <span>View all ({findingCount})</span>
              </>
            ) : (
              <>
                <Crosshair className="h-3.5 w-3.5 text-[var(--accent)]" />
                <span>Focus selected</span>
              </>
            )}
          </button>
        ) : null}
      </div>

      {nodes.length === 0 ? (
        <div className="flex h-full min-h-[460px] flex-col items-center justify-center p-8 text-center">
          <Filter className="h-5 w-5 text-[var(--ink-tertiary)]" />
          <p className="mt-3 text-sm font-medium text-[var(--ink-primary)]">
            No findings match current filters
          </p>
          <p className="mt-1 text-xs text-[var(--ink-tertiary)]">
            Clear filters or pick another repository.
          </p>
        </div>
      ) : (
        <ReactFlowProvider>
          <FlowCanvas
            nodes={nodes}
            edges={edges}
            graphNodes={graph.nodes}
            selectedFindingId={selectedFindingId}
            focusSelected={shouldFocusSelected}
            focusNonce={focusNonce}
            onSelectFinding={onSelectFinding}
          />
        </ReactFlowProvider>
      )}

      {/* Clean Legend */}
      <div className="pointer-events-none absolute bottom-3 left-14 z-10 hidden items-center gap-3 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11px] text-[var(--ink-secondary)] sm:flex">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-blue-600 dark:bg-blue-400" />
          Convention
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-amber-600 dark:bg-amber-400" />
          Specification
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-red-600 dark:bg-red-400" />
          Violation
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
          Proof
        </span>
      </div>
    </div>
  );
}
