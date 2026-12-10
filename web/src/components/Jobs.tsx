import { useMemo, useState } from "react";
import { useData } from "../hooks";
import { fileUrl } from "../api";
import type { JobSummary } from "../types";
import { usd, when } from "../util";
import { Pill } from "./Conversations";
import { Icon } from "./Icons";

type GalleryVideo = {
  id: string;
  concept: string;
  title?: string;
  featured: boolean;
  thumbnail: string | null;
  thumbnail_version: string | null;
  production_cost: number | null;
};

type OverviewData = {
  jobs: JobSummary[];
  cost_history: Pick<JobSummary, "created_at" | "cost" | "state">[];
  videos: GalleryVideo[];
};

export function Overview({ go }: { go: (to: string) => void }) {
  const { data } = useData<OverviewData>("/api/overview");
  const jobs = data?.jobs ?? [];
  const history = data?.cost_history ?? [];
  const videos = data?.videos ?? [];

  const k = useMemo(() => {
    const month = new Date(); month.setDate(1); month.setHours(0, 0, 0, 0);
    const monthJobs = history.filter((j) => j.created_at * 1000 >= month.getTime());
    const done = videos.filter((video) => video.featured);
    const recordedCosts = done.flatMap((video) => video.production_cost === null ? [] : [video.production_cost]);
    return {
      active: jobs.filter((j) => j.running || j.queued).length,
      waiting: jobs.filter((j) => j.awaiting && !j.running && !j.queued),
      done: done.length,
      monthCost: monthJobs.reduce((n, j) => n + j.cost, 0),
      perDone: recordedCosts.length ? recordedCosts.reduce((sum, cost) => sum + cost, 0) / recordedCosts.length : null,
      recordedCount: recordedCosts.length,
      failed: jobs.filter((j) => j.state === "ESCALATED"),
    };
  }, [jobs, history, videos]);

  const todo = [...jobs.filter((j) => j.running || j.queued), ...k.waiting, ...k.failed];
  const open = (j: JobSummary) => go(j.conv_id ? `/c/${j.conv_id}` : `/jobs/${j.id}`);

  return (
    <div className="page">
      <header className="page-head">
        <h1>홈</h1>
        <span className="grow" />
        <button className="btn sm primary" onClick={() => go("/c/new")}><Icon name="plus" size={14} />새 영상 요청</button>
      </header>

      <div className="kpis">
        <Kpi label="실행 중" value={String(k.active)} note={k.active ? "지금 돌고 있어요" : "쉬는 중"} tone={k.active ? "run" : "idle"} />
        <Kpi label="승인 대기" value={String(k.waiting.length)} note={k.waiting.length ? "확인이 필요해요" : "없음"} tone={k.waiting.length ? "wait" : "idle"} />
        <Kpi label="완성 영상 · 대표작" value={`${k.done}편`} note={k.perDone === null ? "제작비 기록 없음" :
          `1편당 평균 ${usd(k.perDone)}${k.recordedCount < k.done ? ` · ${k.recordedCount}편 기준` : ""}`} tone="ok" />
        <Kpi label="이번 달 LLM 비용" value={usd(k.monthCost)} note={`전체 ${history.length}개 작업`} tone="idle" />
      </div>

      <section className="card">
        <div className="card-title"><span>지금 할 일</span></div>
        <div className="todo">
          {todo.slice(0, 6).map((j) => (
            <button key={j.id} className="todo-item" onClick={() => open(j)}>
              <span className={`dot ${j.running ? "run" : j.awaiting ? "wait" : j.state === "ESCALATED" ? "bad" : ""}`} />
              <span className="grow ellipsis">{j.title ?? j.concept}</span>
              <span className="xs muted">{j.running ? "실행 중" : j.queued ? "대기열" : j.awaiting ? "승인하기" : "확인 필요"}</span>
            </button>
          ))}
          {todo.length === 0 && <div className="muted small">할 일이 없어요. 새 영상을 요청해 보세요.</div>}
        </div>
      </section>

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

export function Gallery({ go }: { go: (to: string) => void }) {
  const { data, error } = useData<OverviewData>("/api/overview");
  const videos = data?.videos ?? [];

  return (
    <div className="page">
      <header className="page-head"><h1>갤러리</h1></header>
      {error && <div className="empty err">{error}</div>}
      {!error && !data && <div className="empty">불러오는 중…</div>}
      {data && !videos.length && <div className="empty">완성 영상이 없어요.</div>}
      <div className="gallery-grid">
        {videos.map((video) => (
          <article className="card gallery-card" key={video.id}>
            <video className="gallery-video" controls playsInline preload="none"
              aria-label={video.title ?? video.concept} src={fileUrl(video.id, "final.mp4")}
              poster={video.thumbnail ? fileUrl(video.id, video.thumbnail, video.thumbnail_version) : undefined} />
            <div className="gallery-caption">
              <button className="gallery-title" onClick={() => go(`/jobs/${video.id}`)}>{video.title ?? video.concept}</button>
              <a className="link xs" href={fileUrl(video.id, "final.mp4")} download={`${video.title ?? video.concept}.mp4`}>받기</a>
            </div>
          </article>
        ))}
      </div>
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
              <td><b>{j.title ?? j.concept}</b>{!j.conv_id && <span className="xs muted"> · 터미널</span>}</td>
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
  const { data } = useData<OverviewData>("/api/overview");
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const jobs = data?.jobs ?? [];
  const shown = jobs.filter((j) => {
    if (q && !j.concept.includes(q) && !j.title?.includes(q) && !j.id.includes(q)) return false;
    switch (filter) {
      case "active": return j.running || j.queued;
      case "waiting": return !!j.awaiting;
      case "done": return j.state === "DONE";
      case "failed": return j.state === "ESCALATED";
      default: return true;
    }
  });
  const total = (data?.cost_history ?? []).reduce((n, j) => n + j.cost, 0);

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
          <span className="small muted">전체 사용 비용 <b className="mono">{usd(total)}</b></span>
        </div>
        <JobTable jobs={shown} onOpen={onOpen} />
      </section>
    </div>
  );
}
