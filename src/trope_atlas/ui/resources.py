"""Korean interface text, independent of entity names and source labels."""

TROPE_A = "트로프 A"
TROPE_B = "트로프 B"
TROPE_SELECTION_REMOVED = "새 스냅샷에서 사라진 트로프 선택을 제거했습니다."
SEARCH_EMPTY = "해당하는 항목이 없습니다"

KIND_LABELS = {"character": "캐릭터", "work": "작품", "trope": "트로프"}
MEDIA = {None: "전체", "animated": "애니메이션", "live": "실사", "unknown": "미확인"}
SUPPORT = "등장 비율"
LIFT = "연관성(lift)"
CONFIDENCE = "조건부 등장 비율"
EXPECTED = "기대 등장 수"
DEMO_NOTICE = "가상 시연 데이터 · 작품, 명칭, 연도와 분석 결과는 모두 창작 예시입니다."


DEMO_V2_NOTICE = "분석 기능 시연을 위해 패턴을 의도적으로 설계한 가상 데이터입니다. 실제 연구 결과가 아닙니다."
DEMO_V2_DETAILS = (
    "Trope Atlas의 탐색·분석 기능을 설명하고 검증하기 위해 특정 패턴을 의도적으로 설계한 가상 데이터입니다. "
    "실제 작품·캐릭터에 대한 연구 자료나 현실의 문화적 추세를 재현한 자료가 아닙니다. "
    "등장 빈도, 유형 조합, 매체 차이 및 시대별 변화는 기능 시연 목적에 맞춰 구성했습니다. "
    "발견되는 조합을 실제 창작 경향이나 인과관계의 근거로 해석할 수 없습니다. "
    "명칭은 독자 작성했으며 실존 대상과 우연히 일치할 수 있습니다."
)
