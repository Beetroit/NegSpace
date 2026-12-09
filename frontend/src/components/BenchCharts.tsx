"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { BenchReport } from "@/lib/types";

export function BenchCharts({ report }: { report: BenchReport }) {
  const failureCounts = new Map<string, number>();
  for (const m of report.missed_cases) {
    failureCounts.set(m.failure_mode, (failureCounts.get(m.failure_mode) ?? 0) + 1);
  }
  const failureData = Array.from(failureCounts.entries()).map(([mode, count]) => ({
    mode,
    count,
  }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-[#0D1119] p-4">
          <h3 className="font-mono-code mb-4 text-xs font-semibold uppercase text-cyan-300">
            Recall % vs Precision % vs F1
          </h3>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={report.systems}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="system_name" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#090B10",
                    borderColor: "#334155",
                    fontSize: "12px",
                  }}
                />
                <Legend />
                <Bar dataKey="recall_pct" name="Recall %" fill="#22D3EE" />
                <Bar dataKey="precision_pct" name="Precision %" fill="#10B981" />
                <Bar dataKey="f1_score" name="F1 Score" fill="#F59E0B" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-slate-800 bg-[#0D1119] p-4">
          <h3 className="font-mono-code mb-4 text-xs font-semibold uppercase text-rose-300">
            Retrieval Failure-Mode Breakdown (Missed Ground Truth)
          </h3>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={failureData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis type="number" stroke="#94A3B8" fontSize={11} />
                <YAxis type="category" dataKey="mode" stroke="#94A3B8" width={220} fontSize={10} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#090B10",
                    borderColor: "#334155",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" name="Missed Defects" fill="#F43F5E" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#0D1119]">
        <table className="font-mono-code w-full text-left text-xs">
          <thead className="border-b border-slate-800 bg-[#090B10] text-slate-400">
            <tr>
              <th className="px-4 py-3">System</th>
              <th className="px-4 py-3">Recall</th>
              <th className="px-4 py-3">Precision</th>
              <th className="px-4 py-3">F1</th>
              <th className="px-4 py-3">Cost ($)</th>
              <th className="px-4 py-3">Cache Hit</th>
              <th className="px-4 py-3">Latency</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {report.systems.map((s) => (
              <tr key={s.system_name} className="text-slate-200">
                <td className="px-4 py-3 font-semibold">{s.system_name}</td>
                <td className="px-4 py-3 text-cyan-300">{s.recall_pct}%</td>
                <td className="px-4 py-3 text-emerald-300">{s.precision_pct}%</td>
                <td className="px-4 py-3">{s.f1_score}</td>
                <td className="px-4 py-3">
                  {s.total_cost_usd !== null ? `$${s.total_cost_usd.toFixed(4)}` : "—"}
                </td>
                <td className="px-4 py-3">
                  {s.cache_hit_pct !== null ? `${s.cache_hit_pct}%` : "—"}
                </td>
                <td className="px-4 py-3">{s.latency_s}s</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
