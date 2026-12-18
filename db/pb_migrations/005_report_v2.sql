-- 005_report_v2.sql
-- Report v2 ("Ultimate Guide to Profile Building"): content blocks, curated resources,
-- structured report sections, RAG chunks, and per-point chat threads/messages.

BEGIN;

-- 1. Static framework & admin-editable content blocks (Class S)
CREATE TABLE pb_content_blocks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    key text NOT NULL,
    version integer NOT NULL DEFAULT 1,
    locale text NOT NULL DEFAULT 'en',
    title text NOT NULL DEFAULT '',
    body text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    editable_by_admin boolean NOT NULL DEFAULT true,
    is_active boolean NOT NULL DEFAULT true,
    updated_by uuid REFERENCES pb_users(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (key, version, locale)
);

CREATE INDEX pb_idx_content_blocks_key_active ON pb_content_blocks (key, is_active);

-- 2. Curated seed registry for verified opportunities (Class V candidates)
CREATE TABLE pb_curated_resources (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    section_kind text NOT NULL,
    name text NOT NULL,
    url text NOT NULL DEFAULT '',
    provider_or_organizer text NOT NULL DEFAULT '',
    field_tags text[] NOT NULL DEFAULT '{}',
    grade_bands text[] NOT NULL DEFAULT '{}',
    country_tags text[] NOT NULL DEFAULT '{}',
    notes text NOT NULL DEFAULT '',
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX pb_idx_curated_resources_kind_name
    ON pb_curated_resources (section_kind, lower(name));

CREATE INDEX pb_idx_curated_resources_kind_active
    ON pb_curated_resources (section_kind, is_active);

-- 3. Per-section storage for Report v2 (supports streaming, resume, counsellor edits)
CREATE TABLE pb_report_sections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id uuid NOT NULL REFERENCES pb_reports(id) ON DELETE CASCADE,
    section_id text NOT NULL,
    section_class text NOT NULL CHECK (section_class IN ('S', 'P', 'V', 'T')),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    quality_score jsonb NOT NULL DEFAULT '{}'::jsonb,
    edited_by_counsellor boolean NOT NULL DEFAULT false,
    hidden boolean NOT NULL DEFAULT false,
    sort_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (report_id, section_id)
);

CREATE INDEX pb_idx_report_sections_report_section
    ON pb_report_sections (report_id, section_id);

-- 4. RAG chunks for per-point Ask AI
CREATE TABLE pb_report_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id uuid NOT NULL REFERENCES pb_reports(id) ON DELETE CASCADE,
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    section_id text NOT NULL,
    item_id text NOT NULL DEFAULT '',
    chunk_text text NOT NULL,
    source_url text NOT NULL DEFAULT '',
    verified_on text NOT NULL DEFAULT '',
    is_verified_fact boolean NOT NULL DEFAULT false,
    embedding vector(1536),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX pb_idx_report_chunks_scope
    ON pb_report_chunks (report_id, section_id, item_id);

CREATE INDEX pb_idx_report_chunks_embedding
    ON pb_report_chunks USING hnsw (embedding vector_cosine_ops);

