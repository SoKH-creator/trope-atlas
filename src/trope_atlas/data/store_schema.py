from .metadata_schema import MIGRATION

SCHEMA_VERSION = 2

# Statements execute individually inside the caller's explicit transaction.
MIGRATIONS = {
    1: (
        """CREATE TABLE source_record (
            source_id TEXT PRIMARY KEY NOT NULL,
            name TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            source_url TEXT,
            publisher TEXT,
            accessed_at TEXT,
            license_spdx TEXT,
            permission_status TEXT NOT NULL CHECK (permission_status IN
                ('synthetic','verified','restricted','unknown','pending','prohibited')),
            permission_evidence_uri TEXT,
            permission_scope_json TEXT NOT NULL,
            processing_policy TEXT NOT NULL,
            attribution_text TEXT,
            notes TEXT,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE source_file (
            source_file_id TEXT PRIMARY KEY NOT NULL,
            source_id TEXT NOT NULL REFERENCES source_record,
            relative_path TEXT NOT NULL,
            media TEXT NOT NULL CHECK(media IN ('animated','live','unknown')),
            sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
            size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
            source_revision TEXT,
            schema_version TEXT NOT NULL,
            acquired_at TEXT,
            UNIQUE(source_id, relative_path, sha256)
        )""",
        """CREATE TABLE ingest_run (
            ingest_id TEXT PRIMARY KEY NOT NULL,
            source_id TEXT NOT NULL REFERENCES source_record,
            transform_version TEXT NOT NULL,
            input_manifest_sha256 TEXT NOT NULL,
            started_at TEXT NOT NULL,
            completed_at TEXT,
            status TEXT NOT NULL CHECK(status IN ('pending','success','failed','blocked')),
            rows_read INTEGER NOT NULL,
            rows_accepted INTEGER NOT NULL,
            duplicate_mappings INTEGER NOT NULL,
            rejected_rows INTEGER NOT NULL,
            error_code TEXT,
            report_json TEXT NOT NULL,
            UNIQUE(source_id, ingest_id)
        )""",
        """CREATE TABLE active_snapshot (
            source_id TEXT PRIMARY KEY NOT NULL,
            ingest_id TEXT NOT NULL,
            FOREIGN KEY(source_id, ingest_id) REFERENCES ingest_run(source_id, ingest_id)
        )""",
        """CREATE TABLE ingest_file (
            ingest_id TEXT NOT NULL REFERENCES ingest_run,
            source_file_id TEXT NOT NULL REFERENCES source_file,
            media TEXT NOT NULL CHECK(media IN ('animated','live','unknown')),
            raw_rows INTEGER NOT NULL,
            duplicate_rows INTEGER NOT NULL,
            grant_json TEXT NOT NULL,
            source_revision TEXT,
            PRIMARY KEY(ingest_id, source_file_id)
        )""",
        """CREATE TABLE work (
            work_id TEXT PRIMARY KEY NOT NULL,
            source_id TEXT NOT NULL REFERENCES source_record,
            source_work_title TEXT NOT NULL,
            title_search_key TEXT NOT NULL,
            medium TEXT NOT NULL CHECK(medium IN ('animated','live','unknown')),
            record_status TEXT NOT NULL CHECK(record_status IN ('active','superseded','ambiguous')),
            created_ingest_id TEXT NOT NULL REFERENCES ingest_run,
            UNIQUE(source_id, medium, source_work_title)
        )""",
        """CREATE TABLE character (
            character_id TEXT PRIMARY KEY NOT NULL,
            legacy_char_id TEXT,
            source_id TEXT NOT NULL REFERENCES source_record,
            source_char_id TEXT NOT NULL,
            source_revision TEXT,
            source_name TEXT NOT NULL,
            name_search_key TEXT NOT NULL,
            work_id TEXT NOT NULL REFERENCES work,
            medium TEXT NOT NULL CHECK(medium IN ('animated','live','unknown')),
            record_status TEXT NOT NULL CHECK(record_status IN
                ('active','superseded','retracted','ambiguous')),
            created_ingest_id TEXT NOT NULL REFERENCES ingest_run,
            UNIQUE(source_id, source_char_id)
        )""",
        """CREATE TABLE trope (
            trope_id TEXT PRIMARY KEY NOT NULL,
            source_id TEXT NOT NULL REFERENCES source_record,
            source_trope_name TEXT NOT NULL,
            name_search_key TEXT NOT NULL,
            source_revision TEXT,
            record_status TEXT NOT NULL CHECK(record_status IN
                ('active','superseded','retracted','ambiguous')),
            created_ingest_id TEXT NOT NULL REFERENCES ingest_run,
            UNIQUE(source_id, source_trope_name)
        )""",
        """CREATE TABLE character_trope (
            character_id TEXT NOT NULL REFERENCES character ON DELETE CASCADE,
            trope_id TEXT NOT NULL REFERENCES trope,
            PRIMARY KEY(character_id, trope_id)
        )""",
        """CREATE TABLE mapping_evidence (
            character_id TEXT NOT NULL,
            trope_id TEXT NOT NULL,
            source_file_id TEXT NOT NULL REFERENCES source_file,
            first_seen_row INTEGER CHECK(first_seen_row > 1),
            PRIMARY KEY(character_id, trope_id, source_file_id),
            FOREIGN KEY(character_id, trope_id) REFERENCES character_trope ON DELETE CASCADE
        )""",
        """CREATE TABLE store_seal (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            digest TEXT NOT NULL
        )""",
        "CREATE INDEX character_work ON character(work_id)",
        "CREATE INDEX character_search ON character(name_search_key)",
        "CREATE INDEX work_search ON work(title_search_key)",
        "CREATE INDEX trope_search ON trope(name_search_key)",
        "CREATE INDEX trope_character ON character_trope(trope_id, character_id)",
        "CREATE INDEX evidence_file ON mapping_evidence(source_file_id)",
        "CREATE INDEX ingest_file_source ON ingest_file(source_file_id)",
    ),
    2: MIGRATION,
}
