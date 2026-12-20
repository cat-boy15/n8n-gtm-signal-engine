-- PostgreSQL 16 idempotent schema for n8n-gtm-signal-engine
-- Deduplicates signals by signal_url and stores verified HTML funnel evidence separately from LLM output.

CREATE TABLE IF NOT EXISTS gtm_leads (
    id BIGSERIAL PRIMARY KEY,
    company_name TEXT NOT NULL,
    website_url TEXT,
    signal_source TEXT NOT NULL,                 -- e.g. 'rss_remoteok', 'rss_wwr', 'rss_n8n_jobs', 'tg_manual_drop'
    signal_url TEXT UNIQUE NOT NULL,             -- deduplication key
    signal_summary TEXT,
    contact_name TEXT,
    contact_role TEXT,
    contact_url TEXT,
    icp_score INTEGER CHECK (icp_score >= 0 AND icp_score <= 100),
    verified_evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    pitch_dm TEXT,
    pitch_email TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'approved', 'sent', 'replied', 'call_booked', 'skipped')
    ),
    skip_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_gtm_leads_status ON gtm_leads (status);
CREATE INDEX IF NOT EXISTS idx_gtm_leads_score ON gtm_leads (icp_score DESC);
CREATE INDEX IF NOT EXISTS idx_gtm_leads_created_at ON gtm_leads (created_at DESC);
