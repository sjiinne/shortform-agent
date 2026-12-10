# shortform-agent

비전공자에게 AI 개념(토큰, 컨텍스트 윈도우, 임베딩, 환각, RAG, 도구 호출, 에이전트, MCP 등) 하나를 40~60초 세로형 영상으로 소개하는 멀티에이전트 파이프라인.
참고 문서(PDF/PPTX)나 웹 검색에서 확보한 근거로 대본을 쓰고 검증한다.

방향
- 각 편은 독립적이다. 앞편을 봤다고 가정하지 않는다(사용자가 시리즈로 묶은 경우만 예외).
- 같은 개념에는 늘 같은 비유를 쓰고, 한 비유를 여러 개념에 쓰지 않는다. 사람이 개요에서 승인하고 영상이 완성된 비유만 기억 저장소(지금은 memory/analogies.json, 나중에 gbrain)에 남는다.
- 개념별 정의, 핵심, 자주 생기는 오해, 비유 후보는 concepts/ai.yaml에 사람이 검토해서 둔다.
- 금방 낡는 최신 소식보다 1~2년 유지되는 개념을 다룬다. 한 편에 새 전문용어는 1~2개까지.

## 제작 파이프라인

웹앱에서 영상 주제를 입력하면 아래 순서로 진행한다. 자료를 첨부하거나 자료함에서 관련 문서를 찾으면 문서로 조사한다. 자료가 없거나 “토큰을 웹 검색으로만 조사해서 영상 만들어 줘”처럼 요청하면 웹으로 조사한다.

| 단계 | 처리 내용 |
| --- | --- |
| 1. 문서 분석·조사 | 페이지별 텍스트를 추출하고 관련 발췌를 검색한다. 핵심 근거와 필수 항목에는 출처 페이지를 기록한다. 문서에 핵심 근거가 있어야 진행하며, 필요하면 웹에서 보충한다. 웹 검색만으로 제작할 때는 허용 도메인의 검색 결과 URL과 검색 발췌에서 확인한 원문 인용을 저장한다. |
| 2. 개요 작성·승인 | 핵심 정보, 비유, 장면 순서를 정하고 필수 항목의 반영 여부와 순서를 확인한다. |
| 3. 대본 작성·승인 | 편집장 모델이 전달력, 사실 오류, 필수 항목 누락을 검토한다. 수정이 필요하면 설정된 범위 안에서 보완하고 최종 검토 결과를 승인 화면에 표시한다. |
| 4. 콘티 작성·승인 | 장면별 구도, 화면 요소, 내레이션에 맞춰 재생할 동작을 설계한다. |
| 5. 음성 합성·장면 명세 | TTS로 음성과 단어별 타이밍을 얻는다. 코드가 콘티를 템플릿 명세로 변환하고 동작을 발화 시점에 맞춘다. |
| 6. 첫 훅 삽화·미리보기 | Gemini 이미지 모델로 첫 훅 삽화 생성을 기본 1회 시도한다. 실패하거나 비활성화하면 기존 템플릿을 사용한다. HyperFrames 프로젝트 검사 후 장면별 정지 화면과 전체 미리보기 영상을 만든다. |
| 7. 장면 검토·최종 렌더링 | 수정 요청을 받은 장면의 콘티와 미리보기를 갱신한다. 승인 후 HyperFrames로 최종 렌더링하고 ffmpeg로 자막과 음량을 처리해 세로형 MP4를 저장한다. |

작업 상태는 SQLite에 저장하며, 승인 대기나 중단 이후 이어서 실행할 수 있다. 기본 렌더러는 HyperFrames이며 Manim은 이전 렌더 경로로 지원한다.

## 실행

```bash
uv sync
uv run python scripts/make_sample_pdf.py
uv run python -m app.cli make --source samples/stack_lecture.pdf --concept 스택 --auto-approve
uv run python -m app.cli make --web --concept 토큰
```

`--stub`을 붙이면 LLM 없이 실행한다. `--auto-approve`를 빼면 대본 승인과 장면 수정을 터미널에서 직접 입력한다.
멈춘 작업은 `uv run python -m app.cli resume <job_id>`로 이어서 실행한다.
결과물은 `jobs/<job_id>/final.mp4`, 중간 산출물은 같은 폴더의 `*.json`.

## 참고 문서 검색

웹앱의 **자료 저장소**에서 PDF·PPTX 원본을 올리고, 검색하거나 다시 내려받을 수 있습니다. 대화에 올린 자료도 저장소에 함께 보관됩니다. **새 대화에 첨부**를 누르거나 대화 입력창에서 **저장소에서 선택**을 사용하면 같은 자료로 후속 영상을 요청할 수 있습니다. 원본 저장 경로는 `jobs/_sources/`입니다.

조사 단계는 첨부 자료를 페이지 번호가 붙은 짧은 발췌로 나눕니다. 영상 주제와 별칭에 의미가 가까운 발췌를 골라 조사 에이전트에 전달하며, 조사 결과에는 전달한 페이지를 인용할 수 있습니다.

`config.yaml`의 `research.embedding_model`은 기존 OpenRouter 키를 사용해 첨부 텍스트를 임베딩합니다. `research.top_k`로 전달할 발췌 수를 조절할 수 있습니다. 모델을 `null`로 설정하거나 임베딩 API 호출이 실패하면 키워드 발췌를 사용합니다.

## 렌더링 상세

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
  agents/roles.py   # 조사, 개요, 대본, 편집장 검토, 콘티 역할
  prompts/          # 역할별 시스템 프롬프트
  render/catalog.py # 템플릿 카탈로그 + scene_spec 검증기
  knowledge.py      # 개념 지식 + 비유 기억 → 프롬프트용 요약
  memory.py         # 비유 기억 저장소 (지금 JSON, 나중에 gbrain)
assets/icons/       # Fluent Emoji Flat, Tabler 아이콘 66개 (MIT, LICENSES.md 참고)
concepts/ai.yaml    # 공용 개념 지식: 정의, 핵심, 오해, 비유 후보 (사람이 검토)
memory/             # 완성된 영상에서 쓴 개념별 비유
  adapters/         # llm.py(OpenRouter), tts.py, parser.py
  render/           # HyperFrames 렌더링, 삽화, 자막 합성
config.yaml         # 역할별 stub/llm 모드, 모델, 예산, TTS, 해상도
```

## 템플릿 확인

`uv run python -W ignore tests/render_templates.py`로 템플릿마다 예시 장면을 검증·렌더하고 마지막 프레임을 `jobs/template_check/*.png`로 뽑는다.

## 시스템 의존성

ffmpeg(libass 포함), cairo, pango, LibreOffice, Noto Sans CJK 폰트.
수식(`MathTex`)을 쓰려면 TeX Live, gbrain을 붙이려면 bun이 추가로 필요하다.


### 자동 썸네일

기존 썸네일은 유지한다. 새 영상은 승인된 훅 삽화를 우선 사용하고, 삽화가 없거나 제외됐으면 자막을 입히기 전의 훅 영상에서 화면이 충분히 드러난 프레임을 사용한다. 9:16 표지의 그림이 덜 복잡한 쪽에 영상이 답하는 짧은 질문이나 작업에서 지정한 훅을 크게 표시하고, 주제명은 작은 보조 표시로 둔다. 명시된 훅이 없으면 대본의 첫 질문이나 개요의 질문형 예시를 사용한다. 짧은 질문이 없으면 주제명을 크게 표시한다. 작업 폴더의 선택적 `thumbnail.json`으로 `title`과 `hook`을 지정할 수 있다. 별도 이미지 생성 호출은 사용하지 않는다.
