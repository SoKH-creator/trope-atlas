"""Generate the first-party fictional demo. Requires only Python 3.12."""

import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random

SEED = 120051
VERSION = 1
SOURCE = "synthetic:saltglass-v1"
OUTPUT = Path(__file__).resolve().parents[1] / "src/trope_atlas/data/demo_seed"

# Name pairs are independently authored for this fictional setting.
CORE = (
    ("Justice Compass", "정의의 나침반"),
    ("Rule Ledger", "규칙 장부"),
    ("Firm Sentence", "단호한 집행"),
    ("Own Verdict", "독자적 판단"),
    ("Authority Doubt", "권위에 대한 의심"),
    ("Quick Intervention", "즉각 개입"),
    ("Solo Crossing", "홀로 건너기"),
    ("Dry Retort", "냉소적 응답"),
    ("Lost Mooring", "잃어버린 정박지"),
    ("Quiet Kindness", "드러내지 않는 연민"),
    ("Long Plot", "장기 계책"),
    ("Still Face", "감정 절제"),
    ("False Bearing", "거짓 방향표"),
    ("Storm Margin", "위험 여유분"),
    ("Shared Burden", "공동의 짐"),
    ("Pledged Bond", "서약의 유대"),
    ("Keeping Watch", "책임의 망보기"),
    ("Shelter First", "피신처 우선"),
    ("Cinder Key", "잿불 열쇠"),
    ("Silver Wake", "은빛 항적"),
    ("Ochre Flag", "황토색 깃발"),
    ("Harbor Pact", "항구의 협약"),
    ("Clock Tide", "시계 조수"),
    ("Paper Oath", "종이 서약"),
)
SETTINGS = (
    ("Saltglass", "소금유리"),
    ("Reedlight", "갈대빛"),
    ("Fogloom", "안개틀"),
    ("Copper Shoal", "구리 여울"),
    ("Dusk Acre", "해질녘 들판"),
    ("Pearl Fen", "진주 늪"),
    ("Slate Channel", "점판암 수로"),
    ("Ember Quay", "잔불 부두"),
    ("Linen Reef", "아마초"),
    ("Moth Weir", "나방 둑"),
)
MOTIFS = (
    ("Beacon", "등대"),
    ("Map", "지도"),
    ("Letter", "편지"),
    ("Gate", "문"),
    ("Bell", "종"),
    ("Garden", "정원"),
    ("Archive", "기록관"),
    ("Ferry", "나룻배"),
)
EXTRA = tuple(
    (f"{english} {motif}", f"{korean} {translation}")
    for english, korean in SETTINGS
    for motif, translation in MOTIFS
)[:76]
NAMES = (
    ("Irulen", "이루렌"),
    ("Saevun", "새분"),
    ("Merido", "메리도"),
    ("Toravel", "토라벨"),
    ("Yunoru", "유노루"),
    ("Belirin", "벨리린"),
    ("Noevara", "노에바라"),
    ("Kedasu", "케다수"),
    ("Ruvemi", "루베미"),
    ("Solune", "솔루네"),
)
ERAS = (1980, 1990, 2000, 2010, 2020)
MEDIA = ("animated", "live")
TITLE_SEQUENCES = (
    ("Tidal", "조수"),
    ("Starless", "별 없는"),
    ("Hushed", "고요한"),
    ("Returning", "돌아오는"),
    ("Glassbound", "유리에 묶인"),
    ("Woven", "짜인"),
    ("Drifting", "표류하는"),
    ("Dawnlit", "새벽빛"),
    ("Brackish", "기수의"),
    ("Lantern", "등불"),
    ("Windward", "바람받이"),
    ("Hidden", "숨은"),
)
NOTICE = "First-party fictional data generated for Trope Atlas under CC0-1.0."
FAMILIES = ((0, 1, 2, 5), (6, 7, 8, 9), (10, 11, 12, 13), (14, 15, 16, 17))


