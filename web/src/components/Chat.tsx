import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { useData, useTick } from "../hooks";
import type { JobDetail, Message, SourceDocument, Stage } from "../types";
import { stateLabel, tone, usd, when } from "../util";
import { FinalView, OutlineView, PreviewView, ScriptView, StoryboardView } from "./Artifacts";
import { Icon, StageIcon } from "./Icons";

const SUGGEST = ["토큰", "임베딩", "RAG", "환각", "컨텍스트 윈도우", "에이전트", "MCP"];

/** 대화에 걸린 작업들의 상세를 실시간 신호마다 함께 불러온다(카드 여러 장이 같은 데이터를 쓴다). */
function useJobDetails(ids: string[]): Record<string, JobDetail> {
  const tick = useTick();
  const [map, setMap] = useState<Record<string, JobDetail>>({});
  const key = ids.join(",");
  useEffect(() => {
    let alive = true;
    Promise.all(ids.map((id) => api.get<JobDetail>(`/api/jobs/${id}`).catch(() => null))).then((rows) => {
      if (!alive) return;
      const m: Record<string, JobDetail> = {};
      rows.forEach((r) => r && (m[r.id] = r));
      setMap(m);
    });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);
  return map;
}

export function Composer({
  onSend, busy, hint, autoFocus, initialSourceId,
}: { onSend: SendMessage; busy?: boolean; hint?: string; autoFocus?: boolean; initialSourceId?: string }) {
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [sourceId, setSourceId] = useState(initialSourceId ?? "");
  const [showSources, setShowSources] = useState(false);
  const { data: sources, error: sourceError } = useData<SourceDocument[]>(showSources || sourceId ? "/api/sources" : null);
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 220) + "px";
    ta.style.overflowY = ta.scrollHeight > 220 ? "auto" : "hidden";
  }, [text]);

  const send = async () => {
    if (sending || busy || (!text.trim() && !file && !sourceId)) return;
    setSending(true);
    setErr(null);
    try {
      await onSend(text.trim(), file, sourceId || undefined);
      setText("");
      setFile(null);
      setSourceId("");
      setShowSources(false);
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setSending(false);
    }
  };

  const attachFile = (next: File) => {
    setFile(next);
    setSourceId("");
    setShowSources(false);
  };
  const attachmentName = file?.name ?? sources?.find((doc) => doc.id === sourceId)?.name;

  return (
    <div className="composer-wrap">
      {hint && <div className="composer-hint">{hint}</div>}
      <div
        className="composer"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          const f = e.dataTransfer.files[0];
          if (f) attachFile(f);
        }}
      >
        {(attachmentName || sourceId) && (
          <div className="attach-chip">
            <span>{attachmentName ?? (sourceError ? "첨부할 자료를 불러오지 못했어요" : "자료 불러오는 중…")}</span>
            <button className="x" onClick={() => { setFile(null); setSourceId(""); }} aria-label="첨부 빼기">×</button>
          </div>
        )}
        {showSources && (
          <select className="select source-picker" aria-label="저장소에서 자료 선택" value={sourceId} onChange={(e) => {
            setSourceId(e.target.value);
            if (e.target.value) {
              setFile(null);
              setShowSources(false);
            }
          }}>
            <option value="">{sourceError ?? (sources ? (sources.length ? "참고자료 선택" : "저장소에 자료가 없어요") : "불러오는 중…")}</option>
            {sources?.map((doc) => <option key={doc.id} value={doc.id}>{doc.name}</option>)}
          </select>
        )}
        <textarea
          ref={taRef}
          rows={1}
          autoFocus={autoFocus}
          value={text}
          placeholder="예: 토큰을 웹 검색으로 조사해서 영상 만들어 줘"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
        />
        <div className="composer-bar">
          <button className="icon-btn" onClick={() => fileRef.current?.click()} title="참고자료 첨부 (PDF, PPTX)">
            <Icon name="clip" size={18} />
          </button>
          <input ref={fileRef} type="file" accept=".pdf,.pptx" hidden onChange={(e) => {
            const next = e.target.files?.[0];
            e.target.value = "";
            if (next) attachFile(next);
          }} />
          <button className="btn sm ghost" aria-expanded={showSources} onClick={() => setShowSources(!showSources)}>저장소에서 선택</button>
          {err && <span className="err small">{err}</span>}
          <button className="send" disabled={sending || busy || (!text.trim() && !file && !sourceId)} onClick={send} aria-label="보내기">
            <Icon name="send" size={17} />
          </button>
        </div>
      </div>
    </div>
  );
}

