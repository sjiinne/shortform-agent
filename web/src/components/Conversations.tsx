import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useData } from "../hooks";
import type { Conv, JobSummary, Message } from "../types";
import { stateLabel, tone, when } from "../util";
import { ChatThread, NewChat } from "./Chat";
import { Icon } from "./Icons";
import { JobCards } from "./JobPanel";

type ConvData = { conversation: Conv; messages: Message[]; jobs: JobSummary[]; thinking: boolean };

/** 대화 화면: 대화 목록 | 채팅 | 작업 정보 카드 (3단) */
export function ConversationsPage({ cid, sourceId, convs, go }:
  { cid: string | null; sourceId?: string; convs: Conv[] | null; go: (to: string) => void }) {
  const isNew = cid === "new" || !cid;
  const { data: conv, error } = useData<ConvData>(!isNew ? `/api/conversations/${cid}` : null);
  const [q, setQ] = useState("");
  const [panelJob, setPanelJob] = useState<string | null>(null);
  const [sideOpen, setSideOpen] = useState(false);
  const chatPane = useRef<HTMLElement>(null);

  useEffect(() => { setPanelJob(null); setSideOpen(false); }, [cid]);

  const openNewRequest = () => {
    if (cid === "new" && !sourceId) {
      chatPane.current?.querySelector("textarea")?.focus();
    } else {
      go("/c/new");
    }
  };

  const send = async (text: string, file: File | null, selectedSourceId?: string) => {
    let id = isNew ? null : cid;
    if (!id) id = (await api.post<{ id: string }>("/api/conversations")).id;
    const fd = new FormData();
    fd.append("text", text);
    if (file) fd.append("file", file);
    if (selectedSourceId) fd.append("source_id", selectedSourceId);
    await api.post(`/api/conversations/${id}/messages`, fd);
    if (isNew) go(`/c/${id}`);
  };

  const currentJob = panelJob ?? conv?.jobs[0]?.id ?? null;
  const running = conv?.jobs.find((j) => j.running || j.queued);
  const awaiting = conv?.jobs.find((j) => j.awaiting && !j.running && !j.queued);
  const hint = running
    ? `${running.title ?? running.concept} ${running.running ? "실행 중" : "대기열"} · “멈춰 줘”라고 하면 이 단계가 끝난 뒤 멈춰요`
    : awaiting
      ? `${stateLabel(awaiting.state)} · 카드에서 승인하거나 채팅으로 고칠 점을 말해 주세요`
      : undefined;
  const list = (convs ?? []).filter((c) => !q || c.title.includes(q));
  const head = conv?.jobs[0];

  return (
    <div className="page">
      <header className="page-head">
        <h1>대화</h1>
        <span className="grow" />
        <label className="search">
          <Icon name="search" />
          <input placeholder="대화 찾기" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
      </header>

      <div className={`convo-grid ${cid ? "has-chat" : ""} ${sideOpen ? "side-open" : ""}`}>
        <section className="card inbox">
          <div className="card-title">
            <span>대화 목록</span>
            <button className="btn sm primary" onClick={openNewRequest}><Icon name="plus" size={14} />새 요청</button>
          </div>
          <div className="inbox-list">
            {list.map((c) => (
              <button key={c.id} className={`inbox-item ${c.id === cid ? "on" : ""}`} onClick={() => go(`/c/${c.id}`)}>
                <span className="avatar">{c.title.slice(0, 1)}</span>
                <span className="inbox-main">
                  <span className="row between">
                    <b className="ellipsis">{c.title}</b>
                    <span className="xs muted">{when(c.updated_at)}</span>
                  </span>
                  <span className="row between">
                    <span className="xs muted ellipsis">{c.thinking ? "답을 만드는 중…" : c.job_id ? "" : "작업 없음"}</span>
                    {c.job_id && <Pill state={c.job_state} running={c.running} />}
                  </span>
                </span>
              </button>
            ))}
            {convs && list.length === 0 && <div className="empty">{q ? "찾는 대화가 없어요." : "아직 대화가 없어요."}</div>}
          </div>
        </section>

        <section className="card chat" ref={chatPane}>
          {isNew ? (
            <>
              {cid === "new" && (
                <div className="chat-head new-request-head">
                  <button className="icon-btn back" onClick={() => go("/c")} aria-label="목록으로"><Icon name="back" /></button>
                  <span className="chat-title">새 요청</span>
                </div>
              )}
              <NewChat key={sourceId ?? cid ?? "inbox"} onSend={send} initialSourceId={sourceId} />
            </>
          ) : error ? (
            <div className="empty err">{error}</div>
          ) : !conv ? (
            <div className="empty">불러오는 중…</div>
          ) : (
            <>
              <div className="chat-head">
                <button className="icon-btn back" onClick={() => go("/c")} aria-label="목록으로"><Icon name="back" /></button>
                <ConvTitle conv={conv.conversation} />
                {head && <Pill state={head.state} running={head.running} queued={head.queued} />}
                <span className="grow" />
                {conv.jobs.length > 1 && (
                  <select className="select" value={currentJob ?? ""} onChange={(e) => setPanelJob(e.target.value)}>
                    {conv.jobs.map((j) => <option key={j.id} value={j.id}>{j.title ?? j.concept} · {stateLabel(j.state, j.running, j.queued)}</option>)}
                  </select>
                )}
                {currentJob && (
                  <button className="btn sm side-toggle" onClick={() => setSideOpen(!sideOpen)}><Icon name="panel" size={14} />작업</button>
                )}
                <DeleteConv cid={conv.conversation.id} onDeleted={() => go("/c")} />
              </div>
              <ChatThread
                messages={conv.messages}
                thinking={conv.thinking}
                jobs={conv.jobs.map((j) => j.id)}
                onOpenJob={(id) => { setPanelJob(id); setSideOpen(true); }}
                onSend={send}
                hint={hint}
              />
            </>
          )}
        </section>

        <aside className="side-cards">
          {currentJob ? (
            <JobCards jobId={currentJob} onOpenFull={() => go(`/jobs/${currentJob}`)} onClose={() => setSideOpen(false)} />
          ) : (
            <section className="card">
              <div className="card-title"><span>작업</span></div>
              <p className="muted small">채팅으로 영상을 요청하면 여기에 진행 단계, 비용, 산출물이 보여요.</p>
              <div className="kv">
                <span>예시</span><span>임베딩 영상 만들어 줘</span>
                <span>참고자료</span><span>PDF·PPTX 업로드 또는 저장소에서 선택</span>
                <span>승인</span><span>개요 · 대본 · 콘티 · 장면</span>
              </div>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

export function Pill({ state, running, queued }: { state?: string | null; running?: boolean; queued?: boolean }) {
  return <span className={`pill ${queued ? "idle" : tone(state, running)}`}>{stateLabel(state, running, queued)}</span>;
}

function ConvTitle({ conv }: { conv: Conv }) {
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState(conv.title);
  useEffect(() => setV(conv.title), [conv.title]);
  if (!edit) return <button className="chat-title" onClick={() => setEdit(true)} title="이름 바꾸기">{conv.title}</button>;
  const save = async () => {
    setEdit(false);
    if (v.trim() && v !== conv.title) await api.patch(`/api/conversations/${conv.id}`, { title: v });
  };
  return <input className="input title-input" autoFocus value={v} onChange={(e) => setV(e.target.value)} onBlur={save} onKeyDown={(e) => e.key === "Enter" && save()} />;
}

function DeleteConv({ cid, onDeleted }: { cid: string; onDeleted: () => void }) {
  return (
    <button
      className="btn sm ghost danger"
      title="대화 기록만 지워요. 작업과 영상은 작업 기록에 남아요."
      onClick={async () => {
        if (!confirm("이 대화 기록을 지울까요? 작업과 영상은 작업 기록에 남아요.")) return;
        await api.del(`/api/conversations/${cid}`);
        onDeleted();
      }}
    >
      삭제
    </button>
  );
}
