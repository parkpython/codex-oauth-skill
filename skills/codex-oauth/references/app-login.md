# 앱 안에서 ChatGPT로 로그인하기

한 사람이 로컬에서 쓰는 CLI와 여러 사람이 설치하는 앱은 인증을 관리하는 주체가 다르다. 앱이 각 사용자의 구독으로 추론하려면 [Sign in with ChatGPT 가이드](https://developers.openai.com/siwc/token-sharing-open-source)에서 대상 앱의 지원 범위를 먼저 확인한다. 유료 앱과 원격 호스팅 서비스는 별도 조건이 있다.

1. 기존 인증 모듈이 있으면 재사용한다. 공식 [등록과 로그인](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) 절차에 맞춰 설치별 호스트 ID를 유지한다. 브라우저에서 PKCE를 쓰고 콜백의 state, ID 토큰과 nonce를 검증한다.
2. 로그인만 허용한 경우 추론을 시작하지 않는다. 승인된 구독 사용 권한을 확인한다. 계정과 워크스페이스별 등록을 분리하고 토큰 갱신과 연결 해제를 처리한다. 토큰을 프런트엔드 번들, URL, 로그에 넣지 않는다.
3. [모델과 요청 형식](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference)을 확인한다. HTTP에서는 공개 Responses API에 `stream: true`, `store: false`와 배열 형태의 `input`을 보낸다. `response.completed`가 오기 전에 실패할 수 있다. 중간 텍스트는 완성된 답으로 저장하지 않는다.
4. [현재 지원 범위](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)와 원래 요청을 대조한다. 대화 이력, 샘플링 옵션, 호스팅 도구처럼 동작에 영향을 주는 항목을 조용히 버리지 않는다. 재현할 수 없으면 기존 기능을 유지하고 차이를 설명한다.

테스트할 때는 구독 동의를 거절한 계정, 스트림 도중 한도 초과, 계정 전환 후 이전 요청이 늦게 끝나는 상황을 포함한다. 이미 로그인된 Codex의 내부 자격 증명을 다른 앱의 인증으로 옮기지 않는다.
