CREATE TABLE IF NOT EXISTS companies (
    id BIGSERIAL PRIMARY KEY,
    company_name TEXT,
    rc_number TEXT,
    normalized_rc_number TEXT,
    legal_form TEXT,
    nif TEXT,
    nis TEXT,
    wilaya TEXT,
    address TEXT,
    activities JSONB DEFAULT '[]'::jsonb,
    registration_date DATE,
    company_status TEXT,
    source TEXT NOT NULL DEFAULT 'CNRC',
    source_url TEXT,
    scraped_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS companies_normalized_rc_unique
ON companies (normalized_rc_number)
WHERE normalized_rc_number IS NOT NULL;