type SendMessage = (text: string, file: File | null, sourceId?: string) => Promise<void>;

export function NewChat({ onSend, initialSourceId }: { onSend: SendMessage; initialSourceId?: string }) {
  return (
    <div className="newchat">
      <div className="newchat-inner">
        <h2>어떤 AI 개념을 영상으로 만들까요?</h2>
        <p className="muted">비전공자용 40~60초 세로 숏폼. 자료조사부터 최종 렌더까지 이 노트북에서 돌고, 중간 승인은 여기서 해요.</p>
        <Composer onSend={onSend} initialSourceId={initialSourceId} autoFocus />
        {!initialSourceId && <div className="suggest">
          {SUGGEST.map((c) => (
            <button key={c} className="chip" onClick={() => onSend(`${c} 영상 만들어 줘`, null)}>
              {c}
            </button>
          ))}
        </div>}
      </div>
    </div>
  );
}

export function ChatThread({
  messages, thinking, jobs, onOpenJob, onSend, hint,
}: {
  messages: Message[]; thinking: boolean; jobs: string[]; onOpenJob: (id: string) => void;
  onSend: SendMessage; hint?: string;
}) {
  const details = useJobDetails(jobs);
  const endRef = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const lastId = messages[messages.length - 1]?.id;
  const nearBottom = useRef(true);

  const lastRole = messages[messages.length - 1]?.role;
  useEffect(() => {
    // 내가 보낸 메시지면 항상 맨 아래로, 아니면 아래를 보고 있을 때만 따라간다
    if (nearBottom.current || lastRole === "user") endRef.current?.scrollIntoView({ block: "end" });
  }, [lastId, lastRole, thinking]);

  // 같은 작업의 마지막 승인 카드만 펼친다(앞의 카드는 결정 결과만 보인다)
  const lastApproval = useMemo(() => {
    const m = new Map<string, number>();
    for (const msg of messages) if (msg.kind === "approval" && msg.job_id) m.set(msg.job_id, msg.id);
    return m;
  }, [messages]);

  return (
    <div className="thread-wrap">
      <div
        className="thread"
        ref={scroller}
        onScroll={(e) => {
          const el = e.currentTarget;
          nearBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
        }}
      >
        <div className="thread-inner">
          {messages.map((m) => (
            <MessageView
              key={m.id}
              m={m}
              job={m.job_id ? details[m.job_id] : undefined}
              latest={m.kind !== "approval" || lastApproval.get(m.job_id ?? "") === m.id}
              onOpenJob={onOpenJob}
            />
          ))}
          {thinking && (
            <div className="msg agent">
              <span className="ai-avatar">AI</span>
              <div className="typing"><span /><span /><span /></div>
            </div>
          )}
          <div ref={endRef} />
        </div>
      </div>
      <Composer onSend={onSend} hint={hint} />
    </div>
  );
}

function MessageView({ m, job, latest, onOpenJob }: { m: Message; job?: JobDetail; latest: boolean; onOpenJob: (id: string) => void }) {
  if (m.role === "user") {
    return (
      <div className="msg user">
        <div className="bubble">
          {m.data.attachment && <div className="attach-chip in">{m.data.attachment}</div>}
          {m.text && <div className="pre">{m.text}</div>}
        </div>
        <div className="time">{when(m.created_at)}</div>
      </div>
    );
  }
  if (m.kind === "run") return <RunCard m={m} job={job} onOpenJob={onOpenJob} />;
  if (m.kind === "approval") return <ApprovalCard m={m} job={job} latest={latest} />;
  if (m.kind === "result") {
    return (
      <div className="msg agent">
        <div className="card result">
          <div className="card-head">
            <span className="pill ok">완성</span>
            <span>{m.text}</span>
          </div>
          {job && <FinalView job={job} />}
        </div>
      </div>
    );
  }
  if (m.kind === "error") {
    return (
      <div className="msg agent">
        <div className="card error">
          <div className="pre">{m.text}</div>
          {job && job.state === "ESCALATED" && !job.running && !job.queued && (
            <div className="row gap top">
              <ResumeButton jobId={job.id} />
              <button className="btn ghost" onClick={() => onOpenJob(job.id)}>로그 보기</button>
            </div>
          )}
        </div>
      </div>
    );
  }
  return (
    <div className="msg agent">
      <span className="ai-avatar">AI</span>
      <div className="bubble pre">{m.text}</div>
    </div>
  );
}

