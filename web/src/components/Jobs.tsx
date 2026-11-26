import { useMemo, useState } from "react";
import { useData } from "../hooks";
import type { JobSummary } from "../types";
import { usd, when } from "../util";
import { Pill } from "./Conversations";
import { Icon } from "./Icons";

const DAY = 86400;

function dayKey(ts: number) {
  const d = new Date(ts * 1000);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

/** 개요: 지금 상태, 최근 14일 비용, 할 일, 최근 작업 */
export function Overview({ go }: { go: (to: string) => void }) {
  const { data } = useData<JobSummary[]>("/api/jobs");
  const jobs = data ?? [];

  const k = useMemo(() => {
    const now = Date.now() / 1000;
    const month = new Date(); month.setDate(1); month.setHours(0, 0, 0, 0);
    const monthJobs = jobs.filter((j) => j.created_at * 1000 >= month.getTime());
    const done = jobs.filter((j) => j.state === "DONE");
    const days = Array.from({ length: 14 }, (_, i) => {
      const ts = now - (13 - i) * DAY;
      const key = dayKey(ts);
      const dayJobs = jobs.filter((j) => dayKey(j.created_at) === key);
      return { ts, cost: dayJobs.reduce((n, j) => n + j.cost, 0), count: dayJobs.length };
    });
    return {
      active: jobs.filter((j) => j.running || j.queued).length,
      waiting: jobs.filter((j) => j.awaiting && !j.running && !j.queued),
      done: done.length,
      monthCost: monthJobs.reduce((n, j) => n + j.cost, 0),
      perDone: done.length ? done.reduce((n, j) => n + j.cost, 0) / done.length : 0,
      days,
      max: Math.max(0.01, ...days.map((d) => d.cost)),
      failed: jobs.filter((j) => j.state === "ESCALATED"),
    };
  }, [jobs]);

  const todo = [...jobs.filter((j) => j.running || j.queued), ...k.waiting, ...k.failed];
  const open = (j: JobSummary) => go(j.conv_id ? `/c/${j.conv_id}` : `/jobs/${j.id}`);

  return (
    <div className="page">
      <header className="page-head">
        <h1>개요</h1>
        <span className="grow" />
        <button className="btn sm primary" onClick={() => go("/c/new")}><Icon name="plus" size={14} />새 영상 요청</button>
      </header>

      <div className="kpis">
        <Kpi label="실행 중" value={String(k.active)} note={k.active ? "지금 돌고 있어요" : "쉬는 중"} tone={k.active ? "run" : "idle"} />
        <Kpi label="승인 대기" value={String(k.waiting.length)} note={k.waiting.length ? "확인이 필요해요" : "없음"} tone={k.waiting.length ? "wait" : "idle"} />
        <Kpi label="완성 영상" value={String(k.done)} note={`1편당 평균 ${k.done ? usd(k.perDone) : "-"}`} tone="ok" />
        <Kpi label="이번 달 LLM 비용" value={usd(k.monthCost)} note={`전체 ${jobs.length}개 작업`} tone="idle" />
      </div>

      <div className="overview-grid">
        <section className="card">
          <div className="card-title">
            <span>최근 14일 비용</span>
            <span className="legend xs muted"><span className="swatch" />작업 시작일 기준</span>
          </div>
          <div className="bars">
            {k.days.map((d, i) => (
              <div key={i} className="bar-col" title={`${new Date(d.ts * 1000).toLocaleDateString("ko-KR")} · ${d.count}개 · ${usd(d.cost)}`}>
                <div className={`bar ${i >= 11 ? "recent" : ""} ${d.cost === 0 ? "zero" : ""}`} style={{ height: `${Math.max(3, (d.cost / k.max) * 100)}%` }} />
                <span className="xs muted">{new Date(d.ts * 1000).getDate()}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="card">
          <div className="card-title"><span>지금 할 일</span></div>
          <div className="todo">
            {todo.slice(0, 6).map((j) => (
              <button key={j.id} className="todo-item" onClick={() => open(j)}>
                <span className={`dot ${j.running ? "run" : j.awaiting ? "wait" : j.state === "ESCALATED" ? "bad" : ""}`} />
                <span className="grow ellipsis">{j.concept}</span>
                <span className="xs muted">{j.running ? "실행 중" : j.queued ? "대기열" : j.awaiting ? "승인하기" : "확인 필요"}</span>
              </button>
            ))}
            {todo.length === 0 && <div className="muted small">할 일이 없어요. 새 영상을 요청해 보세요.</div>}
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-title">
          <span>최근 작업</span>
          <button className="link small" onClick={() => go("/jobs")}>모두 보기</button>
        </div>
        <JobTable jobs={jobs.slice(0, 6)} onOpen={(id) => go(`/jobs/${id}`)} />
      </section>
    </div>
  );
}

function Kpi({ label, value, note, tone }: { label: string; value: string; note: string; tone: string }) {
  return (
    <section className="card kpi">
      <span className="small muted">{label}</span>
      <div className="row gap">
        <b className="kpi-value">{value}</b>
        <span className={`pill ${tone}`}>{note}</span>
      </div>
    </section>
  );
}

function JobTable({ jobs, onOpen }: { jobs: JobSummary[]; onOpen: (id: string) => void }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th>작업</th><th>개념</th><th>상태</th><th className="num">비용</th><th>영상</th><th>시작</th></tr>
        </thead>
        <tbody>
          {jobs.map((j) => (
            <tr key={j.id} onClick={() => onOpen(j.id)} className="clickable">
              <td className="mono muted">{j.id.slice(9)}</td>
              <td><b>{j.concept}</b>{!j.conv_id && <span className="xs muted"> · 터미널</span>}</td>
              <td>
                <Pill state={j.state} running={j.running} queued={j.queued} />
                {j.note && <div className="xs err clip" title={j.note}>{j.note}</div>}
              </td>
              <td className="num mono">{usd(j.cost)}</td>
              <td>{j.has_final ? <span className="pill ok">mp4</span> : <span className="muted">-</span>}</td>
              <td className="muted nowrap">{when(j.created_at)}</td>
            </tr>
          ))}
          {jobs.length === 0 && <tr><td colSpan={6} className="muted">작업이 없어요.</td></tr>}
        </tbody>
      </table>
    </div>
  );
}

type Filter = "all" | "active" | "waiting" | "done" | "failed";

export function JobsView({ onOpen }: { onOpen: (id: string) => void }) {
  const { data } = useData<JobSummary[]>("/api/jobs");
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const jobs = data ?? [];
  const shown = jobs.filter((j) => {
    if (q && !j.concept.includes(q) && !j.id.includes(q)) return false;
    switch (filter) {
      case "active": return j.running || j.queued;
      case "waiting": return !!j.awaiting;
      case "done": return j.state === "DONE";
      case "failed": return j.state === "ESCALATED";
      default: return true;
    }
  });
  const total = shown.reduce((n, j) => n + j.cost, 0);

  return (
    <div className="page">
      <header className="page-head">
        <h1>작업 기록</h1>
        <span className="grow" />
        <label className="search">
          <Icon name="search" />
          <input placeholder="개념이나 작업 번호" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
      </header>
      <div className="tabs page-tabs">
        {([["all", "전체"], ["active", "실행 중"], ["waiting", "승인 대기"], ["done", "완성"], ["failed", "확인 필요"]] as [Filter, string][]).map(([key, l]) => (
          <button key={key} className={filter === key ? "on" : ""} onClick={() => setFilter(key)}>{l}</button>
        ))}
      </div>
      <section className="card">
        <div className="card-title">
          <span>{shown.length}개 작업</span>
          <span className="small muted">비용 합계 <b className="mono">{usd(total)}</b></span>
        </div>
        <JobTable jobs={shown} onOpen={onOpen} />
      </section>
    </div>
  );
}
