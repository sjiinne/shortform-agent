import { useCallback, useEffect, useState } from "react";
import { api, AuthError } from "./api";
import { AuthContext, LiveContext, useData, useHashRoute, useLiveTick } from "./hooks";
import type { Conv, Status } from "./types";
import { ConversationsPage } from "./components/Conversations";
import { Icon } from "./components/Icons";
import { JobView } from "./components/JobPanel";
import { Gallery, JobsView, Overview } from "./components/Jobs";
import { SourcesPage } from "./components/Sources";

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  useEffect(() => {
    api.get("/api/status").then(() => setAuthed(true), (e) => setAuthed(e instanceof AuthError ? false : true));
  }, []);
  const onAuth = useCallback(() => setAuthed(false), []);
  const tick = useLiveTick(!!authed);

  if (authed === null) return null;
  if (!authed) return <Login onDone={() => setAuthed(true)} />;
  return (
    <AuthContext.Provider value={onAuth}>
      <LiveContext.Provider value={tick}>
        <Shell onLogout={() => api.post("/api/logout").then(() => setAuthed(false))} />
      </LiveContext.Provider>
    </AuthContext.Provider>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="login">
      <form
        className="card"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api.post("/api/login", { password: pw });
            onDone();
          } catch (e) {
            setErr((e as Error).message);
          }
        }}
      >
        <div className="brand"><span className="logo" />숏폼 에이전트</div>
        <p className="muted small">비전공자용 AI 개념 숏폼을 만드는 에이전트예요.</p>
        <input className="input" type="password" autoFocus placeholder="비밀번호" value={pw} onChange={(e) => setPw(e.target.value)} />
        <button className="btn primary" type="submit">들어가기</button>
        {err && <div className="err small">{err}</div>}
        <div className="muted xs">비밀번호는 리눅스 노트북의 .env(WEB_PASSWORD) 또는 jobs/.web_password에 있어요.</div>
      </form>
    </div>
  );
}

const NAV: [string, string, string][] = [
  ["", "홈", "overview"],
  ["gallery", "갤러리", "clip"],
  ["c", "대화", "chat"],
  ["jobs", "작업 기록", "jobs"],
  ["sources", "자료 저장소", "file"],
];

function Shell({ onLogout }: { onLogout: () => void }) {
  const [route, go] = useHashRoute();
  const { data: status } = useData<Status>("/api/status");
  const { data: convs } = useData<Conv[]>("/api/conversations");
  const [navOpen, setNavOpen] = useState(false);
  const view = route[0] ?? "";

  useEffect(() => setNavOpen(false), [route.join("/")]);
  const runningConv = convs?.find((c) => c.running);
  const waiting = convs?.filter((c) => c.job_state?.startsWith("AWAIT") && !c.running).length ?? 0;

  return (
    <div className={`shell ${navOpen ? "nav-open" : ""}`}>
      <nav className="side">
        <div className="brand"><span className="logo" />숏폼 에이전트</div>
        <div className="nav">
          {NAV.map(([key, label, icon]) => (
            <button key={key} className={view === key ? "on" : ""} onClick={() => go(`/${key}`)}>
              <Icon name={icon} />
              <span className="grow">{label}</span>
              {key === "c" && waiting > 0 && <span className="count">{waiting}</span>}
            </button>
          ))}
        </div>
        <span className="grow" />
        <div className="side-foot">
          {status?.stub && <span className="pill wait">stub 모드</span>}
          <div className="runner">
            <span className={`dot ${status?.running ? "run" : ""}`} />
            <div className="xs">
              {status?.running ? (
                <>실행 중 · <b>{runningConv?.title ?? status.running}</b></>
              ) : (
                "실행 중인 작업 없음"
              )}
              {status && status.queued.length > 0 && <div className="muted">대기열 {status.queued.length}개</div>}
            </div>
          </div>
          <button className="nav-like" onClick={onLogout}><Icon name="logout" />로그아웃</button>
        </div>
      </nav>
      <div className="scrim" onClick={() => setNavOpen(false)} />

      <main className="main">
        <button className="icon-btn menu" onClick={() => setNavOpen(true)} aria-label="메뉴">☰</button>
        {view === "" && <Overview go={go} />}
        {view === "gallery" && <Gallery go={go} />}
        {view === "c" && <ConversationsPage cid={route[1] ?? null} sourceId={route[2]} convs={convs} go={go} />}
        {view === "sources" && <SourcesPage go={go} />}
        {view === "jobs" && !route[1] && <JobsView onOpen={(id) => go(`/jobs/${id}`)} />}
        {view === "jobs" && route[1] && <JobView jobId={route[1]} go={go} />}
      </main>
    </div>
  );
}