export function ResumeButton({ jobId, label = "이어서 실행" }: { jobId: string; label?: string }) {
  const [busy, setBusy] = useState(false);
  return (
    <button
      className="btn"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await api.post(`/api/jobs/${jobId}/resume`);
        } catch (e) {
          alert((e as Error).message);
        } finally {
          setBusy(false);
        }
      }}
    >
      {label}
    </button>
  );
}

function RunCard({ m, job, onOpenJob }: { m: Message; job?: JobDetail; onOpenJob: (id: string) => void }) {
  if (!job) return null;
  const start = m.data.start ?? 0;
  const ended = !!m.data.end_state;
  const end = ended ? m.data.end ?? start : job.stages.findIndex((s) => !["done", "skipped"].includes(s.status));
  const last = end < 0 ? job.stages.length - 1 : end;
  const rows = job.stages.slice(start, last + 1).filter((s) => s.status !== "skipped");
  const live = !ended && job.running;
  return (
    <div className="msg agent">
      <div className={`card run ${live ? "live" : ""}`}>
        <div className="card-head">
          <span className="run-title">{job.title ?? job.concept}</span>
          <span className={`pill ${live ? "run" : endTone(m.data.end_state) ?? tone(job.state)}`}>
            {live ? "실행 중" : ended ? stateLabel(m.data.end_state) : job.queued ? "대기열" : "멈춤"}
          </span>
          <button className="link small" onClick={() => onOpenJob(job.id)}>자세히</button>
        </div>
        <ol className="trace">
          {rows.map((s, i) => {
            // 끝난 카드는 그때의 결과로 보인다: 마지막 줄 이외는 완료
            const status = ended ? (i < rows.length - 1 ? "done" : endStatus(m.data.end_state!, s.status)) : s.status;
            return (
              <li key={s.key} className={`st-${status}`}>
                <StageIcon status={status} />
                <span>{s.label}</span>
              </li>
            );
          })}
        </ol>
        {live && <LastLog jobId={job.id} />}
        {!ended && !job.running && job.queued && <div className="muted small">앞 작업이 끝나면 시작해요.</div>}
      </div>
    </div>
  );
}

function endTone(endState?: string) {
  if (!endState) return null;
  if (endState.startsWith("AWAIT")) return "wait";
  if (endState === "DONE") return "ok";
  if (endState === "ESCALATED") return "bad";
  return "idle";
}

function endStatus(endState: string, now: string) {
  if (endState.startsWith("AWAIT")) return "waiting";
  if (endState === "ESCALATED") return "failed";
  if (endState === "DONE") return "done";
  if (endState === "CANCELLED") return "cancelled";
  if (endState === "STOPPED") return "paused";
  return now === "done" ? "done" : "paused";
}

function LastLog({ jobId }: { jobId: string }) {
  const tick = useTick();
  const [text, setText] = useState("");
  useEffect(() => {
    api.get<{ text: string; level: string }[]>(`/api/jobs/${jobId}/events?after=0`).then((ev) => {
      const e = [...ev].reverse().find((x) => x.level !== "DEBUG");
      if (e) setText(e.text.split("\n")[0]);
    }, () => {});
  }, [jobId, tick]);
  return text ? <div className="lastlog">{text}</div> : null;
}

const STAGE_NAME: Record<Stage, string> = { outline: "개요", script: "대본", storyboard: "콘티", scenes: "장면 미리보기" };
const RESOLVED: Record<string, string> = { approve: "승인함", revise: "수정 요청함", cancel: "취소함" };