-- 5. Per-point Ask AI chat threads and messages
CREATE TABLE pb_chat_threads (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id uuid NOT NULL REFERENCES pb_reports(id) ON DELETE CASCADE,
    student_id uuid NOT NULL REFERENCES pb_users(id) ON DELETE CASCADE,
    section_id text NOT NULL,
    item_id text NOT NULL DEFAULT '',
    point_title text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX pb_idx_chat_threads_report_student
    ON pb_chat_threads (report_id, student_id, section_id);

CREATE TABLE pb_chat_messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    thread_id uuid NOT NULL REFERENCES pb_chat_threads(id) ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL,
    sources jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX pb_idx_chat_messages_thread_created
    ON pb_chat_messages (thread_id, created_at);

-- 6. Extend existing tables non-destructively
ALTER TABLE pb_opportunities
    ADD COLUMN section_kind text NOT NULL DEFAULT '',
    ADD COLUMN field_tags text[] NOT NULL DEFAULT '{}';

ALTER TABLE pb_report_jobs
    ADD COLUMN section_statuses jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN cost_counters jsonb NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE pb_reports
    ADD COLUMN schema_version integer NOT NULL DEFAULT 1;

ALTER TABLE pb_users
    ADD COLUMN ngo_certificate_enabled boolean NOT NULL DEFAULT true;

-- 7. Explicit Privileges
REVOKE ALL ON pb_content_blocks, pb_curated_resources, pb_report_sections, pb_report_chunks, pb_chat_threads, pb_chat_messages FROM PUBLIC, anon;
GRANT SELECT ON pb_content_blocks, pb_curated_resources, pb_report_sections, pb_report_chunks, pb_chat_threads, pb_chat_messages TO authenticated;
GRANT ALL ON pb_content_blocks, pb_curated_resources, pb_report_sections, pb_report_chunks, pb_chat_threads, pb_chat_messages TO service_role;

-- 8. Enable RLS
ALTER TABLE pb_content_blocks ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_curated_resources ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_report_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_report_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_chat_threads ENABLE ROW LEVEL SECURITY;
ALTER TABLE pb_chat_messages ENABLE ROW LEVEL SECURITY;

-- 9. RLS Policies
CREATE POLICY pb_content_blocks_select_active ON pb_content_blocks
    FOR SELECT TO authenticated
    USING (pb_has_pb_user() AND is_active = true);

CREATE POLICY pb_curated_resources_select_active ON pb_curated_resources
    FOR SELECT TO authenticated
    USING (pb_has_pb_user() AND is_active = true);

CREATE POLICY pb_report_sections_select_student ON pb_report_sections
    FOR SELECT TO authenticated
    USING (
        hidden = false
        AND EXISTS (
            SELECT 1 FROM pb_reports r
            WHERE r.id = pb_report_sections.report_id
              AND r.student_id = auth.uid()
              AND pb_has_pb_user()
              AND pb_is_student_consent_verified(r.student_id)
              AND (
                  r.status = 'published'
                  OR NOT r.requires_review
                  OR NOT pb_is_counsellor_managed_student(r.student_id)
              )
        )
    );

CREATE POLICY pb_report_sections_select_counsellor ON pb_report_sections
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM pb_reports r
            WHERE r.id = pb_report_sections.report_id
              AND pb_is_assigned_counsellor(r.student_id)
              AND pb_is_student_consent_verified(r.student_id)
        )
    );

CREATE POLICY pb_report_chunks_select_student ON pb_report_chunks
    FOR SELECT TO authenticated
    USING (
        student_id = auth.uid()
        AND pb_has_pb_user()
        AND pb_is_student_consent_verified(student_id)
        AND EXISTS (
            SELECT 1 FROM pb_reports r
            WHERE r.id = pb_report_chunks.report_id
              AND (
                  r.status = 'published'
                  OR NOT r.requires_review
                  OR NOT pb_is_counsellor_managed_student(r.student_id)
              )
        )
    );

CREATE POLICY pb_report_chunks_select_counsellor ON pb_report_chunks
    FOR SELECT TO authenticated
    USING (
        pb_is_assigned_counsellor(student_id)
        AND pb_is_student_consent_verified(student_id)
    );

CREATE POLICY pb_chat_threads_select_student ON pb_chat_threads
    FOR SELECT TO authenticated
    USING (
        student_id = auth.uid()
        AND pb_has_pb_user()
        AND pb_is_student_consent_verified(student_id)
    );

CREATE POLICY pb_chat_threads_select_counsellor ON pb_chat_threads
    FOR SELECT TO authenticated
    USING (
        pb_is_assigned_counsellor(student_id)
        AND pb_is_student_consent_verified(student_id)
    );

CREATE POLICY pb_chat_messages_select_student ON pb_chat_messages
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM pb_chat_threads t
            WHERE t.id = pb_chat_messages.thread_id
              AND t.student_id = auth.uid()
              AND pb_has_pb_user()
              AND pb_is_student_consent_verified(t.student_id)
        )
    );

CREATE POLICY pb_chat_messages_select_counsellor ON pb_chat_messages
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM pb_chat_threads t
            WHERE t.id = pb_chat_messages.thread_id
              AND pb_is_assigned_counsellor(t.student_id)
              AND pb_is_student_consent_verified(t.student_id)
        )
    );

COMMIT;
