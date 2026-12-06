# 에이전트 개발 작업 이어가기

이 브랜치는 강의자료 기반 숏폼 에이전트의 로컬 작업을 다른 컴퓨터에서 이어가기 위한 스냅샷이다.

- 삽화는 훅을 우선으로 영상당 기본 1회, 최대 2회 생성한다. `config.yaml`의 `illustration.max_per_video`를 0으로 설정하면 이미지 모델을 호출하지 않는다.
- 콘티가 장면별 명세를 작성하고, OpenRouter의 Gemini 3.1 Flash Image에 `app/prompts/illustration.md`, `assets/illustration-style.png`, 인접 장면 렌더 프레임과 함께 전달한다. 생성 이미지와 요청 기록은 작업 폴더에서 재사용한다.
- 사용자가 선택한 화풍은 정면에서 본 단색 평면 도형, 크림 바탕, 테라코타와 청록이다. 9:16 프레임을 배경까지 채우고, 채팅 훅의 말풍선은 상단에 합성한다. 핵심 단서가 말풍선이나 자막에 가려지지 않는지 전체 미리보기에서 확인한다.
- [훅 합성 예시](samples/illustration-review/hook.png)와 [1080×1920 썸네일](samples/illustration-review/thumbnail.png)은 같은 생성 삽화를 사용했다. 예시 생성은 약 $0.069이고 썸네일에는 새 이미지 호출이 없었다. 썸네일은 이 예제용 파일이며 자동 생성 단계는 아직 없다.
- 조사 단계의 로컬 임베딩 검색 변경도 포함한다. 설치와 실행은 [README](README.md)를 참고한다. 이미지 생성 등 실제 API 실행에 필요한 `.env`는 새 컴퓨터에서 별도로 설정한다.
- 테스트 명령은 `uv run python -m unittest discover -s tests`다. 로컬 작업 DB, 자격 증명, 대용량 실험 렌더는 이 브랜치에 포함되지 않는다.
