import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useData, useTick } from "../hooks";
import type { JobDetail, LogEvent } from "../types";
import { STATE_LABEL, usd, when } from "../util";
import { FinalView, OutlineView, PreviewView, ScriptView, StoryboardView, ThumbnailView } from "./Artifacts";
import { ResumeButton } from "./Chat";
import { Pill } from "./Conversations";
import { Icon, StageIcon } from "./Icons";

type Tab = "outputs" | "log" | "cost";

function useJobActions(job: JobDetail | null) {
  return async (path: string, confirmText?: string) => {
    if (!job || (confirmText && !confirm(confirmText))) return;
    try {
      await api.post(`/api/jobs/${job.id}/${path}`);
    } catch (e) {
      alert((e as Error).message);
    }
  };
}

function Actions({ job }: { job: JobDetail }) {
  const act = useJobActions(job);
  const active = !["DONE", "CANCELLED"].includes(job.state);
  if (!active) return null;
  return (
    <div className="row gap">
      {job.running && <button className="btn sm" onClick={() => act("stop")}>이 단계 끝나면 멈추기</button>}
      {!job.running && !job.queued && !job.awaiting && <ResumeButton jobId={job.id} />}
      <button className="btn sm ghost danger" onClick={() => act("cancel", "이 작업을 취소할까요? 되돌릴 수 없어요.")}>취소</button>
    </div>
  );
}

function DetailCard({ job, onOpenFull, onClose, actions = true }: { job: JobDetail; onOpenFull?: () => void; onClose?: () => void; actions?: boolean }) {
  const productionCost = job.cost + (job.original_cost ?? 0);
  const pct = Math.min(100, (productionCost / job.budget) * 100);
  return (
    <section className="card">
      <div className="card-title">
        <span className="row gap">{job.title ?? job.concept}<Pill state={job.state} running={job.running} queued={job.queued} /></span>
        {onClose && <button className="icon-btn side-close" onClick={onClose} aria-label="닫기">×</button>}
      </div>
      <div className="kv">
        <span>작업 번호</span><span className="mono">{job.id}</span>
        <span>시작</span><span>{when(job.created_at)}</span>
        <span>참고자료</span><span>{job.source_name ?? "없음 (웹 조사)"}</span>
        <span>방식</span><span>{job.direct ? "직접 집필" : "개요 → 대본"}</span>
        <span>{job.original_cost === undefined ? "LLM 비용" : "LLM 제작비 (원본 포함)"}</span>
        <span className="mono">{usd(productionCost)} / {usd(job.budget)}</span>
        {job.original_cost !== undefined && (
          <><span>수정본 추가 비용</span><span className="mono">{usd(job.cost)}</span></>
        )}
      </div>
      <div className="meter"><span style={{ width: `${pct}%` }} className={pct > 80 ? "hot" : ""} /></div>
      {job.note && <div className="flag flag-bad">{job.note}</div>}
      {(actions || onOpenFull) && (
        <div className="row gap between">
          {actions ? <Actions job={job} /> : <span />}
          {onOpenFull && <button className="link small" onClick={onOpenFull}>전체 보기 →</button>}
        </div>
      )}
    </section>
  );
}

function StagesCard({ job }: { job: JobDetail }) {
  const done = job.stages.filter((s) => s.status === "done" || s.status === "skipped").length;
  return (
    <section className="card">
      <div className="card-title"><span>진행 단계</span><span className="xs muted mono">{done}/{job.stages.length}</span></div>
      <ol className="pipeline">
        {job.stages.map((s) => (
          <li key={s.key} className={`st-${s.status}`}>
            <StageIcon status={s.status} />
            <span className="grow">{s.label}</span>
            {STATUS_WORD[s.status] && <span className={`pill ${STATUS_TONE[s.status]}`}>{STATUS_WORD[s.status]}</span>}
          </li>
        ))}
      </ol>
    </section>
  );
}

const STATUS_WORD: Record<string, string> = { running: "진행 중", waiting: "승인 대기", failed: "실패", paused: "멈춤", skipped: "건너뜀", cancelled: "취소" };
const STATUS_TONE: Record<string, string> = { running: "run", waiting: "wait", failed: "bad", paused: "idle", skipped: "idle", cancelled: "idle" };

