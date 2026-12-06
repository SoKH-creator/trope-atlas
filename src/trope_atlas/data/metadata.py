import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from .identity import stable_id
from .metadata_policy import (
    LOCAL_METADATA,
    authorize_metadata,
    current_metadata_manifest,
)
from .metadata_schema import METADATA_TABLES
from .permissions import DataLoadError
from .text import search_key

if TYPE_CHECKING:
    from .store import SQLiteStore

type EntityKind = Literal["character", "work", "trope"]
type RecordKind = Literal["label", "metadata", "identifier"]

_RECORDS = {
    "label": ("localized_label", "label_id", "review_status", "proposed", "reviewed"),
    "metadata": (
        "work_metadata",
        "metadata_id",
        "verification_status",
        "candidate",
        "verified",
    ),
    "identifier": (
        "work_identifier_candidate",
        "candidate_id",
        "verification_status",
        "proposed",
        "accepted",
    ),
}
_ORIGINAL = {
    "character": "source_name",
    "work": "source_work_title",
    "trope": "source_trope_name",
}


def _json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _insert(db: sqlite3.Connection, table: str, values: dict) -> None:
    columns = ", ".join(values)
    parameters = ", ".join("?" for _ in values)
    db.execute(
        f"INSERT INTO {table} ({columns}) VALUES ({parameters})", tuple(values.values())
    )


def _get(db: sqlite3.Connection, table: str, field: str, value: str) -> dict:
    result = db.execute(f"SELECT * FROM {table} WHERE {field} = ?", (value,))
    row = result.fetchone()
    if row is None:
        raise KeyError(value)
    return dict(zip((item[0] for item in result.description), row, strict=True))


def _signature(db: sqlite3.Connection, kind: str, entity_id: str) -> str:
    original = _ORIGINAL[kind]
    extra = (
        ", work_id, medium"
        if kind == "character"
        else ", medium"
        if kind == "work"
        else ""
    )
    row = db.execute(
        f"SELECT source_id, {original}{extra} FROM {kind} WHERE {kind}_id = ? "
        "AND record_status = 'active'",
        (entity_id,),
    ).fetchone()
    if row is None:
        raise KeyError(entity_id)
    return _json(row)


def review_subject(kind: RecordKind, **values: str | None) -> str:
    """Bind a citation to the exact assertion that a reviewer is approving."""
    return _json([kind, values])


def _subject(kind: RecordKind, row: dict) -> str:
    fields = {
        "label": ("entity_kind", "entity_id", "language", "label_text", "label_kind"),
        "metadata": ("work_id", "field_name", "value_text", "edition_scope"),
        "identifier": ("work_id", "namespace", "external_id", "edition_scope"),
    }
    return review_subject(kind, **{field: row[field] for field in fields[kind]})


def _field(kind: RecordKind, row: dict) -> str:
    return {
        "label": "localized_label",
        "metadata": row.get("field_name"),
        "identifier": "work_identifier",
    }[kind]


def _rights(db: sqlite3.Connection, source: str, field: str, *extra: str) -> None:
    grant = authorize_metadata(source, field, *LOCAL_METADATA, *extra)
    row = db.execute(
        "SELECT grant_json FROM metadata_source WHERE source_id = ?", (source,)
    ).fetchone()
    if row != (_json(grant.manifest()),):
        raise DataLoadError(
            "SOURCE_PERMISSION_BLOCKED: metadata source approval changed."
        )


def _record_rights(db: sqlite3.Connection, kind: RecordKind, row: dict) -> None:
    extra = ("translate",) if row.get("label_kind") == "translation" else ()
    _rights(db, row["source_id"], _field(kind, row), *extra)


def _entity(kind: RecordKind, row: dict) -> tuple[str, str]:
    if kind == "label":
        return row["entity_kind"], row["entity_id"]
    return "work", row["work_id"]


def _proofs(
    db: sqlite3.Connection, kind: RecordKind, record_id: str
) -> tuple[str, ...]:
    return tuple(
        row[0]
        for row in db.execute(
            "SELECT evidence_id FROM review_evidence WHERE record_kind = ? AND record_id = ? "
            "ORDER BY evidence_id",
            (kind, record_id),
        )
    )


