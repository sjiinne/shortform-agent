export const STATE_LABEL: Record<string, string> = {
  CREATED: "준비", INGESTED: "자료 읽음", RESEARCHED: "조사 완료", OUTLINED: "개요 완료",
  AWAIT_OUTLINE_APPROVAL: "개요 승인 대기", SCRIPTED: "대본 완료", FACT_CHECKED: "팩트체크 완료",
  AWAIT_SCRIPT_APPROVAL: "대본 승인 대기", STORYBOARDED: "콘티 완료", AWAIT_STORYBOARD_APPROVAL: "콘티 승인 대기",
  VOICED: "음성 완료", SPECCED: "화면 명세 완료", PREVIEWED: "미리보기 완료", AWAIT_SCENE_REVIEW: "장면 검토 대기",
  FINAL_RENDERED: "최종 렌더 완료", DONE: "완성", ESCALATED: "확인 필요", CANCELLED: "취소됨",
};

export type Tone = "run" | "wait" | "ok" | "bad" | "idle";

export function tone(state: string | null | undefined, running = false): Tone {
  if (running) return "run";
  if (!state) return "idle";
  if (state.startsWith("AWAIT")) return "wait";
  if (state === "DONE") return "ok";
  if (state === "ESCALATED") return "bad";
  return "idle";
}

export function stateLabel(state: string | null | undefined, running = false, queued = false): string {
  if (running) return "실행 중";
  if (queued) return "대기열";
  return state ? STATE_LABEL[state] ?? state : "작업 없음";
}

export function when(ts: number): string {
  const d = new Date(ts * 1000);
  const now = new Date();
  const hm = d.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return hm;
  return `${d.getMonth() + 1}.${d.getDate()} ${hm}`;
}

export const usd = (n: number) => `$${n.toFixed(n > 0 && n < 0.1 ? 3 : 2)}`;
export const secs = (chars: number) => Math.round(chars / 6.5);
export const charCount = (s: string) => [...s].length;
