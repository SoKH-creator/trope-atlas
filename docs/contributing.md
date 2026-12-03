# 개발 흐름

기능 Issue에 연결된 `feature/*` 브랜치 또는 버그용 `fix/*` 브랜치에서 작업합니다. Conventional Commits를 사용하고, `main` 대상 PR에서 CI와 변경 사항을 검토합니다. 개발 커밋을 보존하도록 merge commit을 사용합니다. v0.1.0 태그와 Release는 최종 제출 시점에 생성합니다.

커밋 전 `git diff --cached --name-only`와 `git diff --cached`에서 원본, 추출물, 전체 매핑 및 집계, 자격 증명 포함 여부를 확인합니다. 개발용 명령은 루트 README를 참고하세요.
