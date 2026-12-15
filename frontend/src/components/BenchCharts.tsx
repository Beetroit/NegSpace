"use client";

import { useMemo, useState } from "react";
import {
  AlertOctagon,
  Award,
  ChevronDown,
  ChevronUp,
  Clock,
  DollarSign,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useTheme } from "@/components/ThemeProvider";
import {
  formatCost,
  formatDuration,
  humanizeFailureMode,
  LENS_META,
} from "@/lib/format";
import type { BenchReport, BenchSystemMetrics } from "@/lib/types";

type EfficiencyMetric = "cache" | "cost" | "latency";

interface CustomTooltipPayloadItem {
  name?: string;
  value?: number;
  color?: string;
}

interface CustomTooltipProps {
  active?: boolean;
  label?: string;
  payload?: CustomTooltipPayloadItem[];
  suffix?: string;
  prefix?: string;
}

function ChartTooltip({
  active,
  label,
  payload,
  suffix = "",
  prefix = "",
}: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  return (
    <div className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 shadow-md">
      <div className="mb-1 text-xs font-semibold text-[var(--ink-primary)]">{label}</div>
      <div className="space-y-1">
        {payload.map((entry, idx) => (
          <div
            key={`${entry.name ?? idx}`}
            className="flex items-center justify-between gap-4 text-xs"
          >
            <span className="inline-flex items-center gap-1.5 text-[var(--ink-secondary)]">
              <span
                className="h-2 w-2 rounded-xs"
                style={{ backgroundColor: entry.color ?? "var(--accent)" }}
              />
              {entry.name}
            </span>
            <span className="tabular-nums font-semibold text-[var(--ink-primary)]">
              {prefix}
              {typeof entry.value === "number" ? entry.value : "—"}
              {suffix}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function shortSystemName(name: string): string {
  if (name.toLowerCase().includes("negspace")) return "NegSpace 4M";
  if (name.toLowerCase().includes("grep")) return "Grep-128K";
  return name;
}

function isNegSpaceSystem(s: BenchSystemMetrics): boolean {
  return s.system_name.toLowerCase().includes("negspace");
}

function systemMethodSubtitle(name: string): string | null {
  const lower = name.toLowerCase();
  if (lower.includes("negspace")) return "Savant 1.4 whole-repo + Snap 1.3 gate";
  if (lower.includes("rag")) return "BM25 + ONNX dense RRF · 64K cap";
  if (lower.includes("grep")) return "15-turn regex/read agent · 128K cap";
  return null;
}

function InlineBar({ value, color }: { value: number; color: string }) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div className="flex items-center gap-2">
      <span className="tabular-nums w-11 text-right text-xs font-medium text-[var(--ink-primary)]">
        {value.toFixed(1)}%
      </span>
      <div className="hidden h-1.5 w-16 overflow-hidden rounded-full bg-[var(--bg-subtle)] sm:block">
        <div
          className="h-full rounded-full transition-[width] duration-300"
          style={{ width: `${clamped}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

export function BenchCharts({ report }: { report: BenchReport }) {
  const { theme } = useTheme();
  const [effMetric, setEffMetric] = useState<EfficiencyMetric>("cache");
  const [missedOpen, setMissedOpen] = useState(false);

  const palette = useMemo(
    () =>
      theme === "dark"
        ? {
            recall: "#5B8DEF",
            precision: "#2DD4BF",
            f1: "#E5E7EB",
            muted: "#2E3442",
            axis: "#858D9C",
            tickLabel: "#D1D5DB",
            grid: "rgba(242, 243, 245, 0.07)",
            cursor: "rgba(255, 255, 255, 0.04)",
          }
        : {
            recall: "#1D4ED8",
            precision: "#0F766E",
            f1: "#111317",
            muted: "#D1D5DB",
            axis: "#666E7B",
            tickLabel: "#374151",
            grid: "rgba(17, 19, 23, 0.07)",
            cursor: "rgba(17, 19, 23, 0.03)",
          },
    [theme],
  );

  const negSpace = useMemo(
    () => report.systems.find(isNegSpaceSystem) ?? report.systems[report.systems.length - 1],
    [report.systems],
  );

  const ragSystem = useMemo(
    () => report.systems.find((s) => s.system_name.toLowerCase().includes("rag")) ?? null,
    [report.systems],
  );

  const grepSystem = useMemo(
    () => report.systems.find((s) => s.system_name.toLowerCase().includes("grep")) ?? null,
    [report.systems],
  );

  const bestBaseline = useMemo(() => {
    const others = report.systems.filter((s) => !isNegSpaceSystem(s));
    if (others.length === 0) return null;
    return others.reduce((best, cur) => (cur.f1_score > best.f1_score ? cur : best), others[0]);
  }, [report.systems]);

  const accuracyData = useMemo(
    () =>
      report.systems.map((s) => ({
        name: shortSystemName(s.system_name),
        recall: Number(s.recall_pct.toFixed(1)),
        precision: Number(s.precision_pct.toFixed(1)),
        f1: Number(s.f1_score.toFixed(1)),
      })),
    [report.systems],
  );

  const efficiencyData = useMemo(
    () =>
      report.systems.map((s) => ({
        name: shortSystemName(s.system_name),
        isFlagship: isNegSpaceSystem(s),
        cache: Number((s.cache_hit_pct ?? 0).toFixed(1)),
        cost: Number((s.total_cost_usd ?? 0).toFixed(4)),
        latency: Math.round(s.latency_s),
      })),
    [report.systems],
  );

  const failureBreakdown = useMemo(() => {
    const map = new Map<
      string,
      { mode: string; label: string; count: number; systems: Map<string, number> }
    >();
    for (const m of report.missed_cases) {
      const existing = map.get(m.failure_mode) ?? {
        mode: m.failure_mode,
        label: humanizeFailureMode(m.failure_mode),
        count: 0,
        systems: new Map<string, number>(),
      };
      existing.count += 1;
      const short = shortSystemName(m.system_name);
      existing.systems.set(short, (existing.systems.get(short) ?? 0) + 1);
      map.set(m.failure_mode, existing);
    }
    return Array.from(map.values()).sort((a, b) => b.count - a.count);
  }, [report.missed_cases]);

  const totalMissed = report.missed_cases.length;
  const recallDelta =
    negSpace && bestBaseline ? negSpace.recall_pct - bestBaseline.recall_pct : null;
  const f1Delta = negSpace && bestBaseline ? negSpace.f1_score - bestBaseline.f1_score : null;
  const ragF1Delta = negSpace && ragSystem ? negSpace.f1_score - ragSystem.f1_score : null;
  const grepF1Delta = negSpace && grepSystem ? negSpace.f1_score - grepSystem.f1_score : null;
  const negCachePct = negSpace?.cache_hit_pct ?? 0;

  const efficiencyCaption = useMemo(() => {
    if (effMetric === "cache") {
      const savantCalls = report.savant_calls ?? [];
      const warmRatios = savantCalls
        .slice(1)
        .map((c) => c.cache_hit_ratio)
        .filter((r): r is number => r !== null);
      if (warmRatios.length > 0) {
        const minPct = (Math.min(...warmRatios) * 100).toFixed(2);
        const maxPct = (Math.max(...warmRatios) * 100).toFixed(1);
        return `Lenses 2–${savantCalls.length} hit ${minPct}%–${maxPct}% prefix cache via x-session-id pinning ($0.01/M cached).`;
      }
      return negCachePct >= 75
        ? "Lenses 2–5 hit ~100% prefix cache via x-session-id pinning; RAG caches 0% across chunks."
        : "Prompt prefix cache hit rate across sequential sweeps.";
    }
    if (effMetric === "cost") {
      return `Full ${
        report.corpus_tokens >= 1_000_000
          ? `${(report.corpus_tokens / 1_000_000).toFixed(2)}M`
          : `${Math.round(report.corpus_tokens / 1_000)}K`
      } × 5 lenses for ${formatCost(negSpace?.total_cost_usd ?? null)} total (RAG/Grep inspect ≤128K slices).`;
    }
    const grepMissed = report.missed_cases.filter((m) =>
      m.system_name.toLowerCase().includes("grep"),
    ).length;
    return `5 whole-repo sweeps in ${formatDuration(negSpace?.latency_s ?? 0)}; Grep exits in ${formatDuration(grepSystem?.latency_s ?? 0)} after missing ${grepMissed}/${report.planted_defects_count} defects.`;
  }, [effMetric, grepSystem, negCachePct, negSpace, report]);

  return (
    <div className="space-y-5">
      {/* Hairline Summary Strip (No multi-colored box soup) */}
      {negSpace ? (
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--border-hairline)] lg:grid-cols-4">
          <div className="bg-[var(--bg-surface)] px-4 py-3.5 sm:px-5">
            <div className="text-xs text-[var(--ink-secondary)]">NegSpace Recall</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="tabular-nums text-2xl font-semibold tracking-tight text-[var(--ink-primary)] sm:text-[28px]">
                {negSpace.recall_pct.toFixed(0)}%
              </span>
              {recallDelta !== null ? (
                <span className="tabular-nums text-xs font-medium text-emerald-700 dark:text-emerald-400">
                  +{recallDelta.toFixed(1)}% vs RAG
                </span>
              ) : null}
            </div>
          </div>

          <div className="bg-[var(--bg-surface)] px-4 py-3.5 sm:px-5">
            <div className="text-xs text-[var(--ink-secondary)]">F1 Score</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="tabular-nums text-2xl font-semibold tracking-tight text-[var(--ink-primary)] sm:text-[28px]">
                {negSpace.f1_score.toFixed(1)}
              </span>
              {ragF1Delta !== null && grepF1Delta !== null ? (
                <span className="tabular-nums text-xs font-medium text-emerald-700 dark:text-emerald-400">
                  +{ragF1Delta.toFixed(1)} vs RAG · +{grepF1Delta.toFixed(1)} vs Grep
                </span>
              ) : f1Delta !== null ? (
                <span className="tabular-nums text-xs font-medium text-emerald-700 dark:text-emerald-400">
                  +{f1Delta.toFixed(1)}
                </span>
              ) : null}
            </div>
          </div>

          <div className="bg-[var(--bg-surface)] px-4 py-3.5 sm:px-5">
            <div className="text-xs text-[var(--ink-secondary)]">Prompt Cache Hit</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="tabular-nums text-2xl font-semibold tracking-tight text-[var(--ink-primary)] sm:text-[28px]">
                {(negSpace.cache_hit_pct ?? 0).toFixed(0)}%
              </span>
              <span className="text-xs text-[var(--ink-tertiary)]">
                {negCachePct >= 75 ? "~100% on Lenses 2–5" : "across lenses"}
              </span>
            </div>
          </div>

          <div className="bg-[var(--bg-surface)] px-4 py-3.5 sm:px-5">
            <div className="text-xs text-[var(--ink-secondary)]">Hallucination Rate</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="tabular-nums text-2xl font-semibold tracking-tight text-[var(--ink-primary)] sm:text-[28px]">
                {negSpace.hallucination_rate_pct.toFixed(0)}%
              </span>
              <span className="text-xs text-[var(--ink-tertiary)]">citation verified</span>
            </div>
          </div>
        </div>
      ) : null}

      {/* Primary Charts */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Accuracy Grouped Bar Chart */}
        <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5 xl:col-span-7">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[var(--ink-primary)]">
              Detection Accuracy
            </h2>
            <div className="flex items-center gap-3 text-xs text-[var(--ink-secondary)]">
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-xs"
                  style={{ backgroundColor: palette.recall }}
                />
                Recall
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-xs"
                  style={{ backgroundColor: palette.precision }}
                />
                Precision
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-xs"
                  style={{ backgroundColor: palette.f1 }}
                />
                F1
              </span>
            </div>
          </div>

          <div className="h-72 w-full sm:h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={accuracyData}
                margin={{ top: 20, right: 8, left: -16, bottom: 4 }}
                barGap={6}
              >
                <CartesianGrid vertical={false} stroke={palette.grid} />
                <XAxis
                  dataKey="name"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: palette.tickLabel, fontSize: 12, fontWeight: 500 }}
                />
                <YAxis
                  domain={[0, 100]}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: palette.axis, fontSize: 11 }}
                  tickFormatter={(v: number) => `${v}%`}
                />
                <Tooltip
                  cursor={{ fill: palette.cursor, radius: 4 }}
                  content={<ChartTooltip suffix="%" />}
                />
                <Bar
                  dataKey="recall"
                  name="Recall"
                  fill={palette.recall}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={40}
                  isAnimationActive={false}
                >
                  <LabelList
                    dataKey="recall"
                    position="top"
                    formatter={(v: number) => `${v.toFixed(1)}%`}
                    style={{
                      fill: palette.axis,
                      fontSize: 11,
                      fontVariantNumeric: "tabular-nums",
                    }}
                  />
                </Bar>
                <Bar
                  dataKey="precision"
                  name="Precision"
                  fill={palette.precision}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={40}
                  isAnimationActive={false}
                >
                  <LabelList
                    dataKey="precision"
                    position="top"
                    formatter={(v: number) => `${v.toFixed(1)}%`}
                    style={{
                      fill: palette.axis,
                      fontSize: 11,
                      fontVariantNumeric: "tabular-nums",
                    }}
                  />
                </Bar>
                <Bar
                  dataKey="f1"
                  name="F1"
                  fill={palette.f1}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={40}
                  isAnimationActive={false}
                >
                  <LabelList
                    dataKey="f1"
                    position="top"
                    formatter={(v: number) => v.toFixed(1)}
                    style={{
                      fill: palette.tickLabel,
                      fontSize: 11,
                      fontWeight: 600,
                      fontVariantNumeric: "tabular-nums",
                    }}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Efficiency Switcher Chart */}
        <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5 xl:col-span-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[var(--ink-primary)]">
              System Efficiency
            </h2>
            <div className="inline-flex rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5 text-xs">
              {(
                [
                  { id: "cache", label: "Cache", icon: Zap },
                  { id: "cost", label: "Cost", icon: DollarSign },
                  { id: "latency", label: "Time", icon: Clock },
                ] as const
              ).map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setEffMetric(id)}
                  className={`inline-flex items-center gap-1 rounded px-2.5 py-1 font-medium transition-colors duration-150 ${
                    effMetric === id
                      ? "bg-[var(--bg-surface)] text-[var(--ink-primary)] shadow-xs"
                      : "text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                  }`}
                >
                  <Icon className="h-3 w-3" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="h-72 w-full sm:h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={efficiencyData}
                margin={{ top: 20, right: 10, left: -10, bottom: 4 }}
              >
                <CartesianGrid vertical={false} stroke={palette.grid} />
                <XAxis
                  dataKey="name"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: palette.tickLabel, fontSize: 12, fontWeight: 500 }}
                />
                <YAxis
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: palette.axis, fontSize: 11 }}
                  domain={effMetric === "cache" ? [0, 100] : [0, "auto"]}
                  tickFormatter={(v: number) => {
                    if (effMetric === "cache") return `${v}%`;
                    if (effMetric === "cost") return `$${v}`;
                    return `${v}s`;
                  }}
                />
                <Tooltip
                  cursor={{ fill: palette.cursor, radius: 4 }}
                  content={
                    <ChartTooltip
                      prefix={effMetric === "cost" ? "$" : ""}
                      suffix={effMetric === "cache" ? "%" : effMetric === "latency" ? "s" : ""}
                    />
                  }
                />
                <Bar
                  dataKey={effMetric}
                  name={
                    effMetric === "cache"
                      ? "Cache Hit"
                      : effMetric === "cost"
                        ? "Cost (USD)"
                        : "Duration"
                  }
                  radius={[4, 4, 0, 0]}
                  maxBarSize={52}
                  isAnimationActive={false}
                >
                  {efficiencyData.map((entry) => (
                    <Cell
                      key={entry.name}
                      fill={entry.isFlagship ? palette.recall : palette.muted}
                    />
                  ))}
                  <LabelList
                    dataKey={effMetric}
                    position="top"
                    formatter={(v: number) => {
                      if (effMetric === "cache") return `${v.toFixed(1)}%`;
                      if (effMetric === "cost") return `$${v.toFixed(3)}`;
                      return formatDuration(v);
                    }}
                    style={{
                      fill: palette.tickLabel,
                      fontSize: 11,
                      fontVariantNumeric: "tabular-nums",
                    }}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2.5 border-t border-[var(--border-hairline)] pt-2.5 text-[11px] text-[var(--ink-tertiary)]">
            {efficiencyCaption}
          </p>
        </div>
      </div>

      {/* Bottom Row: Missed Cases & Table */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Retrieval Failure Breakdown */}
        <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5 xl:col-span-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--ink-primary)]">
              <AlertOctagon className="h-4 w-4 text-red-600 dark:text-red-400" />
              Missed Defect Causes
            </h2>
            <span className="tabular-nums text-xs font-medium text-red-700 dark:text-red-300">
              {totalMissed} total
            </span>
          </div>

          {failureBreakdown.length === 0 ? (
            <p className="py-8 text-center text-xs text-[var(--ink-tertiary)]">
              No missed cases recorded.
            </p>
          ) : (
            <div className="space-y-4">
              {failureBreakdown.map((item) => {
                const pct = totalMissed > 0 ? Math.round((item.count / totalMissed) * 100) : 0;
                const breakdownText = Array.from(item.systems.entries())
                  .map(([sys, cnt]) => `${sys}: ${cnt}`)
                  .join(" · ");

                return (
                  <div key={item.mode} className="space-y-1.5">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-medium text-[var(--ink-primary)]">{item.label}</span>
                      <span className="tabular-nums shrink-0 font-medium text-red-700 dark:text-red-300">
                        {item.count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                      <div
                        className="h-full rounded-full bg-red-600 dark:bg-red-400 transition-[width] duration-300"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="text-[11px] text-[var(--ink-tertiary)]">{breakdownText}</div>
                  </div>
                );
              })}

              <div className="border-t border-[var(--border-hairline)] pt-3">
                <button
                  type="button"
                  onClick={() => setMissedOpen((prev) => !prev)}
                  className="flex w-full items-center justify-between text-xs font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:text-[var(--ink-primary)]"
                >
                  <span>Inspect missed cases ({totalMissed})</span>
                  {missedOpen ? (
                    <ChevronUp className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" />
                  )}
                </button>

                {missedOpen ? (
                  <div className="mt-2.5 max-h-60 divide-y divide-[var(--border-hairline)] overflow-y-auto border-t border-[var(--border-hairline)]">
                    {report.missed_cases.map((mc, idx) => {
                      const lens = LENS_META[mc.lens_id];
                      return (
                        <div key={`${mc.system_name}-${mc.defect_id}-${idx}`} className="py-2.5 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono-code text-[11px] text-[var(--ink-tertiary)]">
                              {shortSystemName(mc.system_name)} · {mc.defect_id}
                            </span>
                            <span className={`text-[11px] font-medium ${lens.color}`}>
                              {lens.shortLabel}
                            </span>
                          </div>
                          <div className="mt-0.5 font-medium text-[var(--ink-primary)]">
                            {mc.defect_title}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : null}
              </div>
            </div>
          )}
        </div>

        {/* System Comparison Table */}
        <div className="overflow-hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] xl:col-span-7">
          <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-4 py-3.5 sm:px-5">
            <h2 className="text-sm font-semibold text-[var(--ink-primary)]">
              System Comparison
            </h2>
            <span className="text-xs text-[var(--ink-tertiary)]">Shared model backbone</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--ink-secondary)]">
                <tr>
                  <th className="px-4 py-2.5 font-medium">System</th>
                  <th className="px-3 py-2.5 font-medium">Recall</th>
                  <th className="px-3 py-2.5 font-medium">Precision</th>
                  <th className="px-3 py-2.5 font-medium">F1</th>
                  <th className="px-3 py-2.5 font-medium">Cache</th>
                  <th className="px-3 py-2.5 font-medium">Cost</th>
                  <th className="px-4 py-2.5 text-right font-medium">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {report.systems.map((s) => {
                  const flagship = isNegSpaceSystem(s);
                  return (
                    <tr
                      key={s.system_name}
                      className={
                        flagship
                          ? "bg-[var(--accent-tint)]"
                          : "hover:bg-[var(--bg-subtle)]"
                      }
                    >
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        <div className="inline-flex items-center gap-1.5">
                          {flagship ? <Award className="h-3.5 w-3.5 text-[var(--accent)]" /> : null}
                          <span>{shortSystemName(s.system_name)}</span>
                        </div>
                        {systemMethodSubtitle(s.system_name) ? (
                          <div className="mt-0.5 text-[11px] font-normal text-[var(--ink-tertiary)]">
                            {systemMethodSubtitle(s.system_name)}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-3 py-3">
                        <InlineBar value={s.recall_pct} color={palette.recall} />
                      </td>
                      <td className="px-3 py-3">
                        <InlineBar value={s.precision_pct} color={palette.precision} />
                      </td>
                      <td className="tabular-nums px-3 py-3 font-semibold text-[var(--ink-primary)]">
                        {s.f1_score.toFixed(1)}
                      </td>
                      <td className="tabular-nums px-3 py-3 text-[var(--ink-secondary)]">
                        {s.cache_hit_pct !== null ? `${s.cache_hit_pct.toFixed(1)}%` : "—"}
                      </td>
                      <td className="tabular-nums px-3 py-3 text-[var(--ink-secondary)]">
                        {formatCost(s.total_cost_usd)}
                      </td>
                      <td className="tabular-nums px-4 py-3 text-right text-[var(--ink-tertiary)]">
                        {formatDuration(s.latency_s)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
