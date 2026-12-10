import { useRef, useState } from "react";
import { api } from "../api";
import { useData } from "../hooks";
import type { SourceDocument } from "../types";
import { when } from "../util";
import { Icon } from "./Icons";

function fileSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function SourcesPage({ go }: { go: (to: string) => void }) {
  const { data, error, reload } = useData<SourceDocument[]>("/api/sources");
  const [query, setQuery] = useState("");
  const [uploading, setUploading] = useState(false);
  const [failures, setFailures] = useState<string[]>([]);
  const picker = useRef<HTMLInputElement>(null);
  const sources = data?.filter((source) => source.name.toLowerCase().includes(query.trim().toLowerCase()));

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setFailures([]);
    setUploading(true);
    const errors: string[] = [];
    for (const file of files) {
      const body = new FormData();
      body.append("file", file);
      try {
        await api.post<SourceDocument>("/api/sources", body);
      } catch (err) {
        errors.push(`${file.name} · ${(err as Error).message}`);
      }
    }
    setFailures(errors);
    setUploading(false);
    reload();
  };

  return (
    <div className="page">
      <header className="page-head">
        <h1>자료 저장소</h1>
        <span className="grow" />
        <label className="search">
          <Icon name="search" />
          <input aria-label="자료 검색" placeholder="파일 이름으로 찾기" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <button className="btn primary" disabled={uploading} onClick={() => picker.current?.click()}>
          <Icon name="plus" />{uploading ? "올리는 중…" : "자료 올리기"}
        </button>
        <input ref={picker} type="file" hidden multiple accept=".pdf,.pptx" onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          void upload(files);
        }} />
      </header>
      <section className="card">
        <div className="card-title"><span>참고자료{data ? ` (${data.length})` : ""}</span><span className="muted small">PDF · PPTX</span></div>
        {error && <p role="alert" className="err small">{error}</p>}
        {failures.length > 0 && <ul role="alert" className="err small">{failures.map((error, i) => <li key={i}>{error}</li>)}</ul>}
        {!data && !error && <div className="empty">자료를 불러오는 중…</div>}
        {sources?.length === 0 && <div className="empty">{query ? "검색 결과가 없어요." : "새 영상에서 쓸 PDF나 PPTX를 올려 주세요."}</div>}
        {sources?.map((source) => (
          <div className="source-row" key={source.id}>
            <span className="source-icon"><Icon name="file" size={20} /></span>
            <div className="source-details">
              <div className="source-name">{source.name}</div>
              <div className="muted xs">{fileSize(source.size)} · {when(source.added_at)}</div>
            </div>
            <div className="row gap source-actions">
              <a className="btn sm ghost" href={`/api/sources/${source.id}/file`} download>원본 받기</a>
              <button className="btn sm" onClick={() => go(`/c/new/${source.id}`)}>새 대화에 첨부</button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