function TabsCard({ job, initial = "outputs" }: { job: JobDetail; initial?: Tab }) {
  const [tab, setTab] = useState<Tab>(initial);
  return (
    <section className="card tabs-card">
      <div className="tabs">
        {([["outputs", "산출물"], ["log", "로그"], ["cost", "비용"]] as [Tab, string][]).map(([k, label]) => (
          <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      <div className="tab-body">
        {tab === "outputs" && <Outputs job={job} />}
        {tab === "log" && <Log jobId={job.id} />}
        {tab === "cost" && <Cost job={job} />}
      </div>
    </section>
  );
}

/** 대화 화면 오른쪽: 작업 카드 묶음 */
export function JobCards({ jobId, onOpenFull, onClose }: { jobId: string; onOpenFull?: () => void; onClose?: () => void }) {
  const { data: job, error } = useData<JobDetail>(`/api/jobs/${jobId}`);
  if (error) return <section className="card err">{error}</section>;
  if (!job) return <section className="card muted">불러오는 중…</section>;
  return (
    <>
      <DetailCard job={job} onOpenFull={onOpenFull} onClose={onClose} />
      {job.final_video && <section className="card"><div className="card-title"><span>완성 영상</span></div><FinalView job={job} /></section>}
      <StagesCard job={job} />
      <TabsCard job={job} />
    </>
  );
}

function DeleteCompletedJob({ job, onDeleted }: { job: JobDetail; onDeleted: () => void }) {
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    if (!confirm(`「${job.title ?? job.concept}」 작업을 삭제할까요? 작업 기록과 영상 링크에서 사라지며 사용한 비용은 집계에 남습니다.`)) return;
    setBusy(true);
    try {
      await api.del(`/api/jobs/${job.id}`);
      onDeleted();
    } catch (e) {
      alert((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return <button className="btn sm danger" disabled={busy} onClick={remove}>작업 삭제</button>;
}

/** 작업 기록의 상세 화면 */
export function JobView({ jobId, go }: { jobId: string; go: (to: string) => void }) {
  const { data: job, error } = useData<JobDetail>(`/api/jobs/${jobId}`);
  return (
    <div className="page">
      <header className="page-head">
        <button className="icon-btn" onClick={() => go("/jobs")} aria-label="작업 기록으로"><Icon name="back" /></button>
        <h1>{job?.title ?? job?.concept ?? "작업"}</h1>
        {job && <Pill state={job.state} running={job.running} queued={job.queued} />}
        <span className="grow" />
        {job && <Actions job={job} />}
        {!error && job?.state === "DONE" && !job.running && !job.queued && (
          <DeleteCompletedJob key={job.id} job={job} onDeleted={() => go("/jobs")} />
        )}
        {job?.conv_id && <button className="btn sm primary" onClick={() => go(`/c/${job.conv_id}`)}>대화 열기</button>}
      </header>
      {error && <div className="card err">{error}</div>}
      {job && !error && (
        <div className="job-grid">
          <div className="col">
            <DetailCard job={job} actions={false} />
            <StagesCard job={job} />
          </div>
          <div className="col">
            {job.final_video && <section className="card"><div className="card-title"><span>완성 영상</span></div><FinalView job={job} /></section>}
            <TabsCard job={job} />
          </div>
        </div>
      )}
    </div>
  );
}

function Outputs({ job }: { job: JobDetail }) {
  const a = job.artifacts;
  const [open, setOpen] = useState<string>(job.final_video ? "video" : a.storyboard ? "storyboard" : a.script ? "script" : a.plan ? "outline" : "research");
  const sections: [string, string, boolean][] = [
    ["research", "자료조사", !!a.research],
    ["outline", "개요", !!a.plan],
    ["script", "대본", !!a.script],
    ["storyboard", "콘티", !!a.storyboard],
    ["video", "영상", !!(job.preview_video || job.previews.length || job.final_video)],
    ["thumbnail", "썸네일", !!job.thumbnail],
  ];
  return (
    <div className="outputs">
      {sections.filter(([, , has]) => has).map(([k, label]) => (
        <section key={k} className="acc">
          <button className="acc-head" onClick={() => setOpen(open === k ? "" : k)}>
            <span>{label}</span><span className="chev">{open === k ? "−" : "+"}</span>
          </button>
          {open === k && (
            <div className="acc-body">
              {k === "research" && a.research && (
                <div className="art">
                  <div className="strong">{a.research.core_idea}</div>
                  <p className="small">{a.research.summary}</p>
                  <ul className="facts-list">
                    {a.research.facts.map((f) => (
                      <li key={f.id}>
                        <span className={`imp imp-${f.importance}`}>{f.id}</span> {f.statement}{" "}
                        <span className="muted small">{f.source.startsWith("web:") ? "웹" : f.source}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {k === "outline" && a.plan && <OutlineView plan={a.plan} job={job} />}
              {k === "script" && a.script && <ScriptView job={job} script={a.script} review={a.review} />}
              {k === "storyboard" && a.storyboard && <StoryboardView board={a.storyboard} script={a.script} />}
              {k === "video" && (job.final_video ? <FinalView job={job} /> : <PreviewView job={job} />)}
              {k === "thumbnail" && <ThumbnailView job={job} />}
            </div>
          )}
        </section>
      ))}
      {!sections.some(([, , has]) => has) && <div className="muted small">아직 산출물이 없어요.</div>}
    </div>
  );
}

function Log({ jobId }: { jobId: string }) {
  const tick = useTick();
  const [events, setEvents] = useState<LogEvent[]>([]);
  const [onlyImportant, setOnlyImportant] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const last = events[events.length - 1]?.id ?? 0;

  useEffect(() => setEvents([]), [jobId]);
  useEffect(() => {
    api.get<LogEvent[]>(`/api/jobs/${jobId}/events?after=${last}`).then((ev) => {
      if (ev.length) setEvents((old) => [...old, ...ev]);
    }, () => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, tick]);
  useEffect(() => {
    const el = box.current;
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 80) el.scrollTop = el.scrollHeight;
  }, [events.length]);

  const shown = onlyImportant ? events.filter((e) => e.level !== "INFO" || e.logger === "pipeline") : events;
  return (
    <div className="log-wrap">
      <label className="small row gap"><input type="checkbox" checked={onlyImportant} onChange={(e) => setOnlyImportant(e.target.checked)} /> 단계 전환과 경고만</label>
      <div className="log" ref={box}>
        {shown.length === 0 && <div className="muted">로그가 없어요. 터미널에서 만든 작업은 웹에서 실행한 부분만 남아요.</div>}
        {shown.map((e) => (
          <div key={e.id} className={`log-line lv-${e.level}`}>
            <span className="ts">{clock(e.ts)}</span>
            <span className="lg">{LOGGER_NAME[e.logger] ?? e.logger}</span>
            <span className="tx">{logText(e.text)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const LOGGER_NAME: Record<string, string> = { pipeline: "단계", web: "사람", llm: "LLM", roles: "역할", root: "" };

function clock(ts: number) {
  const d = new Date(ts * 1000);
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map((n) => String(n).padStart(2, "0")).join(":");
}

/** 파이프라인의 "[job id] STATE" 줄을 "→ 단계 이름"으로 바꿔 읽기 쉽게 한다. */
function logText(t: string) {
  const m = t.match(/^\[[\w-]+\] ([A-Z_]+)$/);
  return m ? `→ ${STATE_LABEL[m[1]] ?? m[1]}` : t;
}

const ROLE_NAME: Record<string, string> = {
  researcher: "자료조사", web_researcher: "웹 보충 조사", outliner: "개요", scriptwriter: "대본 작가",
  reviewer: "편집장", storyboarder: "콘티", director: "화면 명세", critic: "장면 검사",
};

function Cost({ job }: { job: JobDetail }) {
  const rows = job.cost_detail.by_role;
  return (
    <table className="table">
      <thead><tr><th>역할</th><th className="num">호출</th><th className="num">입력/출력 토큰</th><th className="num">비용</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.role}>
            <td>{ROLE_NAME[r.role] ?? r.role}</td>
            <td className="num">{r.calls}</td>
            <td className="num">{r.in.toLocaleString()} / {r.out.toLocaleString()}</td>
            <td className="num">{usd(r.usd)}</td>
          </tr>
        ))}
        {rows.length === 0 && <tr><td colSpan={4} className="muted">아직 LLM 호출이 없어요.</td></tr>}
      </tbody>
      <tfoot><tr><td>합계</td><td /><td /><td className="num">{usd(job.cost_detail.total)}</td></tr></tfoot>
    </table>
  );
}
