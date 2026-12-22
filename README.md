# codex-oauth

책 검색기를 만들 때 답변 생성은 Codex에 맡겼다. 그래도 질문을 입력하면 OpenAI API 키가 필요했다. 검색할 때 질문을 벡터로 바꾸는 코드가 따로 있었기 때문이다.

이런 작업을 몇 번 하면서 매번 확인하던 부분을 Codex 스킬로 묶었다. 쓰고 싶은 앱의 저장소를 열고 어느 기능을 내 Codex 로그인으로 돌릴지 알려주면 된다.

## 설치

Codex에 다음 문장을 입력한다.

```text
$skill-installer https://github.com/parkpython/codex-oauth-skill/tree/main/skills/codex-oauth 설치해줘
```

직접 설치하려면 이 저장소의 [skills/codex-oauth](skills/codex-oauth) 폴더를 통째로 `~/.agents/skills/` 아래에 복사한다. 목록에 안 보이면 Codex를 다시 시작한다.

## 사용 예

수정 전에 키가 어디서 필요한지 확인할 때

```text
$codex-oauth 이 앱에서 API 키를 빼면 어디서 막혀? 코드 수정은 하지 마.
```

내 컴퓨터에서 실행하는 앱에 붙일 때

```text
$codex-oauth 댓글 분류를 내 Codex 로그인으로 돌리게 해줘.
기존 JSON 형식은 유지하고, 응답이 끊기면 DB에 저장하지 마.
```

[로컬 예제](skills/codex-oauth/references/local.md)는 `codex login`으로 ChatGPT에 로그인한 상태에서 쓴다. 입력은 모델 서비스로 전송되고 계정의 사용 한도가 적용된다. 웹 서비스에 내 로그인을 공유하는 용도로 쓰면 안 된다. 사용자가 각자 로그인하는 앱은 [별도의 인증 절차](skills/codex-oauth/references/app-login.md)가 있다.

## 코드만 살펴보기

저장소 루트에서 실행한다. 대상 앱을 실행하거나 네트워크에 연결하지 않는다.

```sh
python3 -I skills/codex-oauth/scripts/scan.py ../my-app
```

예를 들어 아래 결과라면 답변 생성과 임베딩을 따로 살펴봐야 한다.

```text
search.py:14  embeddings
search.py:28  chat
```

줄 단위로 찾기 때문에 다른 이름으로 감싼 함수나 설정 파일에만 있는 호출을 놓칠 수 있다.

## 테스트

Python 3.10 이상과 Node.js 20 이상에서 별도 패키지 없이 실행할 수 있다. 테스트는 가짜 응답을 쓴다.

```sh
python3 -m unittest discover -s tests
node --test tests/stream.test.mjs
```
