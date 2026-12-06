# shortform-agent

비전공자에게 AI 개념(토큰, 컨텍스트 윈도우, 임베딩, 환각, RAG, 도구 호출, 에이전트, MCP 등) 하나를 40~60초 세로형 영상으로 소개하는 멀티에이전트 파이프라인.
참고자료(PDF/PPTX: 강의 슬라이드, 공식 문서, 논문)를 근거로 대본을 쓰고 검증한다.

방향
- 각 편은 독립적이다. 앞편을 봤다고 가정하지 않는다(사용자가 시리즈로 묶은 경우만 예외).
- 같은 개념에는 늘 같은 비유를 쓰고, 한 비유를 여러 개념에 쓰지 않는다. 사람이 개요에서 승인하고 영상이 완성된 비유만 기억 저장소(지금은 memory/analogies.json, 나중에 gbrain)에 남는다.
- 개념별 정의, 핵심, 자주 생기는 오해, 비유 후보는 concepts/ai.yaml에 사람이 검토해서 둔다.
- 금방 낡는 최신 소식보다 1~2년 유지되는 개념을 다룬다. 한 편에 새 전문용어는 1~2개까지.

## 현재 상태

| 단계 | 구현 | 모델 (config.yaml) |
| --- | --- | --- |
| **1. 자료조사·정보정리·핵심 파악** | | |
| Ingestor (PDF/PPTX → Markdown) | pymupdf4llm, LibreOffice | — |
| Researcher (사실 목록 + 핵심 한 문장, 사실마다 근거 페이지) | LLM | claude-haiku-5.5 |
| 웹 보충 조사 (근거 부족일 때만, 허용 도메인만, 출처 URL은 실제 검색 결과만 인정) | LLM + Exa 검색 | claude-haiku-5.5 |
| **2. 개요 작성** | | |
| Outliner (담을 정보와 순서: 장별 역할·내용·근거 사실, 비유, 외우기 공식, 관통 예시. 화면은 정하지 않음) | LLM | claude-sonnet-5.5 |
| **3. 스크립트 작성** | | |
| Scriptwriter (글자 수·장면 수 검증 후 재요청) | LLM | claude-sonnet-5.5 |
| Reviewer 편집장 (전달력 채점 + 팩트체크, 기준 미달·사실 오류면 작가에게 반려, 최대 2회) | LLM | claude-opus-5.5 |
| **4. 화면 구성(콘티)** | | |
| Storyboarder (확정된 대본에 맞춰 장면마다 관계 → 구도, 주인공, 말하는 순간마다 쌓이는 순서. 관계-구도 짝·낱말 위치 검증) | LLM | claude-sonnet-5.5 |
| **5. 영상 생성** | | |
| Narrator (TTS + 단어 타이밍) | edge-tts, 실패 시 무음 | — |
| Visual Director (승인된 콘티를 템플릿 명세로 옮김, 콘티와 구도가 다르면 재요청) | LLM | claude-sonnet-5.5 |
| Coder (scene_spec → Manim) | 템플릿에서 결정적 생성 (TitleCard, FlowDiagram, Compare, TokenSplit, MeaningMap, ChatBubbles, StackViz) | — |
| Critic (길이 검사 + 키프레임 비전 검사, 불합격 시 Director가 재명세) | LLM | claude-haiku-5.5 |
| Composer (합성, 자막, 라우드니스) | ffmpeg | — |
| 사람 개입 (개요 승인·새 비유 승인, 대본 승인, 콘티 승인, 장면 수정) | 터미널 (텔레그램은 2주 차) | — |

## API 키

프로젝트 폴더에 `.env` 파일을 만들고 `OPENROUTER_API_KEY=...` 한 줄을 넣는다(.gitignore에 포함됨).
키 없이 확인하려면 `--stub`(전부 고정 결과) 또는 `tests/fake_llm_run.py`(가짜 LLM으로 LLM 경로 시험)를 쓴다.

## 실행

```bash
uv sync
uv run python scripts/make_sample_pdf.py
uv run python -m app.cli make --source samples/stack_lecture.pdf --concept 스택 --auto-approve
```

`--stub`을 붙이면 LLM 없이 실행한다. `--auto-approve`를 빼면 대본 승인과 장면 수정을 터미널에서 직접 입력한다.
멈춘 작업은 `uv run python -m app.cli resume <job_id>`로 이어서 실행한다.
결과물은 `jobs/<job_id>/final.mp4`, 중간 산출물은 같은 폴더의 `*.json`.

## 강의자료 검색

조사 단계는 첨부 자료를 페이지 번호가 붙은 짧은 발췌로 나눕니다. 영상 주제와 별칭에 의미가 가까운 발췌를 골라 조사 에이전트에 전달하며, 조사 결과에는 전달한 페이지를 인용할 수 있습니다.

