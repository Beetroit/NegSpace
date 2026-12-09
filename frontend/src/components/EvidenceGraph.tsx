"use client";

import "@xyflow/react/dist/style.css";

import {
  Background,
  Controls,
  type Edge,
  type Node,
  ReactFlow,
} from "@xyflow/react";
import { useMemo } from "react";

import type {
  EvidenceGraph as EvidenceGraphModel,
  FindingRecord,
  Gate3Status,
  LensId,
} from "@/lib/types";

interface EvidenceGraphProps {
  graph: EvidenceGraphModel;
  findings: FindingRecord[];
  selectedFindingId: string | null;
  onSelectFinding: (findingId: string) => void;
  lensFilter: LensId | "ALL";
  proofFilter: Gate3Status | "ALL";
  minSeverity: number;
}

export function EvidenceGraph({
  graph,
  findings,
  selectedFindingId,
  onSelectFinding,
  lensFilter,
  proofFilter,
  minSeverity,
}: EvidenceGraphProps) {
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

  const { nodes, edges } = useMemo(() => {
    const filteredNodes = graph.nodes.filter((n) => allowedFindingIds.has(n.finding_id));
    const filteredEdges = graph.edges.filter((e) => {
      const src = filteredNodes.find((n) => n.id === e.source);
      const tgt = filteredNodes.find((n) => n.id === e.target);
      return Boolean(src && tgt);
    });

    // Deterministic cluster layout by finding_id
    const findingOrder = Array.from(new Set(filteredNodes.map((n) => n.finding_id)));
    const convCountByFinding = new Map<string, number>();

    const flowNodes: Node[] = filteredNodes.map((n) => {
      const fIdx = findingOrder.indexOf(n.finding_id);
      const baseY = fIdx * 240;
      const isSelected = n.finding_id === selectedFindingId;

      let x = 40;
      let y = baseY;
      let borderColor = "#22D3EE";
      let bgColor = "#0B1622";
      let badgeColor = "#22D3EE";

      if (n.node_type === "convention" || n.node_type === "spec") {
        const count = convCountByFinding.get(n.finding_id) ?? 0;
        convCountByFinding.set(n.finding_id, count + 1);
        x = 40;
        y = baseY + count * 68;
        if (n.node_type === "spec") {
          borderColor = "#F59E0B";
          bgColor = "#1C1509";
          badgeColor = "#F59E0B";
        }
      } else if (n.node_type === "violation") {
        x = 380;
        y = baseY + 40;
        borderColor = "#F43F5E";
        bgColor = "#200B14";
        badgeColor = "#F43F5E";
      } else if (n.node_type === "proof") {
        x = 740;
        y = baseY + 40;
        borderColor = "#10B981";
        bgColor = "#081C15";
        badgeColor = "#10B981";
      }

      return {
        id: n.id,
        position: { x, y },
        data: {
          label: (
            <div className="text-left">
              <div
                className="font-mono-code text-[10px] font-semibold uppercase"
                style={{ color: badgeColor }}
              >
                {n.node_type}
              </div>
              <div className="mt-0.5 truncate text-xs font-medium text-slate-100">
                {n.label}
              </div>
              <div className="font-mono-code mt-0.5 truncate text-[10px] text-slate-400">
                {n.file_path}
                {n.line_start ? `:${n.line_start}` : ""}
              </div>
            </div>
          ),
        },
        style: {
          width: 260,
          background: bgColor,
          border: `1.5px solid ${isSelected ? "#FFFFFF" : borderColor}`,
          borderRadius: 8,
          padding: "8px 10px",
          boxShadow: isSelected ? `0 0 18px ${borderColor}66` : "none",
          cursor: "pointer",
        },
      };
    });

    const flowEdges: Edge[] = filteredEdges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      animated: true,
      style: {
        stroke: e.edge_type === "proves_violation" ? "#10B981" : "#22D3EE",
        strokeWidth: 1.75,
      },
    }));

    return { nodes: flowNodes, edges: flowEdges };
  }, [graph, allowedFindingIds, selectedFindingId]);

  if (nodes.length === 0) {
    return (
      <div className="flex h-[520px] items-center justify-center rounded-lg border border-slate-800 bg-[#0B0F17] p-8 text-center">
        <div>
          <p className="font-mono-code text-sm text-slate-300">
            No verified evidence graph nodes match the current filters.
          </p>
          <p className="mt-2 text-xs text-slate-500">
            Run a live audit on <code className="text-cyan-400">/audit</code> or export a real run
            with <code className="text-cyan-400">make export-snapshots</code>.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="h-[540px] w-full overflow-hidden rounded-lg border border-slate-800 bg-[#070A0F]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        onNodeClick={(_, node) => {
          const match = graph.nodes.find((g) => g.id === node.id);
          if (match) {
            onSelectFinding(match.finding_id);
          }
        }}
      >
        <Background color="#1E293B" gap={20} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