def _write_json(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _traits(rng, era, work, character):
    group = (work * 10 + character) % 10
    traits = set()
    if group < 8:
        family = FAMILIES[group % len(FAMILIES)]
        traits.update(rng.sample(family, 3))
        if group == 4:
            traits.update(rng.sample(FAMILIES[3], 2))
    # The changing justice/authority combinations recur in both media.
    if group == 0:
        traits.update((0, 1, 2) if era < 2 else (0, 3, 2) if era < 4 else (0, 3, 4))
        if era >= 2:
            traits.discard(1)
        if era == 4:
            traits.discard(2)
    if era == work == character == 0:
        traits.add(18)
    if character % 2 == 0:
        traits.add(19)
    if character % 5 == 0:
        traits.add(20)
    if work == 0:
        traits.add(21)
    if work < era + 1:
        traits.add(22)
    if work < 5 - era:
        traits.add(23)
    shuffled = rng.sample(range(len(CORE), len(CORE) + len(EXTRA)), 10 - len(traits))
    return sorted(traits.union(shuffled))


def generate(output=OUTPUT):
    output.mkdir(parents=True, exist_ok=True)
    works, characters, counts = [], [], Counter()
    trope_names = CORE + EXTRA
    rng = Random(SEED)
    for medium in MEDIA:
        with (output / f"{medium}.csv").open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("feature", "char_id", "work", "char_name"))
            for era, decade in enumerate(ERAS):
                for work in range(12):
                    prefix, ko_prefix = TITLE_SEQUENCES[work]
                    setting, ko_setting = SETTINGS[era]
                    title = f"{prefix} {setting} Chronicle"
                    year = (
                        None if work == 11 else decade + work % (7 if era == 4 else 10)
                    )
                    works.append(
                        {
                            "medium": medium,
                            "title_en": title,
                            "title_ko": f"{ko_prefix} {ko_setting} 연대기",
                            "fictional_release_year": year,
                        }
                    )
                    counts[year // 10 * 10 if year else "unknown"] += 10
                    for character in range(10):
                        char_id = f"{medium}-{era}-{work:02}-{character:02}"
                        given, ko_given = NAMES[character]
                        name = (
                            given
                            if character == 0
                            else f"{given} of {prefix} {setting}"
                        )
                        characters.append(
                            {
                                "char_id": char_id,
                                "name_ko": ko_given
                                if character == 0
                                else f"{ko_prefix} {ko_setting}의 {ko_given}",
                                "aliases_en": [f"{given} under the beacon"]
                                if work == character == 1
                                else [],
                                "aliases_ko": [f"등대 아래 {ko_given}"]
                                if work == character == 1
                                else [],
                            }
                        )
                        traits = _traits(rng, era, work, character)
                        if medium == "live" and 18 in traits:
                            traits.remove(18)
                            traits.append(
                                next(
                                    index
                                    for index in range(len(CORE), 100)
                                    if index not in traits
                                )
                            )
                        for index in sorted(traits):
                            writer.writerow(
                                (trope_names[index][0], char_id, title, name)
                            )
    _write_json(
        output / "metadata.json",
        {
            "provenance": "synthetic fictional values",
            "works": works,
            "characters": characters,
            "tropes": [{"name_en": en, "name_ko": ko} for en, ko in trope_names],
        },
    )
    _write_json(
        output / "manifest.json",
        {
            "source": SOURCE,
            "status": "synthetic",
            "generator": "scripts/generate_demo.py",
            "version": VERSION,
            "seed": SEED,
            "license": "CC0-1.0",
            "notice": NOTICE,
            "counts": {
                "characters": 1200,
                "works": 120,
                "tropes": 100,
                "mappings": 12000,
            },
            "characters_by_medium": dict.fromkeys(MEDIA, 600),
            "characters_by_fictional_decade": counts,
            "sha256": {
                name: sha256((output / name).read_bytes()).hexdigest()
                for name in ("animated.csv", "live.csv", "metadata.json")
            },
        },
    )


if __name__ == "__main__":
    generate()