`config.yaml`의 `research.embedding_model`은 기존 OpenRouter 키를 사용해 첨부 텍스트를 임베딩합니다. `research.top_k`로 전달할 발췌 수를 조절할 수 있습니다. 모델을 `null`로 설정하거나 임베딩 API 호출이 실패하면 키워드 발췌를 사용합니다.

## 웹 UI (다른 컴퓨터에서 채팅으로 요청)

이 컴퓨터에서 서버를 띄우고, 같은 Tailscale 계정에 로그인한 다른 컴퓨터(윈도우 노트북 등)의 브라우저에서 접속한다.
채팅으로 "임베딩 영상 만들어 줘"라고 하면 이 컴퓨터에서 파이프라인이 돌고, 승인 단계(개요, 대본, 콘티, 장면 검토)마다
대화에 카드가 뜬다. 카드의 버튼으로 승인·수정 요청을 하거나 채팅으로 말해도 된다(채팅은 Haiku가 행동으로 바꾼다).
참고자료 PDF/PPTX를 첨부하면 근거로 쓰고, 없으면 개념 지식과 웹 보충 조사(허용 도메인)로 조사한다.

```bash
cd web && npm install && npm run build && cd ..        # 화면 빌드 (처음, 그리고 web/src를 고친 뒤)
uv run python -m app.web.server                         # Tailscale 주소:8420에서 열림 (config.yaml의 web)
uv run python -m app.web.server --stub                  # LLM 없이 고정 결과로 화면 시험
```

- 비밀번호: `.env`의 `WEB_PASSWORD`. 없으면 처음 실행할 때 `jobs/.web_password`에 만들어 둔다.
- 방화벽(ufw)이 켜져 있으면 Tailscale 쪽만 연다: `sudo ufw allow in on tailscale0 to any port 8420`
- 작업은 한 번에 하나씩 돈다(나머지는 대기열). 서버를 껐다 켜도 승인 대기 작업은 그대로 남고, 멈춘 작업은 "이어서 실행"으로 다시 돌린다.
- 대화·메시지·작업 로그는 `jobs/jobs.sqlite3`에 함께 저장된다. 터미널에서 만든 작업도 작업 기록에 보인다.
- 화면 개발: `uv run python -m app.web.server --stub --host 127.0.0.1 --port 8421` + `cd web && npm run dev`(5173, /api는 8421로 프록시).

### 생성 삽화

HyperFrames 콘티는 훅을 우선으로 삽화 후보를 고릅니다. 이미지 모델은 공통 화풍 규칙, 장면별 소재와 연속 요소, 인접 장면의 실제 렌더 프레임을 받습니다. 자막과 화면 글자는 기존 렌더러에서 합성합니다.

`config.yaml`의 `illustration.max_per_video`는 기본 1회이며 0으로 끄거나 2회까지 허용할 수 있습니다. 요청은 작업별로 기록하고 이미지가 생성되면 미리보기와 최종 렌더에서 재사용합니다. 생성 실패 또는 삽화 장면에 수정 피드백이 있으면 해당 장면은 기존 템플릿으로 돌아갑니다. 인접 장면과의 시각적 연결은 전체 미리보기에서 확인할 수 있습니다.


## 구조

```
app/
  cli.py            # 진입점, 터미널 승인
  orchestrator.py   # 상태머신 (SQLite에 상태 저장)
  job.py            # 작업 폴더, 비용 기록, 설정
  schemas.py        # 에이전트 간 계약 (pydantic)
  agents/roles.py   # Planner, Scriptwriter, FactChecker, Director, Critic
  prompts/          # 역할별 시스템 프롬프트
  render/catalog.py # 템플릿 카탈로그 + scene_spec 검증기
  knowledge.py      # 개념 지식 + 비유 기억 → 프롬프트용 요약
  memory.py         # 비유 기억 저장소 (지금 JSON, 나중에 gbrain)
assets/icons/       # Fluent Emoji Flat, Tabler 아이콘 66개 (MIT, LICENSES.md 참고)
concepts/ai.yaml    # 공용 개념 지식: 정의, 핵심, 오해, 비유 후보 (사람이 검토)
memory/             # 완성된 영상에서 쓴 개념별 비유
  adapters/         # llm.py(OpenRouter), tts.py, parser.py
  render/           # codegen.py, compose.py, templates/
config.yaml         # 역할별 stub/llm 모드, 모델, 예산, TTS, 해상도
```

## 템플릿 확인

`uv run python -W ignore tests/render_templates.py`로 템플릿마다 예시 장면을 검증·렌더하고 마지막 프레임을 `jobs/template_check/*.png`로 뽑는다.

## 시스템 의존성

ffmpeg(libass 포함), cairo, pango, LibreOffice, Noto Sans CJK 폰트.
수식(`MathTex`)을 쓰려면 TeX Live, gbrain을 붙이려면 bun이 추가로 필요하다.
