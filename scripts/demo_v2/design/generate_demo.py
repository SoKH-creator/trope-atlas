"""Trope Atlas first-party synthetic demo v2. Python 3.12, standard library only.
Run: python design/generate_demo.py --output runtime --truth design/latent_truth.json
Does not read or use external data. All output is deterministic for the bundled inputs.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "generation_config.json").read_text(encoding="utf-8"))
SEED, SOURCE, MEDIA, ERAS, GENRES, NOTICE, NOTICE_KO = (
    CONFIG[k]
    for k in ("SEED", "SOURCE", "MEDIA", "ERAS", "GENRES", "NOTICE", "NOTICE_KO")
)
TYPES, COUNTS, PATTERNS = (CONFIG[k] for k in ("TYPES", "COUNTS", "PATTERNS"))
BUDGETS = {int(k): v for k, v in CONFIG["BUDGETS"].items()}
CONFLICTS = CONFIG["CONFLICTS"]
NARR, SOCIAL = set(CONFIG["NARR"]), set(CONFIG["SOCIAL"])
GENRE_TYPE = CONFIG["GENRE_TYPE"]
ROLE_WEIGHTS = [{int(k): v for k, v in d.items()} for d in CONFIG["ROLE_WEIGHTS"]]
GENRE_TRAITS = CONFIG["GENRE_TRAITS"]
ROLE_TRAITS = {int(k): v for k, v in CONFIG["ROLE_TRAITS"].items()}
SECONDARY = CONFIG["SECONDARY"]


def write_json(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def weighted_pick(rng, seq, weights):
    return rng.choices(seq, weights=weights, k=1)[0]


def sample_weighted(rng, seq, n, weight):
    # Successive weighted draws without replacement. Input order is fixed.
    seq = list(seq)
    out = []
    assert n <= len(seq), (n, len(seq))
    for _ in range(n):
        j = weighted_pick(rng, list(range(len(seq))), [weight(c) for c in seq])
        out.append(seq.pop(j))
    return out


def t(c):
    return c["traits"]


def add(c, tag):
    if tag in t(c):
        return True
    new = t(c) | {tag}
    if tag == 82:
        new.add(64)
    if tag == 78 and 72 not in new:
        return False
    if tag == 74 and 71 not in new:
        return False
    if new & c["blocked"]:
        return False
    if any(a in new and b in new for a, b in CONFLICTS):
        return False
    if len(new & SOCIAL) > 1 or len(new & NARR) > 1:
        return False
    for k, (p, _) in PATTERNS.items():
        if k not in c["pattern"] and set(p) <= new:
            return False
    if len(new) > c.get("budget", 14):
        return False
    t(c).update(new)
    return True


def generate(output, truth):
    rng = Random(SEED)
    catalog = json.loads((ROOT / "trope_catalog.json").read_text(encoding="utf-8"))
    assert [x["id"] for x in catalog] == [f"T{i:03}" for i in range(1, 101)]
    names = {i + 1: x["name_en"] for i, x in enumerate(catalog)}
    title_pool = defaultdict(list)
    for line in (ROOT / "work_titles.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        g, ko, en = line.split("|")
        title_pool[g].append((ko, en))
    name_pools = json.loads((ROOT / "name_pools.json").read_text(encoding="utf-8"))
    all_names = []
    for pool in name_pools:
        pairs = []
        for fam in pool["family"].split("|"):
            fk, fe = fam.split(" ")
            for given in pool["given"].split("|"):
                gk, ge = given.split(" ")
                if pool["order"] == "family_first":
                    ko = fk + ("" if pool["system"] == "Korean" else " ") + gk
                    en = fe + " " + ge
                else:
                    ko = gk + " " + fk
                    en = ge + " " + fe
                pairs.append((ko, en, gk, ge))
        rng.shuffle(pairs)
        all_names.append(pairs)
    works = []
    chars = []
    title_idx = Counter()
    wid = 0
    for mi, medium in enumerate(MEDIA):
        for ei, era in enumerate(ERAS):
            genres = [
                g
                for g in range(6)
                for _ in range(
                    (1 if g != 5 else 0) if ei == 5 else (1 if g == ei else 2)
                )
            ]
            rng.shuffle(genres)
            years = (
                []
                if ei == 5
                else list(range(int(era), int(era) + (7 if ei == 4 else 10)))
            )
            year_pool = (
                years + [years[j % len(years)] for j in range(11 - len(years))]
                if years
                else [None] * 5
            )
            rng.shuffle(year_pool)
            remaining = {k: COUNTS[k][ei] // 2 for k in TYPES}
            group = []
            for wi, g in enumerate(genres):
                idx = title_idx[g]
                title_idx[g] += 1
                ko, en = title_pool[GENRES[g]][idx]
                w = {
                    "work_id": f"W{wid + 1:03}",
                    "medium": medium,
                    "era": era,
                    "genre": g,
                    "title_en": en,
                    "title_ko": ko,
                    "fictional_release_year": year_pool[wi],
                    "naming": wid % 4,
                    "members": [],
                }
                wid += 1
                works.append(w)
                for ci in range(10):
                    ks = [k for k in TYPES if remaining[k]]
                    k = weighted_pick(
                        rng,
                        ks,
                        [
                            remaining[k] * GENRE_TYPE[g][list(TYPES).index(k)]
                            for k in ks
                        ],
                    )
                    remaining[k] -= 1
                    nk, ne, gk, ge = all_names[w["naming"]].pop()
                    c = {
                        "id": f"v2-{medium}-{wid:03}-{ci + 1:02}",
                        "work": w,
                        "primary": k,
                        "secondary": None,
                        "name_ko": nk,
                        "name_en": ne,
                        "given_ko": gk,
                        "given_en": ge,
                        "aliases_ko": [],
                        "aliases_en": [],
                        "traits": set(),
                        "blocked": set(),
                        "pattern": set(),
                    }
                    w["members"].append(c)
                    chars.append(c)
                    group.append(c)
            assert not any(remaining.values())
            # Exact era patterns per medium; S4 nested in S3.
            for key, preferred in [
                ("A", "P01"),
                ("B", "P02"),
                ("C", "P03"),
                ("S3", "P05"),
            ]:
                need = PATTERNS[key][1][ei] // 2
                choices = [c for c in group if c["primary"] == preferred]
                chosen = rng.sample(choices, need)
                for c in chosen:
                    c["pattern"].add(key)
                    t(c).update(PATTERNS[key][0])
                if key == "S3":
                    for c in rng.sample(chosen, PATTERNS["S4"][1][ei] // 2):
                        c["pattern"].add("S4")
                        t(c).update(PATTERNS["S4"][0])
    assert len(chars) == 1200 and len(works) == 120 and set(title_idx.values()) == {20}
    # Two deliberate same-title cross-medium pairs are encoded in the title file.
    # Six deliberate same-name pairs across different works, same naming system.
    for i in range(6):
        left = works[i]["members"][0]
        right = next(
            w["members"][1]
            for w in works[60:]
            if w["naming"] == left["work"]["naming"]
            and not w["members"][1].get("same_name")
        )
        for k in ["name_ko", "name_en", "given_ko", "given_en"]:
            right[k] = left[k]
        right["same_name"] = True
    # 100 meaningful character aliases: familiar given name.
    for c in rng.sample(chars, 100):
        c["aliases_ko"] = [c["given_ko"]]
        c["aliases_en"] = [c["given_en"]]
    # 20 meaningful shortened work titles, independent authored title fragments.
    aliases = {
        "Testimony at Dawn": ("새벽 증언", "Dawn Testimony"),
        "Fingerprints in the Empty Drawer": ("빈 서랍", "Empty Drawer"),
        "Witness in the Rain": ("빗속 목격자", "Rain Witness"),
        "The Silent Assembly": ("침묵 의회", "Silent Assembly"),
        "The Square Beyond the Wall": ("벽 너머 광장", "Beyond the Wall"),
        "The Owner of the Empty Seat": ("빈 의자", "Empty Seat"),
        "The Shore Beyond Return": ("돌아갈 수 없는 해안", "Beyond Return"),
        "The Canyon Without Wind": ("바람 없는 협곡", "Windless Canyon"),
        "The Village Off the Map": ("지도 밖 마을", "Off the Map"),
        "Letters Left by Summer": ("여름 편지", "Summer Letters"),
        "The Empty Pot by the Window": ("빈 화분", "Empty Pot"),
        "Two at the Winter Bus Stop": ("겨울 정류장", "Winter Bus Stop"),
        "The Fifth Rehearsal": ("다섯 번째 합주", "Fifth Rehearsal"),
        "The Seventh Orbit": ("일곱째 궤도", "Seventh Orbit"),
        "The Observatory Without Light": ("빛 없는 관측소", "Dark Observatory"),
        "Equations in the Glasshouse": ("온실의 방정식", "Glasshouse Equations"),
        "The Last Light at the Border": ("국경의 불빛", "Border Light"),
        "The Tree at the Ceasefire Line": ("휴전선 나무", "Ceasefire Tree"),
        "A Rest Beneath the Steel Bridge": ("철교의 휴식", "Steel Bridge Rest"),
        "The Unnamed Field Medic": ("이름 없는 군의관", "Unnamed Medic"),
    }
    # Duplicate-title works use alias only on animated entry, total 20.
    for w in works:
        key = w["title_en"]
        a = (
            aliases.get(key)
            if (
                w["medium"] == "animated"
                or key not in ("Testimony at Dawn", "The Silent Assembly")
            )
            else None
        )
        w["aliases_ko"] = [a[0]] if a else []
        w["aliases_en"] = [a[1]] if a else []
    # Correct alias equal to its full Korean label by a natural short form.
    for w in works:
        if w["aliases_ko"] == [w["title_ko"]]:
            w["aliases_ko"] = [
                {
                    "돌아갈 수 없는 해안": "돌아갈 해안",
                    "다섯 번째 합주": "다섯째 합주",
                    "이름 없는 군의관": "무명의 군의관",
                }[w["title_ko"]]
            ]
    assert sum(bool(w["aliases_en"]) for w in works) == 20
    # Rare, concentrated, and independent controls are reserved from normal filling.
    for c in chars:
        c["blocked"].update({29, 53, 70, 92, 99, 100})
    # A high concentration is meaningful in a crime work; prefer adversarial types.
    crime = [w for w in works if w["genre"] == 0]
    # Choose three in each medium, maximizing non-P02 availability.
    concentrated = []
    for m in MEDIA:
        eligible = [w for w in crime if w["medium"] == m]
        eligible.sort(
            key=lambda w: (
                -sum(
                    c["primary"] in ["P09", "P05", "P07", "P08", "U", "P04"]
                    for c in w["members"]
                ),
                w["work_id"],
            )
        )
        concentrated.extend(eligible[:3])
    for w, n in zip(concentrated, CONFIG["concentration_counts"]):
        selected = sample_weighted(
            rng,
            [c for c in w["members"] if c["primary"] != "P02"],
            n,
            lambda c: 6 if c["primary"] in ["P09", "P05", "P07", "P08", "P04"] else 1,
        )
        for c in selected:
            c["blocked"].remove(53)
            t(c).add(53)
    rareworks = rng.sample(
        [w for w in works if w["genre"] in (2, 5)], CONFIG["rare_count"]
    )
    rarechars = [
        weighted_pick(
            rng,
            w["members"],
            [5 if c["primary"] in ("P04", "P07", "P10") else 1 for c in w["members"]],
        )
        for w in rareworks
    ]
    for i, c in enumerate(rarechars):
        c["blocked"].remove(70)
        t(c).add(70)
        if i < CONFIG["rare_pair_count"]:
            t(c).add(69)
        else:
            c["blocked"].add(69)
    # Medium comparison: assign exact 2x2 cells with role/genre affinity.
    for m, (n_combat, n_risk, n_both) in CONFIG["medium_pair_counts"].items():
        pool = [c for c in chars if c["work"]["medium"] == m]

        def cb(c):
            return (
                1
                + 4 * (c["primary"] in ("P02", "P07"))
                + 3 * (c["work"]["genre"] in (0, 2, 5))
            )

        def risk(c):
            return (
                1
                + 3 * (c["primary"] in ("P02", "P03", "P07"))
                + 2 * (c["work"]["genre"] in (0, 2, 5))
            )

        both = sample_weighted(rng, pool, n_both, lambda c: cb(c) * risk(c))
        ids = {c["id"] for c in both}
        combat = sample_weighted(
            rng, [c for c in pool if c["id"] not in ids], n_combat - n_both, cb
        )
        ids.update(c["id"] for c in combat)
        riskonly = sample_weighted(
            rng, [c for c in pool if c["id"] not in ids], n_risk - n_both, risk
        )
        for c in both + combat:
            c["blocked"].remove(92)
            t(c).add(92)
        for c in both + riskonly:
            c["blocked"].remove(29)
            t(c).add(29)
    independent = chars.copy()
    rng.shuffle(independent)
    for i, c in enumerate(independent):
        if i < CONFIG["independent_counts"]["T099"]:
            c["blocked"].remove(99)
            t(c).add(99)
        if (
            i < CONFIG["independent_counts"]["intersection"]
            or CONFIG["independent_counts"]["T099"]
            <= i
            < CONFIG["independent_counts"]["T099"]
            + CONFIG["independent_counts"]["T100"]
            - CONFIG["independent_counts"]["intersection"]
        ):
            c["blocked"].remove(100)
            t(c).add(100)
    # Establish social and narrative roles. Background roles are not exposed as hidden fields.
    for w in works:
        members = w["members"]
        g = w["genre"]
        for c in members:
            if 53 in t(c):
                role = 53
            elif c["primary"] == "P02":
                role = 51
            else:
                weights = ROLE_WEIGHTS[g].copy()
                for r, pref in [
                    (51, ("P01",)),
                    (59, ("P03",)),
                    (52, ("P09",)),
                    (56, ("P06",)),
                    (57, ("P05",)),
                ]:
                    if c["primary"] in pref and r in weights:
                        weights[r] *= 4
                role = weighted_pick(rng, list(weights), list(weights.values()))
            t(c).add(role)
            c["role"] = role
        heroes = sample_weighted(
            rng,
            members,
            1 + (rng.random() < 0.35),
            lambda c: (
                1
                + 4
                * (c["primary"] in ("P01", "P02", "P03", "P04", "P06", "P07", "P10"))
            ),
        )
        ids = {c["id"] for c in heroes}
        enemies = sample_weighted(
            rng,
            [c for c in members if c["id"] not in ids],
            rng.randint(1, 3),
            lambda c: (
                1 + 5 * (c["primary"] in ("P09", "P08", "P05", "P07") or 53 in t(c))
            ),
        )
        eids = {c["id"] for c in enemies}
        for c in members:
            nar = (
                71
                if c["id"] in ids
                else 72
                if c["id"] in eids
                else weighted_pick(rng, [73, 75, 76, 79], [6, 3, 1, 2])
            )
            t(c).add(nar)
            c["narrative"] = nar
    # Core selection: probabilities are proposals, not guaranteed marginal rates.
    for c in chars:
        _, core, supp = TYPES[c["primary"]]
        for tag in core:
            if rng.random() < CONFIG["core_proposal_probability"]:
                add(c, tag)
        for tag in core:
            if len(t(c) & set(core)) >= 2:
                break
            add(c, tag)
        assert not core or len(t(c) & set(core)) >= 2, (c["id"], c["primary"], t(c))
    # Mixed types, 90 per medium, 1 or 2 non-duplicate compatible traits.
    for m in MEDIA:
        pool = [c for c in chars if c["work"]["medium"] == m and c["primary"] != "U"]
        rng.shuffle(pool)
        n = 0
        for c in pool:
            if n == CONFIG["mixed_per_medium"]:
                break
            options = SECONDARY[c["primary"]].copy()
            rng.shuffle(options)
            for k in options:
                backup = set(t(c))
                tags = list(dict.fromkeys(TYPES[k][1] + TYPES[k][2]))
                rng.shuffle(tags)
                count = 0
                target = rng.randint(1, 2)
                for tag in tags:
                    if (
                        tag in backup
                        or tag in TYPES[c["primary"]][1] + TYPES[c["primary"]][2]
                    ):
                        continue
                    if add(c, tag):
                        count += 1
                    if count >= target:
                        break
                if count:
                    c["secondary"] = k
                    n += 1
                    break
                c["traits"] = backup
        assert n == CONFIG["mixed_per_medium"]
    # Allocate exact slot histogram while respecting preassigned minimums.
    for m in MEDIA:
        pool = [c for c in chars if c["work"]["medium"] == m]
        rng.shuffle(pool)
        pool.sort(key=lambda c: -len(t(c)))
        available = {k: v // 2 for k, v in BUDGETS.items()}
        for c in pool:
            ks = [k for k, v in available.items() if v and k >= len(t(c))]
            assert ks, (c["id"], len(t(c)), available)
            # Prefer lower feasible slots if constrained. Higher slots remain available
            # for other equally feasible candidates; descending required counts ensures feasibility.
            c["budget"] = weighted_pick(rng, ks, [available[k] for k in ks])
            available[c["budget"]] -= 1
        assert not any(available.values())
    # Optional support traits then weighted individual filling, no forced random deletion.
    for c in chars:
        _, core, supp = TYPES[c["primary"]]
        supp = supp.copy()
        rng.shuffle(supp)
        for tag in supp:
            if rng.random() < CONFIG["support_proposal_probability"]:
                add(c, tag)
        while len(t(c)) < c["budget"]:
            available = [
                i
                for i in range(1, 101)
                if i not in t(c)
                and i not in c["blocked"]
                and i not in SOCIAL
                and i not in NARR
            ]
            g = c["work"]["genre"]

            def weight(i):
                w = 1.0
                if i in core:
                    w *= 5
                if i in supp:
                    w *= 4
                if i in GENRE_TRAITS[g]:
                    w *= 3
                if i in ROLE_TRAITS[c["role"]]:
                    w *= 3
                if i in range(81, 91):
                    w *= 0.65
                if i in (74, 78, 82, 83, 87, 89):
                    w *= 0.55
                return w

            while available:
                tag = weighted_pick(rng, available, [weight(i) for i in available])
                available.remove(tag)
                if add(c, tag):
                    break
            else:
                raise ValueError(f"no eligible fill: {c['id']}")
    # SD-5: one controlled fixture correction, not a random total-count adjustment.
    # The original seed output had no (100%, 100%) example for the two demo axes.
    # Replace a non-core, non-reserved filler in a single primary P02 character.
    axis_full = {1, 4, 30, 25, 26, 29}
    if not any(axis_full <= t(c) for c in chars):
        c = next(c for c in chars if c["id"] == "v2-animated-028-04")
        assert c["primary"] == "P02" and c["secondary"] is None
        assert axis_full - t(c) == {26} and 12 in t(c)
        assert 12 not in TYPES[c["primary"]][1] + TYPES[c["primary"]][2]
        before = len(t(c))
        t(c).remove(12)
        assert add(c, 26) and len(t(c)) == before and axis_full <= t(c)
    assert any(axis_full <= t(c) for c in chars)
    # Generator internal invariants (independent SD-5 not performed here).
    assert len({c["id"] for c in chars}) == 1200
    assert Counter(len(t(c)) for c in chars) == BUDGETS
    assert set().union(*(t(c) for c in chars)) == set(range(1, 101))
    assert sum(len(t(c)) for c in chars) == 12000
    assert sum(c["secondary"] is not None for c in chars) == 180
    assert sum(c["primary"] == "U" for c in chars) == 168
    assert Counter(Counter(c["name_en"] for c in chars).values()) == {1: 1188, 2: 6}
    assert Counter(Counter(w["title_en"] for w in works).values()) == {1: 116, 2: 2}
    for c in chars:
        assert not any(a in t(c) and b in t(c) for a, b in CONFLICTS)
        assert not c["blocked"] & t(c)
        assert 82 not in t(c) or 64 in t(c)
        assert 78 not in t(c) or 72 in t(c)
        assert 74 not in t(c) or 71 in t(c)
    for k, (p, counts) in PATTERNS.items():
        assert [
            sum(set(p) <= t(c) for c in chars if c["work"]["era"] == e) for e in ERAS
        ] == counts, k
    assert [sum(i in t(c) for c in chars) for i in (99, 100)] == [360, 400]
    assert sum({99, 100} <= t(c) for c in chars) == 120
    assert sum(70 in t(c) for c in chars) == 3
    assert sum({69, 70} <= t(c) for c in chars) == 2
    assert sorted(
        [
            sum(53 in t(c) for c in w["members"])
            for w in works
            if any(53 in t(c) for c in w["members"])
        ]
    ) == [2, 3, 3, 4, 5, 7]
    for m, n1, n2, b in [("animated", 180, 240, 132), ("live", 96, 180, 48)]:
        pool = [c for c in chars if c["work"]["medium"] == m]
        assert len(pool) == 600 and sum(len(t(c)) for c in pool) == 6000
        assert [sum(i in t(c) for c in pool) for i in (92, 29)] == [n1, n2]
        assert sum({92, 29} <= t(c) for c in pool) == b
    output.mkdir(parents=True, exist_ok=True)
    for medium in MEDIA:
        with (output / f"{medium}.csv").open("w", encoding="utf-8", newline="") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(["feature", "char_id", "work", "char_name"])
            for c in chars:
                if c["work"]["medium"] == medium:
                    for i in sorted(t(c)):
                        wr.writerow(
                            [names[i], c["id"], c["work"]["title_en"], c["name_en"]]
                        )
    meta = {
        "provenance": "synthetic fictional values",
        "works": [
            {
                k: w[k]
                for k in (
                    "medium",
                    "title_en",
                    "title_ko",
                    "fictional_release_year",
                    "aliases_en",
                    "aliases_ko",
                )
            }
            for w in works
        ],
        "characters": [
            {
                "char_id": c["id"],
                **{k: c[k] for k in ("name_ko", "aliases_en", "aliases_ko")},
            }
            for c in chars
        ],
        "tropes": [
            {k: x[k] for k in ("name_en", "name_ko", "definition_ko")} for x in catalog
        ],
    }
    write_json(output / "metadata.json", meta)
    write_json(
        output / "manifest.json",
        {
            "source": SOURCE,
            "status": "synthetic",
            "generator": "design/generate_demo.py",
            "version": CONFIG["version"],
            "seed": SEED,
            "license": "CC0-1.0",
            "notice": NOTICE,
            "notice_ko": NOTICE_KO,
            "counts": {
                "characters": 1200,
                "works": 120,
                "tropes": 100,
                "mappings": 12000,
            },
            "characters_by_medium": dict.fromkeys(MEDIA, 600),
            "characters_by_fictional_decade": {
                e: sum(c["work"]["era"] == e for c in chars) for e in ERAS
            },
            "sha256": {
                n: hashlib.sha256((output / n).read_bytes()).hexdigest()
                for n in ("animated.csv", "live.csv", "metadata.json")
            },
        },
    )
    truth.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        truth,
        {
            "purpose": "generator-only latent information; never an analysis input",
            "works": [
                {
                    k: w[k]
                    for k in ("work_id", "medium", "title_en", "genre", "era", "naming")
                }
                for w in works
            ],
            "characters": [
                {
                    "char_id": c["id"],
                    "work_id": c["work"]["work_id"],
                    "primary": c["primary"],
                    "secondary": c["secondary"],
                    "reserved_patterns": sorted(c["pattern"]),
                    "social_role": c["role"],
                    "narrative_role": c["narrative"],
                    "budget": c["budget"],
                }
                for c in chars
            ],
        },
    )
    print(
        "Generator internal checks passed: 1200 characters, 120 works, 100 tropes, 12000 mappings."
    )
    print(
        "Core minimums, exact era/media/independent/rare/concentrated patterns, names and budgets checked."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=ROOT.parent / "runtime")
    p.add_argument("--truth", type=Path, default=ROOT / "latent_truth.json")
    a = p.parse_args()
    generate(a.output, a.truth)
