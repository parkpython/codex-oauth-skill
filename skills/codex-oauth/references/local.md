# 로컬에서 호출할 때

## 터미널에서는 되는데 앱에서는 안 될 때

앱이 실행하는 바이너리로 `codex --version`과 `codex login status`를 확인한다. 상태 문구는 stderr에도 온다. 로그인되지 않았다면 사용자가 자신의 터미널에서 `codex login`으로 로그인한다. 계정 전환이나 로그아웃은 자동으로 하지 않는다.

실제로 macOS에서 터미널에선 되던 CLI가 Python에서만 `Missing optional dependency`로 멈췄다. Python은 Intel용이었고 npm으로 설치한 CLI는 ARM용이었다. 앱을 띄우는 환경에서 아래 값을 비교한다.

```sh
python3 -c 'import platform, shutil; print(platform.machine(), shutil.which("codex"))'
node -p 'process.arch'
```

필요하면 네이티브 인터프리터나 검증한 CLI의 절대 경로를 지정한다. 데스크톱 앱은 셸과 PATH가 다를 수 있고 SDK는 자체 CLI를 포함하기도 한다. 상태 확인과 실제 호출에서 실행 파일, OS 사용자, CODEX_HOME을 맞춘다.

## Python에서 결과 하나 받기

[예제](../assets/codex_text.py)는 로컬 개인용 앱에서 짧은 텍스트 한 건을 동기 처리한다. 실제 호출은 Python 3.14와 Codex CLI 0.165.0에서 확인했다. 다른 버전은 `codex exec --help`와 `codex features list`를 대조한다. 앱에서 허용한 값만 모델과 실행 파일 경로로 받는다.

```python
import json
from codex_text import run_text

schema = {
    "type": "object",
    "properties": {"label": {"type": "string", "enum": ["question", "other"]}},
    "required": ["label"],
    "additionalProperties": False,
}
raw = run_text("Classify the sentence: Where is the train station?", schema=schema)
data = json.loads(raw)
if data not in ({"label": "question"}, {"label": "other"}):
    raise ValueError("Unexpected classification")
```

키를 검사하며 클라이언트를 만드는 코드가 모듈 최상단에 있으면 호출부만 교체해도 앱이 시작되지 않는다. API를 선택했을 때만 해당 클라이언트를 만든다. 비동기 서버에서 동기 함수를 쓸 때는 이벤트 루프를 막지 않게 한다.

분류 작업에서는 형식이 맞아도 다른 항목의 답일 수 있다. 저장 직전에 원본 ID, 허용 라벨, 인용문이 실제 입력에 있는지 확인한다. 시간 초과와 사용량 제한은 분류 결과에서 제외한다. 대량 작업은 완료한 ID를 기록하고 중복 저장 없이 재개한다.

예제는 프롬프트를 표준 입력으로 넘기고 임시 작업 폴더에서 실행한다. JSONL은 실행 상태, `--output-last-message`는 최종 답변에 쓴다. `item.completed` 안의 `error`는 기능을 껐다는 알림일 수 있다. 최상위 `error`, `turn.failed`, 완료 누락, 빈 답변은 실패다.

읽기 전용 샌드박스에서도 파일을 읽을 수 있다. 실행 전에 불필요한 도구와 설정을 제한한다. 도구 이벤트를 보고 결과를 버려도 이미 실행한 작업은 되돌릴 수 없다. 예제는 신뢰하는 로컬 실행 환경을 전제로 한다. 입력은 모델 서비스로 전송된다.

## 화면과 스트리밍

[readTurn](../assets/stream.mjs)은 `@openai/codex-sdk`의 텍스트 이벤트를 소비한다. 앱에서 실행 권한과 도구를 제한한 SDK 스레드를 준비한다. 이미지가 필요 없으면 텍스트만 보낸다.

```js
import { readTurn } from "./stream.mjs";

const input = [
  { type: "text", text: "Read the error message in this screenshot." },
  { type: "local_image", path: temporaryImagePath },
];
const { events } = await thread.runStreamed(input, { signal });
const answer = await readTurn(events, replacePreview, signal);
```

한 항목이 `가`, `가나`, `가나` 순서로 오면 화면에는 `가나`만 남아야 한다. 콜백은 전체 미리보기를 교체한다. 완료 전에 연결이 끊기면 미리보기를 지운다. 새 요청이 오면 이전 요청을 취소하고 현재 요청 ID와 일치할 때만 반환값을 저장한다. 임시 이미지는 실패와 취소를 포함해 finally에서 정리한다. 이 모듈은 Responses API의 델타 이벤트에 쓰지 않는다.

## 게이트웨이와 워커

시뮬레이션 앱에서 웹 요청과 별개로 자식 프로세스가 모델을 불렀다. 웹에서 쓰는 설정을 바꾼 뒤에도 워커가 이전 키를 요구할 수 있다. 워커가 읽는 설정과 클라이언트를 만드는 위치를 찾고, 단독 실행과 큐를 거친 실행을 각각 시험한다. 여러 봇이 있다면 봇마다 모델 접근 권한과 동시 요청 한도를 확인한다. 한 계정이 한도에 걸릴 때 모든 워커가 동시에 재시도하지 않게 한다.

문서 검색 앱은 색인 생성과 검색어 임베딩에 별도 클라이언트를 썼다. 답변 생성만 옮기는 작업에서 벡터 모델까지 바꾸면 기존 색인과 호환되지 않을 수 있다. 검색이 필요한 기능에는 남은 키를 안내한다.

PDF 리더처럼 브라우저에서 쓰는 도구라면 앱 백엔드에 문장 분석처럼 필요한 작업만 노출한다. 로컬 HTTP가 필요하면 루프백에 바인딩하고 요청 출처와 호스트, 앱 인증을 검사한다. 범용 명령 실행, 임의 파일 경로, 브라우저에 노출되는 개인 토큰은 허용하지 않는다.

[Codex 로그인](https://learn.chatgpt.com/docs/auth) · [비대화형 실행](https://learn.chatgpt.com/docs/non-interactive-mode) · [SDK](https://learn.chatgpt.com/docs/codex-sdk)
