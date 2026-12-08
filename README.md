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
강의자료 PDF/PPTX를 첨부한다. 해당 자료에서 주제의 핵심 근거를 확보한 뒤 개요와 대본을 만들고, 필요한 경우 허용 도메인의 웹 자료로 보충한다. 강의에 명시된 필수 항목과 근거 페이지를 조사에서 기록하고, 개요가 각 항목을 원래 순서대로 어느 장면에서 다루는지 검사한다. 기존 편집장 검토가 실제 내레이션의 누락도 확인한다.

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

HyperFrames 파이프라인은 새 영상의 첫 훅에 삽화 생성을 기본으로 1회 시도합니다. 본문은 기존 도식으로 전달하기 어려운 단서가 있을 때만 삽화를 선택합니다. 이미지 모델은 콘티가 선택한 `samples/hook_style_gallery/`의 참조 이미지 최대 2장, 장면 명세와 인접 장면의 렌더 프레임을 받습니다. 소재와 문구가 모두 맞는 갤러리 이미지는 재사용할 수 있습니다. 배경 삽화는 천천히 확대되며, 화면 글자와 강조 동작은 HyperFrames의 기존 타임라인에서 재생합니다.

`config.yaml`의 `illustration.max_per_video`는 기본 1회이며 0으로 끄거나 2회까지 허용할 수 있습니다. 요청은 작업별로 기록하고 이미지가 생성되면 미리보기와 최종 렌더에서 재사용합니다. 생성 실패 또는 삽화 장면에 수정 피드백이 있으면 해당 장면은 기존 템플릿으로 돌아갑니다. 인접 장면과의 시각적 연결은 전체 미리보기에서 확인할 수 있습니다.


### 물체별 애니메이션

Chapter 콘티의 `object_motions`가 SVG 소품의 시작·도착 위치와 동작을 시작할 내레이션 단어를 지정합니다. HyperFrames는 장면당 최대 세 물체를 독립적으로 등장시키거나 이동·확대합니다. 이 동작은 삽화 생성 설정이 꺼져 있어도 사용할 수 있으며, 추가 이미지 생성 요청이 발생하지 않습니다.

### 영역과 카드 상태

`Chapter:region`은 이름이 붙은 영역과 최대 네 슬롯을 그립니다. `insert`, `remove`, `replace`로 슬롯에 든 카드를 바꿀 수 있습니다. 기존 `Chapter:board`도 같은 카드 동작을 쓰며, `transfer`는 보이는 카드에서 다른 카드로 이동한 뒤 도착 카드의 반응을 표현합니다. 이 동작은 SVG·HTML 타임라인에서 재생됩니다. 수치·한도는 `Chapter:meter`, 같은 기준으로 비교는 `Chapter:compare`, 처리·누락 구간은 `Chapter:trace`, 조건 분기는 `Chapter:branch`에서 그립니다. 책상 위에 말풍선·문서·카드를 배치하려면 `Chapter:surface`를, 문서 한 장 안에서 처리되거나 건너뛴 구간을 표시하려면 `Chapter:trace`의 `mode: document`를 사용합니다.

### 구조와 재사용 장면

콘티 에이전트는 대본에서 보여 줄 관계에 맞춰 HTML 템플릿과 내레이션에 연결할 동작을 고릅니다.

| 템플릿 | 구도 변형 | 동작 |
| --- | --- | --- |
| `Chapter:tree` | 가지형 `branches`, 들여쓰기 목록 `outline` | `reveal_node`로 부모와 자식을 연결 |
| `Chapter:layers` | 쌓인 층 `stack`, 서로 감싸는 층 `nested` | `reveal_layer`로 층을 하나씩 배치 |
| `Chapter:exchange` | 가로 왕복 `lanes`, 세로 왕복 `vertical` | `send_request`, `return_result`로 카드를 반대 방향으로 이동 |
| `Chapter:select` | 선택 후 목적지 이동 `move`, 제자리 강조 `spotlight` | `show_candidates`, `move_choice`로 후보를 펼치고 선택 |
| `Chapter:parts` | 가로 블록 `strip`, 세로 문서 구간 `pages` | `separate`, `rejoin`으로 분리하고 재결합 |
| `Chapter:region` | 세로 슬롯 `column`, 가로 트레이 `tray` | `insert`, `remove`, `replace`로 넣기·빼기·교체 |
| `Chapter:meter` | 연속 막대 `bar`, 최대 12개 개별 칸 `cells` | `level`로 수치와 채운 양을 갱신 |
| `Chapter:compare` | 전체 비교표 `table`, 기준별 집중 `spotlight` | `compare_row`로 현재 기준을 강조 |
| `Chapter:trace` | 항목 카드 `cards`, 한 문서 `document`, 순서 트랙 `track` | `visit`, `skip`으로 처리와 건너뜀을 표시 |
| `Chapter:branch` | 두 갈래 강조 `fork`, 경로 통과 `gate` | `choose_path`로 선택한 갈래를 표시 |

구도는 `params.stage.mode`로 지정하며, 생략하면 표의 각 행에서 첫 번째 구도를 씁니다.

### 영상 수정 후 검토

- 훅의 첫 프레임과 첫 1초, 주요 행동 전후를 재생한다. 초반에 의미 있는 움직임이 시작되는지, 기호가 해당 발화에 맞춰 등장하는지, 동작 뒤에 화면이 오래 멈춰 보이지 않는지 확인한다. 동작 중간과 멈춘 직후의 프레임에서 손·소품·카드·자막이 서로 가리지 않는지 확인한다.
- 말풍선이 장치 안이나 독립된 팝업 영역에 온전히 들어가는지, 핵심 단서와 자막을 가리지 않는지 확인한다. 행동이나 내레이션을 반복하는 설명 문구는 뺀다.
- 수정한 영상의 각 장면에 현재 작업의 확정 대본에서 나온 음성이 연결됐는지 확인한다. 다른 주제의 샘플 프로젝트에서 같은 이름의 음성 파일을 그대로 가져오지 않는다. 출처가 불확실하면 대본에서 다시 합성한다. 장면 전환 전후와 끝까지 재생해 음성, 자막, 화면 순서가 맞는지 확인한다.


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
