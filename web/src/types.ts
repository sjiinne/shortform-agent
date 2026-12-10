export type Conv = {
  id: string; title: string; cost_usd: number; created_at: number; updated_at: number;
  job_id: string | null; job_state?: string | null; thinking: boolean; running: boolean;
};

export type SourceDocument = { id: string; name: string; size: number; added_at: number };

export type Message = {
  id: number; conv_id: string; role: "user" | "agent"; kind: "text" | "approval" | "run" | "result" | "error";
  text: string; job_id: string | null; created_at: number;
  data: {
    attachment?: string; stage?: Stage; resolved?: string;
    start?: number; end?: number; end_state?: string;
  };
};

export type Stage = "outline" | "script" | "storyboard" | "scenes";

export type JobSummary = {
  id: string; concept: string; title?: string; state: string; note: string; created_at: number; updated_at: number;
  conv_id: string | null; cost: number; running: boolean; queued: boolean; has_final: boolean;
  awaiting: Stage | null;
};

export type StageStatus = "done" | "running" | "waiting" | "pending" | "paused" | "failed" | "cancelled" | "skipped";
export type StageRow = { key: string; label: string; status: StageStatus };

export type Fact = { id: string; statement: string; kind: string; source: string; importance: number; quote?: string };
export type Research = { concept: string; core_idea: string; summary: string; facts: Fact[]; gaps: string[] };
export type LectureItem = { id: string; statement: string; page: number; quote: string };
export type OutlineScene = { scene_id: number; purpose: string; points: string[]; fact_ids: string[]; lecture_item_ids?: string[] };
export type Plan = {
  concept: string; key_message: string; scope: string; analogy: string | null; analogy_breaks: string | null;
  analogy_is_new: boolean; mnemonic: string[]; example: string; num_scenes: number; target_chars: number;
  outline: OutlineScene[]; lecture_items?: LectureItem[];
};
export type ScriptScene = { scene_id: number; narration: string; visual_intent: string; fact_ids?: string[] };
export type Script = { concept: string; scenes: ScriptScene[] };
export type ReviewIssue = { scene_id: number; aspect: string; severity: "must" | "nice"; problem: string; suggestion: string };
export type FactIssue = { scene_id: number; sentence: string; grounding: "source" | "model_knowledge" | "error"; note: string };
export type Review = {
  hook: number; clarity: number; flow: number; outline_fit: number; summary: string;
  issues: ReviewIssue[]; hook_alternatives: string[]; fact_issues: FactIssue[]; missing_lecture_item_ids?: string[];
};
export type Shot = {
  scene_id: number; relation: { type: string; statement: string }; layout: string; focus: string;
  build: { at_word: string; what: string }[]; carry: string;
  illustration?: { subject: string; focal_detail: string } | null;
  object_motions?: { name: string; beat_index: number | null }[];
  rewrite: { old: string; new: string; reason: string } | null;
};
export type Storyboard = { concept: string; example_on_screen: string; shots: Shot[] };

export type JobDetail = JobSummary & {
  source_name: string | null; direct: boolean; stages: StageRow[]; budget: number; original_cost?: number;
  cost_detail: { total: number; by_role: { role: string; usd: number; calls: number; in: number; out: number }[] };
  artifacts: {
    research: Research | null; plan: Plan | null; script: Script | null; review: Review | null;
    factcheck: { issues: FactIssue[] } | null; storyboard: Storyboard | null;
    web_sources: { url: string; title: string }[] | null; audio: { scene_id: number; duration: number }[];
  };
  previews: string[]; preview_video: string | null; final_video: string | null; final_srt: string | null;
  thumbnail: string | null;
  thumbnail_version: string | null;
};

export type LogEvent = { id: number; job_id: string; ts: number; level: string; logger: string; text: string };
export type Status = { running: string | null; queued: string[]; stub?: boolean; budget?: number };
