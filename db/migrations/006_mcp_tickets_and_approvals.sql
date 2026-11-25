-- Migration 006: Tickets and Approvals tables for MCP server and Human-in-the-Loop validation

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id VARCHAR(32) PRIMARY KEY,
    equipment_id VARCHAR(64) NOT NULL,
    title VARCHAR(256) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'open',
    severity VARCHAR(32) NULL,
    created_by VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    idempotency_key UUID UNIQUE,
    access_groups TEXT[] NOT NULL DEFAULT ARRAY['techniciens_stockage', 'responsables']
);

CREATE TABLE IF NOT EXISTS approvals (
    id SERIAL PRIMARY KEY,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    user_id VARCHAR(64) NOT NULL,
    equipment_id VARCHAR(64) NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    ticket_id VARCHAR(32) REFERENCES tickets(ticket_id)
);

CREATE INDEX IF NOT EXISTS idx_tickets_equipment ON tickets (equipment_id);
CREATE INDEX IF NOT EXISTS idx_tickets_idempotency ON tickets (idempotency_key);
CREATE INDEX IF NOT EXISTS idx_approvals_token_hash ON approvals (token_hash);

-- Seed initial maintenance history from SAN-MAN-001 Page 7 (exact text, no additions)
INSERT INTO tickets (ticket_id, equipment_id, title, description, status, created_by, created_at, access_groups)
VALUES
    (
        'INC-104',
        'SAN-LAB-2000',
        'Alerte AL-01 sur fabric A',
        'Perte temporaire de chemin HBA1 ; surveillance',
        'closed',
        'system_legacy',
        '2026-09-18 10:00:00+00',
        ARRAY['techniciens_stockage', 'responsables']
    ),
    (
        'INC-117',
        'SAN-LAB-2000',
        'Pre-alerte disque B03',
        'Pre-alerte ; examen du groupe de protection',
        'closed',
        'system_legacy',
        '2026-10-02 14:30:00+00',
        ARRAY['techniciens_stockage', 'responsables']
    ),
    (
        'INC-125',
        'SAN-LAB-2000',
        'Capacite volume VOL-DB',
        'Capacite a 88 % ; analyse de tendance',
        'closed',
        'system_legacy',
        '2026-10-20 09:15:00+00',
        ARRAY['techniciens_stockage', 'responsables']
    ),
    (
        'INC-130',
        'SAN-LAB-2000',
        'Evenement Controleur B',
        'Evenement non reproductible ; suivi',
        'closed',
        'system_legacy',
        '2026-10-25 16:45:00+00',
        ARRAY['techniciens_stockage', 'responsables']
    )
ON CONFLICT (ticket_id) DO NOTHING;