function ApprovalCard({ m, job, latest }: { m: Message; job?: JobDetail; latest: boolean }) {
  const stage = m.data.stage!;
  const resolved = m.data.resolved;
  const [open, setOpen] = useState(!resolved && latest);
  const [feedback, setFeedback] = useState("");
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [accepted, setAccepted] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [mode, setMode] = useState<"view" | "revise">("view");

  useEffect(() => {
    if (resolved) setOpen(false);
  }, [resolved]);

  const active = !resolved && job?.awaiting === stage && !job.running && !job.queued;
  const perScene = stage === "storyboard" || stage === "scenes";

  const submit = async (decision: "approve" | "revise" | "cancel") => {
    if (!job) return;
    if (decision === "cancel" && !confirm("이 작업을 취소할까요? 되돌릴 수 없어요.")) return;
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/api/jobs/${job.id}/decision`, {
        stage, decision, feedback,
        scenes: Object.fromEntries(Object.entries(notes).filter(([, v]) => v.trim())),
        accepted: [...accepted],
      });
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const hasNotes = Object.values(notes).some((v) => v.trim());
  const art = job?.artifacts;

  return (
    <div className="msg agent">
      <div className={`card approval ${active ? "active" : ""}`}>
        <button className="card-head clickable" onClick={() => setOpen(!open)}>
          <span className={`pill ${resolved ? (resolved === "approve" ? "ok" : "idle") : active ? "wait" : "idle"}`}>
            {resolved ? RESOLVED[resolved] ?? resolved : active ? "승인 대기" : "지난 단계"}
          </span>
          <span>{STAGE_NAME[stage]} 확인</span>
          <span className="chev">{open ? "접기" : "펼치기"}</span>
        </button>
        {open && job && art && (
          <div className="card-body">
            {stage === "outline" && art.plan && <OutlineView plan={art.plan} job={job} />}
            {stage === "script" && art.script && (
              <ScriptView
                job={job}
                script={art.script}
                review={art.review}
                onHook={active ? (h) => { setMode("revise"); setFeedback((f) => (f ? f + "\n" : "") + `첫 문장을 이렇게: ${h}`); } : undefined}
              />
            )}
            {stage === "storyboard" && art.storyboard && (
              <StoryboardView
                board={art.storyboard}
                script={art.script}
                accepted={accepted}
                onToggle={active ? (id) => setAccepted((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; }) : undefined}
                notes={notes}
                onNote={active && mode === "revise" ? (id, v) => setNotes((n) => ({ ...n, [id]: v })) : undefined}
              />
            )}
            {stage === "scenes" && (
              <PreviewView job={job} notes={notes} onNote={active && mode === "revise" ? (id, v) => setNotes((n) => ({ ...n, [id]: v })) : undefined} />
            )}
          </div>
        )}
        {active && (
          <div className="card-actions">
            {mode === "revise" && !perScene && (
              <textarea
                className="feedback"
                rows={3}
                autoFocus
                placeholder={stage === "outline" ? "예: 비유를 도서관 대신 지도 앱으로 바꿔 줘" : "예: 3번 장면을 더 짧게, 훅은 질문으로"}
                value={feedback}
                onChange={(e) => setFeedback(e.target.value)}
              />
            )}
            {mode === "revise" && perScene && <div className="muted small">고칠 장면 칸에 적어 주세요. 비운 장면은 그대로 둬요.</div>}
            <div className="row gap">
              {mode === "view" ? (
                <>
                  <button className="btn primary" disabled={busy} onClick={() => submit("approve")}>
                    승인{stage === "storyboard" && accepted.size > 0 ? ` (교체 ${accepted.size}개 반영)` : ""}
                  </button>
                  <button className="btn" disabled={busy} onClick={() => setMode("revise")}>수정 요청</button>
                </>
              ) : (
                <>
                  <button
                    className="btn primary"
                    disabled={busy || (perScene ? !hasNotes : !feedback.trim())}
                    onClick={() => submit("revise")}
                  >
                    수정 요청 보내기
                  </button>
                  <button className="btn ghost" disabled={busy} onClick={() => setMode("view")}>돌아가기</button>
                </>
              )}
              <span className="grow" />
              <button className="btn ghost danger" disabled={busy} onClick={() => submit("cancel")}>작업 취소</button>
            </div>
            {err && <div className="err small">{err}</div>}
            <div className="muted small">채팅으로 말해도 돼요. 예: “좋아, 진행해” 또는 “2번 장면 비유가 어려워”</div>
          </div>
        )}
        {open && job && !active && !resolved && job.awaiting !== stage && (
          <div className="muted small pad">이 단계는 지나갔어요. 현재: {stateLabel(job.state, job.running, job.queued)} · {usd(job.cost)}</div>
        )}
      </div>
    </div>
  );
}
