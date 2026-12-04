METADATA_TABLES = (
    "metadata_source",
    "evidence",
    "localized_label",
    "work_metadata",
    "work_identifier_candidate",
    "work_identifier",
    "review_evidence",
)

MIGRATION = (
    """CREATE TABLE metadata_source (
        source_id TEXT PRIMARY KEY REFERENCES source_record NOT NULL,
        grant_json TEXT NOT NULL
    )""",
    """CREATE TABLE evidence (
        evidence_id TEXT PRIMARY KEY NOT NULL,
        source_id TEXT NOT NULL REFERENCES metadata_source,
        evidence_type TEXT NOT NULL,
        uri TEXT,
        locator TEXT NOT NULL,
        quoted_text TEXT,
        accessed_at TEXT,
        verified_by TEXT,
        notes TEXT,
        edition_scope TEXT,
        subject_key TEXT NOT NULL,
        subject_signature TEXT NOT NULL,
        UNIQUE(source_id, evidence_type, locator, subject_key, subject_signature)
    )""",
    """CREATE TABLE localized_label (
        label_id TEXT PRIMARY KEY NOT NULL,
        entity_kind TEXT NOT NULL CHECK(entity_kind IN ('character','work','trope')),
        entity_id TEXT NOT NULL,
        language TEXT NOT NULL,
        label_text TEXT NOT NULL,
        normalized_key TEXT NOT NULL,
        label_kind TEXT NOT NULL CHECK(label_kind IN
            ('translation','transliteration','alias','display')),
        review_status TEXT NOT NULL CHECK(review_status IN ('proposed','reviewed','rejected')),
        contributor TEXT,
        source_id TEXT NOT NULL REFERENCES metadata_source,
        evidence_id TEXT REFERENCES evidence,
        reviewed_at TEXT,
        reviewed_by TEXT,
        created_at TEXT NOT NULL,
        subject_signature TEXT,
        UNIQUE(entity_kind,entity_id,language,label_text,label_kind,source_id)
    )""",
    """CREATE TABLE work_metadata (
        metadata_id TEXT PRIMARY KEY NOT NULL,
        work_id TEXT NOT NULL REFERENCES work,
        field_name TEXT NOT NULL CHECK(field_name IN ('work_start_year','edition_kind')),
        value_text TEXT NOT NULL,
        value_language TEXT,
        value_precision TEXT,
        edition_scope TEXT,
        confidence_tier TEXT,
        conflict INTEGER NOT NULL DEFAULT 0 CHECK(conflict IN (0,1)),
        reviewed_at TEXT,
        reviewed_by TEXT,
        verification_status TEXT NOT NULL CHECK(verification_status IN
            ('candidate','verified','rejected')),
        source_id TEXT NOT NULL REFERENCES metadata_source,
        evidence_id TEXT REFERENCES evidence,
        observed_at TEXT NOT NULL,
        subject_signature TEXT,
        UNIQUE(work_id,field_name,value_text,source_id,evidence_id)
    )""",
    """CREATE TABLE work_identifier_candidate (
        candidate_id TEXT PRIMARY KEY NOT NULL,
        work_id TEXT NOT NULL REFERENCES work,
        namespace TEXT NOT NULL,
        external_id TEXT NOT NULL,
        external_url TEXT,
        candidate_method TEXT NOT NULL,
        confidence REAL CHECK(confidence BETWEEN 0 AND 1),
        confidence_tier TEXT,
        edition_scope TEXT,
        conflict INTEGER NOT NULL DEFAULT 0 CHECK(conflict IN (0,1)),
        reviewed_at TEXT,
        reviewed_by TEXT,
        verification_status TEXT NOT NULL CHECK(verification_status IN
            ('proposed','accepted','rejected')),
        source_id TEXT NOT NULL REFERENCES metadata_source,
        evidence_id TEXT REFERENCES evidence,
        created_at TEXT NOT NULL,
        subject_signature TEXT,
        UNIQUE(namespace,external_id,work_id,source_id,candidate_method)
    )""",
    """CREATE TABLE work_identifier (
        identifier_id TEXT PRIMARY KEY NOT NULL,
        work_id TEXT NOT NULL REFERENCES work,
        namespace TEXT NOT NULL,
        external_id TEXT NOT NULL,
        external_url TEXT,
        verification_status TEXT NOT NULL CHECK(verification_status = 'verified'),
        source_id TEXT NOT NULL REFERENCES metadata_source,
        evidence_id TEXT NOT NULL REFERENCES evidence,
        verified_at TEXT NOT NULL,
        verified_by TEXT NOT NULL,
        UNIQUE(work_id,namespace,external_id)
    )""",
    """CREATE TABLE review_evidence (
        record_kind TEXT NOT NULL CHECK(record_kind IN ('label','metadata','identifier')),
        record_id TEXT NOT NULL,
        evidence_id TEXT NOT NULL REFERENCES evidence,
        PRIMARY KEY(record_kind,record_id,evidence_id)
    )""",
    """CREATE INDEX localized_label_lookup
       ON localized_label(entity_kind, entity_id, review_status, normalized_key)""",
    """CREATE UNIQUE INDEX work_metadata_observation
       ON work_metadata(work_id,field_name,value_text,source_id,coalesce(evidence_id,''))""",
    """CREATE INDEX candidate_external ON work_identifier_candidate(namespace,external_id)""",
    """CREATE VIEW character_alias AS
        SELECT l.* FROM localized_label l JOIN character c ON c.character_id = l.entity_id
        WHERE l.entity_kind = 'character' AND l.label_kind = 'alias'
          AND l.review_status = 'reviewed' AND c.record_status = 'active'""",
)