def _store_evidence(
    db: sqlite3.Connection,
    source: str,
    evidence_type: str,
    locator: str,
    subject: str,
    signature: str,
    edition_scope: str | None,
    uri: str | None = None,
) -> str:
    _rights(db, source, "evidence")
    evidence_id = stable_id(
        "evidence", source, evidence_type, locator, subject, signature
    )
    db.execute(
        """
        INSERT INTO evidence (
            evidence_id,source_id,evidence_type,locator,subject_key,subject_signature,
            edition_scope,uri,accessed_at
        ) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(evidence_id) DO NOTHING
    """,
        (
            evidence_id,
            source,
            evidence_type,
            locator,
            subject,
            signature,
            edition_scope,
            uri,
            _now(),
        ),
    )
    existing = _get(db, "evidence", "evidence_id", evidence_id)
    if (existing["edition_scope"], existing["uri"]) != (edition_scope, uri):
        raise ValueError("An existing evidence locator has different provenance.")
    return evidence_id


def _evidence_for(
    db: sqlite3.Connection, kind: RecordKind, row: dict, evidence_id: str
) -> dict:
    evidence = _get(db, "evidence", "evidence_id", evidence_id)
    _rights(db, evidence["source_id"], "evidence")
    if evidence["subject_key"] != _subject(kind, row):
        raise ValueError("Evidence must support the same entity and assertion.")
    if evidence["subject_signature"] != _signature(db, *_entity(kind, row)):
        raise ValueError("Evidence refers to earlier entity details.")
    if kind != "label" and evidence["edition_scope"] != row["edition_scope"]:
        raise ValueError("Evidence must support the same edition.")
    return evidence


def _validate_proofs(
    db: sqlite3.Connection, kind: RecordKind, row: dict, proofs: tuple[str, ...]
) -> None:
    if not proofs:
        raise ValueError("Review requires evidence.")
    for proof in proofs:
        evidence = _evidence_for(db, kind, row, proof)
        if row.get("label_kind") == "display" and (
            evidence["evidence_type"] != "official_name"
            or not evidence["edition_scope"]
        ):
            raise ValueError(
                "Official display names require official, edition-specific evidence."
            )
        if kind != "label" and (
            evidence["evidence_type"] != "direct" or not row["edition_scope"]
        ):
            raise ValueError(
                "Verification requires direct evidence for a specific edition."
            )


def _rebuild_identifiers(db: sqlite3.Connection) -> None:
    db.execute("DELETE FROM work_identifier")
    db.execute("""
        INSERT INTO work_identifier
        SELECT candidate_id, work_id, namespace, external_id, external_url, 'verified',
               source_id, (
                   SELECT min(r.evidence_id) FROM review_evidence r
                   WHERE r.record_kind = 'identifier' AND r.record_id = c.candidate_id
               ), reviewed_at, reviewed_by
        FROM work_identifier_candidate c
        WHERE verification_status = 'accepted' AND conflict = 0
          AND NOT EXISTS (
            SELECT 1 FROM work_identifier_candidate other
            WHERE other.namespace = c.namespace AND other.external_id = c.external_id
              AND other.work_id <> c.work_id AND other.verification_status = 'accepted'
          )
          AND candidate_id = (
            SELECT min(candidate_id) FROM work_identifier_candidate other
            WHERE other.work_id = c.work_id AND other.namespace = c.namespace
              AND other.external_id = c.external_id AND other.edition_scope = c.edition_scope
              AND other.verification_status = 'accepted' AND other.conflict = 0
          )
          AND NOT EXISTS (
            SELECT 1 FROM work_identifier_candidate other
            WHERE other.work_id = c.work_id AND other.namespace = c.namespace
              AND other.verification_status = 'accepted'
              AND (other.external_id <> c.external_id OR other.edition_scope <> c.edition_scope)
          )
    """)


