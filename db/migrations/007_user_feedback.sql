-- Migration 007: User feedback table for continuous RAG quality evaluation
CREATE TABLE IF NOT EXISTS user_feedback (
    feedback_id BIGSERIAL PRIMARY KEY,
    response_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    rating VARCHAR(16) NOT NULL CHECK (rating IN ('positive', 'negative')),
    category VARCHAR(64) CHECK (
        category IS NULL OR category IN (
            'reponse_incorrecte',
            'reponse_incomplete',
            'sources_non_pertinentes',
            'reponse_hors_sujet',
            'autre'
        )
    ),
    comment VARCHAR(500),
    response_status VARCHAR(32),
    citation_count INT DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_feedback_response_user UNIQUE (response_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_user_feedback_response_id ON user_feedback (response_id);
CREATE INDEX IF NOT EXISTS idx_user_feedback_created_at ON user_feedback (created_at);
CREATE INDEX IF NOT EXISTS idx_user_feedback_rating ON user_feedback (rating);
