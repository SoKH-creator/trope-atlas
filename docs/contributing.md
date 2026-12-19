# 개발 흐름

개발을 쉬는 동안에도 [공개 이슈](https://github.com/SoKH-creator/trope-atlas/issues/new/choose)로 오류와 개선 의견을 받습니다. 검토 시점은 정해지지 않았습니다. 재현 예시는 동봉된 가상 시연 데이터를 사용하고, 실제 데이터나 분석 결과, 개인 경로, 로그 원문은 제외해 주세요.

기능 Issue에 연결된 `feature/*` 브랜치 또는 버그용 `fix/*` 브랜치에서 작업합니다. Conventional Commits를 사용하고, `main` 대상 PR에서 CI와 변경 사항을 검토합니다. 개발 커밋을 보존하도록 merge commit을 사용합니다. 기존 태그와 배포본은 유지합니다.

커밋 전 `git diff --cached --name-only`와 `git diff --cached`에서 원본, 추출물, 전체 매핑 및 집계, 자격 증명 포함 여부를 확인합니다. 개발용 명령은 루트 README를 참고하세요.