def reconcile_metadata(db: sqlite3.Connection) -> None:
    """Run inside the same transaction as the snapshot replacement."""
    for kind, (table, pk, status, proposed, approved) in _RECORDS.items():
        rows = db.execute(f"SELECT * FROM {table}")
        columns = tuple(item[0] for item in rows.description)
        for values in rows.fetchall():
            row = dict(zip(columns, values, strict=True))
            record_id = row[pk]
            try:
                signature = _signature(db, *_entity(kind, row))
            except KeyError:
                db.execute(
                    "DELETE FROM review_evidence WHERE record_kind = ? AND record_id = ?",
                    (kind, record_id),
                )
                db.execute(f"DELETE FROM {table} WHERE {pk} = ?", (record_id,))
                continue
            if row[status] == approved and row["subject_signature"] != signature:
                db.execute(
                    f"UPDATE {table} SET {status} = ?, reviewed_at = NULL, reviewed_by = NULL, "
                    f"subject_signature = NULL WHERE {pk} = ?",
                    (proposed, record_id),
                )
    _rebuild_identifiers(db)


@dataclass(frozen=True, slots=True)
class NameMatch:
    entity_kind: EntityKind
    entity_id: str
    original: str
    matched_label: str
    source_id: str
    label_id: str | None = None
    language: str | None = None
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class NamePage:
    items: tuple[NameMatch, ...]
    total: int


