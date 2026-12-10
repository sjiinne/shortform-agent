import { fileUrl } from "../api";
import type { Fact, JobDetail, Plan, Review, Script, Storyboard } from "../types";
import { charCount, secs } from "../util";

function WebEvidence({ job, facts }: { job: JobDetail; facts: Fact[] }) {
  const sources = new Map((job.artifacts.web_sources ?? []).map((source) => [source.url, source]));
  const web = facts.filter((fact) => /^web:https?:\/\//i.test(fact.source));
  if (!web.length) return null;
  return (
    <div className="note-box">
      <div className="note-title">웹 출처</div>
      {web.map((fact) => {
        const url = fact.source.slice(4);
        const source = sources.get(url);
        return (
          <div className="small" key={fact.id}>
            <div>[{fact.id}] {fact.statement}</div>
            <a href={url} target="_blank" rel="noreferrer">{source?.title || url}</a>
            {fact.quote && <blockquote className="muted">{fact.quote}</blockquote>}
          </div>
        );
      })}
    </div>
  );
}

export function OutlineView({ plan, job }: { plan: Plan; job: JobDetail }) {
  const facts = new Map((job.artifacts.research?.facts ?? []).map((f) => [f.id, f]));
  return (
    <div className="art">
      <dl className="kv">
        <dt>핵심 메시지</dt>
        <dd className="strong">{plan.key_message}</dd>
        <dt>범위</dt>
        <dd>{plan.scope}</dd>
        {plan.example && (<><dt>관통 예시</dt><dd>{plan.example}</dd></>)}
        {plan.analogy && (
          <>
            <dt>비유</dt>
            <dd>
              {plan.analogy}{" "}
              <span className={`tag ${plan.analogy_is_new ? "tag-warn" : ""}`}>
                {plan.analogy_is_new ? "새 비유 · 승인하면 이 개념에 계속 쓰여요" : "기억된 비유"}
              </span>
              {plan.analogy_breaks && <div className="muted small">실제와 다른 점: {plan.analogy_breaks}</div>}
            </dd>
          </>
        )}
        {plan.mnemonic.length > 0 && (<><dt>외우기 공식</dt><dd>{plan.mnemonic.join(" · ")}</dd></>)}
        <dt>분량</dt>
        <dd>{plan.num_scenes}장 · 약 {secs(plan.target_chars)}초</dd>
      </dl>
      <ol className="scenes">
        {plan.outline.map((s) => (
          <li key={s.scene_id}>
            <span className="num">{s.scene_id}</span>
            <div>
              <div className="purpose">{s.purpose}</div>
              <div>{s.points.join(" / ")}</div>
              {(plan.lecture_items ?? []).filter((item) => s.lecture_item_ids?.includes(item.id)).map((item) => (
                <div key={item.id} className="small" title={item.quote}>강의 {item.page}쪽 · {item.statement}</div>
              ))}
              {s.fact_ids.length > 0 && (
                <div className="facts">
                  {s.fact_ids.map((id) => (
                    <span key={id} className="fact" title={facts.get(id)?.statement}>
                      {id}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>
      <WebEvidence job={job} facts={[...facts.values()]} />
      {(job.artifacts.research?.gaps ?? []).length > 0 && (
        <div className="muted small">다루지 않기로 한 것: {job.artifacts.research!.gaps.join("; ")}</div>
      )}
    </div>
  );
}

function Score({ label, v }: { label: string; v: number }) {
  return (
    <span className={`score ${v >= 4 ? "good" : v >= 3 ? "mid" : "low"}`}>
      {label} <b>{v}</b>
    </span>
  );
}

export function ScriptView({ script, review, job, onHook }: {
  script: Script; review: Review | null; job: JobDetail; onHook?: (h: string) => void;
}) {
  const webFacts = (job.artifacts.research?.facts ?? []).filter((fact) => fact.source.startsWith("web:"));
  const linked = new Set(script.scenes.flatMap((scene) => scene.fact_ids ?? []));
  const total = script.scenes.reduce((n, s) => n + charCount(s.narration), 0);
  const factBy = new Map<number, Review["fact_issues"]>();
  for (const f of review?.fact_issues ?? []) factBy.set(f.scene_id, [...(factBy.get(f.scene_id) ?? []), f]);
  const issueBy = new Map<number, Review["issues"]>();
  for (const i of review?.issues ?? []) issueBy.set(i.scene_id, [...(issueBy.get(i.scene_id) ?? []), i]);
  return (
    <div className="art">
      {review && (
        <div className="review">
          <div className="scores">
            <Score label="훅" v={review.hook} />
            <Score label="이해" v={review.clarity} />
            <Score label="흐름" v={review.flow} />
            <Score label="개요" v={review.outline_fit} />
            <span className="muted small">{total}자 · 약 {secs(total)}초</span>
          </div>
          <div className="small">편집장: {review.summary}</div>
          {!!review.missing_lecture_item_ids?.length && (
            <div className="flag flag-bad">필수 강의 항목 누락 · {review.missing_lecture_item_ids.join(", ")}</div>
          )}
        </div>
      )}
      <ol className="scenes">
        {script.scenes.map((s) => (
          <li key={s.scene_id}>
            <span className="num">{s.scene_id}</span>
            <div>
              <div className="narration">{s.narration}</div>
              <div className="muted small">
                화면: {s.visual_intent} · {charCount(s.narration)}자
              </div>
              <WebEvidence job={job} facts={webFacts.filter((fact) => s.fact_ids?.includes(fact.id))} />
              {(factBy.get(s.scene_id) ?? []).filter((f) => f.grounding !== "source").map((f, i) => (
                <div key={i} className={`flag ${f.grounding === "error" ? "flag-bad" : "flag-warn"}`}>
                  {f.grounding === "error" ? "사실 오류" : "자료 밖 지식"}: {f.sentence}
                  {f.note && <span className="muted"> — {f.note}</span>}
                </div>
              ))}
              {(issueBy.get(s.scene_id) ?? []).map((i, k) => (
                <div key={k} className={`flag ${i.severity === "must" ? "flag-warn" : "flag-soft"}`}>
                  [{i.aspect}] {i.problem} → {i.suggestion}
                </div>
              ))}
            </div>
          </li>
        ))}
      </ol>
      {!webFacts.some((fact) => linked.has(fact.id)) && <WebEvidence job={job} facts={webFacts} />}
      {review && review.hook_alternatives.length > 0 && (
        <div className="note-box">
          <div className="note-title">훅 후보{onHook ? " · 누르면 수정 요청에 넣어요" : ""}</div>
          {review.hook_alternatives.map((h) =>
            onHook ? (
              <button key={h} className="chip" onClick={() => onHook(h)}>{h}</button>
            ) : (
              <div key={h} className="small">· {h}</div>
            ),
          )}
        </div>
      )}
    </div>
  );
}

export function StoryboardView({
  board, script, accepted, onToggle, notes, onNote,
}: {
  board: Storyboard; script: Script | null;
  accepted?: Set<number>; onToggle?: (id: number) => void;
  notes?: Record<number, string>; onNote?: (id: number, v: string) => void;
}) {
  const narr = new Map((script?.scenes ?? []).map((s) => [s.scene_id, s.narration]));
  return (
    <div className="art">
      {board.example_on_screen && <div className="small">관통 예시(화면 문구): <b>{board.example_on_screen}</b></div>}
      <ol className="scenes">
        {board.shots.map((sh, index) => (
          <li key={sh.scene_id}>
            <span className="num">{sh.scene_id}</span>
            <div>
              <div className="narration">{narr.get(sh.scene_id)}</div>
              <div className="shot">
                <span className="tag">{sh.relation.type}</span> {sh.relation.statement}
              </div>
              <div className="muted small">
                {index === 0 && sh.illustration
                  ? `생성 삽화 · 구도는 이미지 모델이 결정 · 대체 무대 ${sh.layout}`
                  : `구도 ${sh.layout} · 주인공 ${sh.focus}`}
                {sh.carry && ` · 이어짐: ${sh.carry}`}
              </div>
              {index === 0 && sh.illustration && (
                <div className="small">{sh.illustration.focal_detail || sh.focus}</div>
              )}
              {sh.build.length > 0 && (
                <div className="build">
                  {sh.build.map((b, i) => (
                    <span key={i}>
                      <b>‘{b.at_word}’</b> {b.what}
                    </span>
                  ))}
                </div>
              )}
              {sh.object_motions?.map((motion, i) => (
                <div className="muted small" key={i}>
                  {motion.name} 움직임 · {motion.beat_index === null ? "장면 시작" : sh.build[motion.beat_index]?.at_word}
                </div>
              ))}
              {sh.rewrite && (
                <label className="rewrite">
                  {onToggle && (
                    <input type="checkbox" checked={accepted?.has(sh.scene_id) ?? false} onChange={() => onToggle(sh.scene_id)} />
                  )}
                  <span>
                    대본 교체 제안: <s>{sh.rewrite.old}</s> → <b>{sh.rewrite.new}</b>
                    <span className="muted small"> ({sh.rewrite.reason})</span>
                  </span>
                </label>
              )}
              {onNote && (
                <input
                  className="scene-note"
                  placeholder="이 장면을 고칠 점 (비우면 그대로)"
                  value={notes?.[sh.scene_id] ?? ""}
                  onChange={(e) => onNote(sh.scene_id, e.target.value)}
                />
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function PreviewView({
  job, notes, onNote,
}: { job: JobDetail; notes?: Record<number, string>; onNote?: (id: number, v: string) => void }) {
  return (
    <div className="art">
      {job.preview_video && (
        <video className="video" src={fileUrl(job.id, job.preview_video)} controls preload="metadata" />
      )}
      <div className="stills">
        {job.previews.map((p) => {
          const id = Number(p.match(/scene_(\d+)/)?.[1] ?? 0);
          return (
            <figure key={p}>
              {p.endsWith(".mp4") ? (
                <video src={fileUrl(job.id, p)} controls preload="metadata" />
              ) : (
                <a href={fileUrl(job.id, p)} target="_blank" rel="noreferrer">
                  <img src={fileUrl(job.id, p)} alt={`${id}번 장면`} loading="lazy" />
                </a>
              )}
              <figcaption>{id}번</figcaption>
              {onNote && (
                <input
                  className="scene-note"
                  placeholder="고칠 점"
                  value={notes?.[id] ?? ""}
                  onChange={(e) => onNote(id, e.target.value)}
                />
              )}
            </figure>
          );
        })}
      </div>
      {!job.preview_video && job.previews.length === 0 && <div className="muted small">미리보기 파일이 없어요.</div>}
    </div>
  );
}

export function FinalView({ job }: { job: JobDetail }) {
  if (!job.final_video) return null;
  const linked = new Set(job.artifacts.script?.scenes.flatMap((scene) => scene.fact_ids ?? []));
  const facts = job.artifacts.research?.facts ?? [];
  return (
    <div className="final">
      <video className="video" src={fileUrl(job.id, job.final_video)}
        poster={job.thumbnail ? fileUrl(job.id, job.thumbnail, job.thumbnail_version) : undefined} controls preload="metadata" />
      <div className="row gap">
        <a className="btn" href={fileUrl(job.id, job.final_video)} download={`${job.title ?? job.concept}.mp4`}>영상 받기</a>
        {job.final_srt && (
          <a className="btn ghost" href={fileUrl(job.id, job.final_srt)} download={`${job.title ?? job.concept}.srt`}>자막 받기</a>
        )}
      </div>
      <WebEvidence job={job} facts={facts.filter((fact) => !linked.size || linked.has(fact.id))} />
    </div>
  );
}

export function ThumbnailView({ job }: { job: JobDetail }) {
  if (!job.thumbnail) return null;
  const url = fileUrl(job.id, job.thumbnail, job.thumbnail_version);
  return (
    <div className="final">
      <img className="video" src={url} alt={`${job.title ?? job.concept} 영상 썸네일`} />
      <a className="btn" href={url} download={`${job.title ?? job.concept}-썸네일.jpg`}>썸네일 받기</a>
    </div>
  );
}