class MetadataRepository:
    """Local provenance, explicit review and permission-checked default queries."""

    def __init__(self, store: "SQLiteStore") -> None:
        self.store = store

    def _transaction(self, *, write: bool = False):
        return self.store._metadata_transaction(write=write)

    def register_source(self, source_id: str, *, field: str = "evidence") -> None:
        grant = authorize_metadata(source_id, field, *LOCAL_METADATA)
        with self._transaction(write=True) as db:
            db.execute(
                """
                INSERT INTO source_record
                    (source_id,name,source_kind,permission_status,permission_evidence_uri,
                     permission_scope_json,processing_policy,created_at)
                VALUES (?, ?, 'external_metadata', ?, ?, ?, 'allow_local_confirmed', ?)
                ON CONFLICT(source_id) DO NOTHING
            """,
                (
                    source_id,
                    source_id,
                    grant.status,
                    grant.evidence,
                    _json(grant.manifest()),
                    _now(),
                ),
            )
            db.execute(
                "INSERT INTO metadata_source VALUES (?, ?) ON CONFLICT DO NOTHING",
                (source_id, _json(grant.manifest())),
            )
            _rights(db, source_id, field)

    def add_evidence(
        self,
        source_id: str,
        evidence_type: str,
        locator: str,
        subject_key: str,
        *,
        edition_scope: str | None = None,
        uri: str | None = None,
    ) -> str:
        if not locator.strip() or not evidence_type.strip() or not subject_key.strip():
            raise ValueError("Evidence requires a type, locator and assertion.")
        try:
            kind, assertion = json.loads(subject_key)
            if kind not in _RECORDS or _subject(kind, assertion) != subject_key:
                raise ValueError
            entity = _entity(kind, assertion)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Supply a review_subject for an active entity.") from error
        with self._transaction(write=True) as db:
            signature = _signature(db, *entity)
            return _store_evidence(
                db,
                source_id,
                evidence_type,
                locator,
                subject_key,
                signature,
                edition_scope,
                uri,
            )

    def propose_label(
        self,
        entity_kind: EntityKind,
        entity_id: str,
        language: str,
        label_text: str,
        label_kind: str,
        source_id: str,
        *,
        contributor: str | None = None,
    ) -> str:
        normalized_key = search_key(label_text)
        if not normalized_key or not language.strip():
            raise ValueError("A label requires a language and text.")
        return self._propose(
            "label",
            dict(
                entity_kind=entity_kind,
                entity_id=entity_id,
                language=language,
                label_text=label_text,
                label_kind=label_kind,
                source_id=source_id,
                contributor=contributor,
                normalized_key=normalized_key,
                created_at=_now(),
            ),
        )

    def propose_metadata(
        self,
        work_id: str,
        field_name: str,
        value_text: str,
        source_id: str,
        *,
        edition_scope: str | None = None,
        conflict: bool = False,
        confidence_tier: str | None = None,
        evidence_id: str | None = None,
        value_language: str | None = None,
        value_precision: str | None = None,
    ) -> str:
        if not value_text.strip() or (
            field_name == "work_start_year"
            and (
                len(value_text) != 4
                or not value_text.isascii()
                or not value_text.isdecimal()
                or value_text == "0000"
            )
        ):
            raise ValueError("Supply a value or a four-digit work start year.")
        return self._propose(
            "metadata",
            dict(
                work_id=work_id,
                field_name=field_name,
                value_text=value_text,
                value_language=value_language,
                value_precision=value_precision,
                source_id=source_id,
                edition_scope=edition_scope,
                confidence_tier=confidence_tier,
                conflict=int(conflict),
                observed_at=_now(),
                evidence_id=evidence_id,
            ),
        )

    def propose_identifier(
        self,
        work_id: str,
        namespace: str,
        external_id: str,
        source_id: str,
        *,
        candidate_method: str,
        edition_scope: str | None = None,
        conflict: bool = False,
        confidence: float | None = None,
        confidence_tier: str | None = None,
        external_url: str | None = None,
        evidence_id: str | None = None,
        observation_locator: str | None = None,
    ) -> str:
        if not all(
            value.strip() for value in (namespace, external_id, candidate_method)
        ):
            raise ValueError(
                "An identifier requires a namespace, ID and candidate method."
            )
        if observation_locator is not None and (
            not observation_locator.strip() or evidence_id
        ):
            raise ValueError(
                "Supply one evidence reference or one nonempty observation locator."
            )
        if confidence is not None and not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1.")
        return self._propose(
            "identifier",
            dict(
                work_id=work_id,
                namespace=namespace,
                external_id=external_id,
                source_id=source_id,
                candidate_method=candidate_method,
                edition_scope=edition_scope,
                conflict=int(conflict),
                confidence=confidence,
                confidence_tier=confidence_tier,
                external_url=external_url,
                created_at=_now(),
                evidence_id=evidence_id,
            ),
            observation_locator=observation_locator,
        )

    def _propose(
        self, kind: RecordKind, row: dict, *, observation_locator: str | None = None
    ) -> str:
        table, pk, status, proposed, _ = _RECORDS[kind]
        record_id = str(uuid4())
        with self._transaction(write=True) as db:
            signature = _signature(db, *_entity(kind, row))
            _record_rights(db, kind, row)
            if observation_locator is not None:
                row["evidence_id"] = _store_evidence(
                    db,
                    row["source_id"],
                    "candidate_reference",
                    observation_locator,
                    _subject(kind, row),
                    signature,
                    row["edition_scope"],
                )
            if proof := row.get("evidence_id"):
                _evidence_for(db, kind, row, proof)
            _insert(db, table, {**row, pk: record_id, status: proposed})
        return record_id

    def review(
        self,
        kind: RecordKind,
        record_id: str,
        decision: str,
        reviewer: str,
        *,
        evidence_ids: tuple[str, ...] = (),
    ) -> None:
        table, pk, status, proposed, approved = _RECORDS[kind]
        if decision not in (approved, "rejected") or not reviewer.strip():
            raise ValueError("Supply a valid review decision and reviewer.")
        proofs = tuple(sorted(set(evidence_ids)))
        with self._transaction(write=True) as db:
            row = _get(db, table, pk, record_id)
            if row[status] != proposed:
                raise ValueError("Only pending records can be reviewed.")
            signature = _signature(db, *_entity(kind, row))
            _record_rights(db, kind, row)
            if source_proof := row["evidence_id"]:
                _evidence_for(db, kind, row, source_proof)
            if decision == approved:
                _validate_proofs(db, kind, row, proofs)
                if not self._valid_edition(db, kind, row, proofs):
                    raise ValueError("Review conflicts with the verified work edition.")
            elif proofs:
                _validate_proofs(db, kind, row, proofs)
            db.execute(
                "DELETE FROM review_evidence WHERE record_kind = ? AND record_id = ?",
                (kind, record_id),
            )
            db.executemany(
                "INSERT INTO review_evidence VALUES (?, ?, ?)",
                ((kind, record_id, evidence) for evidence in proofs),
            )
            db.execute(
                f"UPDATE {table} SET {status} = ?, "
                f"reviewed_at = ?, reviewed_by = ?, subject_signature = ? WHERE {pk} = ?",
                (
                    decision,
                    _now(),
                    reviewer,
                    signature,
                    record_id,
                ),
            )
            if kind == "identifier":
                _rebuild_identifiers(db)

    def withdraw_review(self, kind: RecordKind, record_id: str, reviewer: str) -> None:
        """Reject a previous approval while retaining its supporting evidence."""
        table, pk, status, _, approved = _RECORDS[kind]
        if not reviewer.strip():
            raise ValueError("Supply the reviewer withdrawing the approval.")
        with self._transaction(write=True) as db:
            row = _get(db, table, pk, record_id)
            if row[status] != approved:
                raise ValueError("Only approved reviews can be withdrawn.")
            db.execute(
                f"UPDATE {table} SET {status} = 'rejected', reviewed_at = ?, "
                f"reviewed_by = ? WHERE {pk} = ?",
                (_now(), reviewer, record_id),
            )
            if kind == "identifier":
                _rebuild_identifiers(db)

    def _visible(self, db: sqlite3.Connection, kind: RecordKind, row: dict) -> bool:
        _, pk, status, _, approved = _RECORDS[kind]
        if row[status] != approved:
            return False
        try:
            if _signature(db, *_entity(kind, row)) != row["subject_signature"]:
                return False
            _record_rights(db, kind, row)
            if source_proof := row["evidence_id"]:
                _evidence_for(db, kind, row, source_proof)
            proofs = _proofs(db, kind, row[pk])
            _validate_proofs(db, kind, row, proofs)
            if not self._valid_edition(db, kind, row, proofs):
                return False
        except (KeyError, ValueError):
            return False
        return True

    def _valid_edition(
        self,
        db: sqlite3.Connection,
        kind: RecordKind,
        row: dict,
        proofs: tuple[str, ...],
    ) -> bool:
        if kind == "metadata" and row["field_name"] == "edition_kind":
            return True
        if kind == "label":
            if row["label_kind"] != "display" or row["entity_kind"] == "trope":
                return True
            work_id = (
                _get(db, "character", "character_id", row["entity_id"])["work_id"]
                if row["entity_kind"] == "character"
                else row["entity_id"]
            )
            scopes = {
                _get(db, "evidence", "evidence_id", proof)["edition_scope"]
                for proof in proofs
            }
        else:
            work_id = row["work_id"]
            scopes = {row["edition_scope"]}
        if len(scopes) != 1:
            return False
        members = db.execute(
            """
            SELECT metadata_id FROM work_metadata WHERE work_id = ? AND field_name = 'edition_kind'
            AND verification_status = 'verified' AND conflict = 0
        """,
            (work_id,),
        )
        known = {
            (edition["value_text"], edition["edition_scope"])
            for (record_id,) in members
            if self._visible(
                db,
                "metadata",
                edition := _get(db, "work_metadata", "metadata_id", record_id),
            )
        }
        return not known or (
            len(known) == 1 and {scope for _, scope in known} == scopes
        )

    def review_records(self, kind: RecordKind, entity_id: str) -> tuple[dict, ...]:
        """List source-authorized assertions and citations for a reviewer."""
        table, pk, _, _, _ = _RECORDS[kind]
        entity_column = "entity_id" if kind == "label" else "work_id"
        with self._transaction() as db:
            rows = db.execute(
                f"SELECT {pk} FROM {table} WHERE {entity_column} = ? ORDER BY {pk}",
                (entity_id,),
            )
            records = []
            for (record_id,) in rows:
                row = _get(db, table, pk, record_id)
                proofs = _proofs(db, kind, record_id)
                try:
                    _signature(db, *_entity(kind, row))
                    _record_rights(db, kind, row)
                    for evidence_id in {*proofs, row["evidence_id"]} - {None}:
                        proof = _get(db, "evidence", "evidence_id", evidence_id)
                        _rights(db, proof["source_id"], "evidence")
                except (KeyError, DataLoadError):
                    continue
                records.append({**row, "evidence_ids": proofs})
            return tuple(records)

    def evidence(self, evidence_id: str) -> dict:
        with self._transaction() as db:
            row = _get(db, "evidence", "evidence_id", evidence_id)
            _rights(db, row["source_id"], "evidence")
            return row

    def reviewed_labels(
        self, entity_kind: EntityKind, entity_id: str
    ) -> tuple[dict, ...]:
        with self._transaction() as db:
            return self._labels(db, entity_kind, entity_id)

    def character_alias(self, character_id: str) -> tuple[dict, ...]:
        return tuple(
            row
            for row in self.reviewed_labels("character", character_id)
            if row["label_kind"] == "alias"
        )

    def _labels(
        self, db: sqlite3.Connection, kind: str, entity_id: str
    ) -> tuple[dict, ...]:
        rows = db.execute(
            "SELECT * FROM localized_label WHERE entity_kind = ? AND entity_id = ? "
            "AND review_status = 'reviewed' ORDER BY language,label_id",
            (kind, entity_id),
        )
        columns = tuple(item[0] for item in rows.description)
        return tuple(
            {**row, "evidence_ids": _proofs(db, "label", row["label_id"])}
            for values in rows
            if self._visible(
                db, "label", row := dict(zip(columns, values, strict=True))
            )
        )

    def verified_metadata(self, work_id: str) -> tuple[dict, ...]:
        with self._transaction() as db:
            rows = db.execute(
                "SELECT metadata_id FROM work_metadata WHERE work_id = ? AND conflict = 0 "
                "AND verification_status = 'verified' ORDER BY field_name,metadata_id",
                (work_id,),
            )
            verified = [
                {**row, "evidence_ids": _proofs(db, "metadata", record_id)}
                for (record_id,) in rows
                if self._visible(
                    db,
                    "metadata",
                    row := _get(db, "work_metadata", "metadata_id", record_id),
                )
            ]
            return tuple(
                row
                for row in verified
                if not any(
                    other["field_name"] == row["field_name"]
                    and (other["value_text"], other["edition_scope"])
                    != (row["value_text"], row["edition_scope"])
                    for other in verified
                )
            )

    def verified_start_year(self, work_id: str) -> int | None:
        """Default chronology input for a work's verified, undisputed edition."""
        years = {
            int(row["value_text"])
            for row in self.verified_metadata(work_id)
            if row["field_name"] == "work_start_year"
        }
        return next(iter(years)) if years else None

    def verified_identifiers(self, work_id: str) -> tuple[dict, ...]:
        with self._transaction() as db:
            result = []
            for (identifier_id,) in db.execute(
                "SELECT identifier_id FROM work_identifier WHERE work_id = ? ORDER BY namespace,external_id",
                (work_id,),
            ):
                row = _get(db, "work_identifier", "identifier_id", identifier_id)
                supporting = db.execute(
                    """
                    SELECT candidate_id FROM work_identifier_candidate
                    WHERE work_id = ? AND namespace = ? AND external_id = ? AND conflict = 0
                      AND verification_status = 'accepted' ORDER BY candidate_id
                """,
                    (work_id, row["namespace"], row["external_id"]),
                )
                proofs = set()
                for (candidate_id,) in supporting:
                    candidate = _get(
                        db, "work_identifier_candidate", "candidate_id", candidate_id
                    )
                    if self._visible(db, "identifier", candidate):
                        proofs.update(_proofs(db, "identifier", candidate_id))
                primary = _get(
                    db, "work_identifier_candidate", "candidate_id", identifier_id
                )
                if self._visible(db, "identifier", primary):
                    result.append({**row, "evidence_ids": tuple(sorted(proofs))})
            return tuple(result)

    def search(
        self, kind: EntityKind, query: str, *, offset: int = 0, limit: int = 25
    ) -> tuple[NameMatch, ...]:
        return self.search_page(kind, query, offset=offset, limit=limit).items

    def search_page(
        self, kind: EntityKind, query: str, *, offset: int = 0, limit: int = 25
    ) -> NamePage:
        if kind not in _ORIGINAL or offset < 0 or not 1 <= limit <= 100:
            raise ValueError("Supply a valid entity kind and page.")
        page = []
        total = 0
        for match in self._iter_name_matches(kind, query):
            if offset <= total < offset + limit:
                page.append(match)
            total += 1
        return NamePage(tuple(page), total)

    def name_matches(self, kind: EntityKind, query: str) -> tuple[NameMatch, ...]:
        """Resolve all reviewed matches in one authorized read for ranked UI search."""
        return tuple(self._iter_name_matches(kind, query))

    def reviewed_name_matches(
        self, kinds: tuple[EntityKind, ...], query: str
    ) -> dict[EntityKind, tuple[NameMatch, ...]]:
        """Return alias-only matches for several lists in one authorized read."""
        with self._transaction() as db:
            return {
                kind: tuple(self._read_name_matches(db, kind, query, aliases_only=True))
                for kind in kinds
            }

    def _iter_name_matches(self, kind: EntityKind, query: str):
        with self._transaction() as db:
            yield from self._read_name_matches(db, kind, query)

    def _read_name_matches(self, db, kind, query, *, aliases_only=False):
        if kind not in _ORIGINAL:
            raise ValueError("Supply a valid entity kind.")
        key = search_key(query)
        original_column = _ORIGINAL[kind]
        search_column = "title_search_key" if kind == "work" else "name_search_key"
        alias_filter = f"""
            {kind}_id IN (
                SELECT entity_id FROM localized_label
                WHERE entity_kind = ? AND review_status = 'reviewed'
                AND instr(normalized_key, ?) > 0
            )
        """
        # Original-name matches take priority even when an alias also matches.
        predicate = (
            f"NOT (instr({search_column}, ?) > 0) AND {alias_filter}"
            if aliases_only
            else f"instr({search_column}, ?) > 0 OR {alias_filter}"
        )
        rows = db.execute(
            f"""
            SELECT {kind}_id, {original_column}, source_id, {search_column}
            FROM {kind} WHERE record_status = 'active' AND ({predicate})
            ORDER BY {kind}_id
            """,
            (key, kind, key),
        )
        for entity_id, original, source, normalized in rows:
            if key in normalized:
                match = NameMatch(kind, entity_id, original, original, source)
            else:
                match = next(
                    (
                        NameMatch(
                            kind,
                            entity_id,
                            original,
                            row["label_text"],
                            row["source_id"],
                            row["label_id"],
                            row["language"],
                            row["evidence_ids"],
                        )
                        for row in self._labels(db, kind, entity_id)
                        if key in row["normalized_key"]
                    ),
                    None,
                )
            if match is not None:
                yield match

    def digests(self) -> tuple[str, str]:
        """Return deterministic (metadata, current metadata rights) SHA-256 digests."""
        with self._transaction() as db:
            return metadata_digests(db)


def metadata_digests(db: sqlite3.Connection) -> tuple[str, str]:
    metadata = [
        (
            table,
            db.execute(
                f"SELECT * FROM {table} ORDER BY 1,2{',3' if table == 'review_evidence' else ''}"
            ).fetchall(),
        )
        for table in METADATA_TABLES
        if table != "metadata_source"
    ]
    rights = []
    for source, stored in db.execute("SELECT * FROM metadata_source ORDER BY 1"):
        current = current_metadata_manifest(source)
        rights.append((source, json.loads(stored), current))
    return tuple(
        sha256(_json(value).encode()).hexdigest() for value in (metadata, rights)
    )
