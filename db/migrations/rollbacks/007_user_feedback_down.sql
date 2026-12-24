-- Rollback for Migration 007: drop user_feedback table and indexes
DROP INDEX IF EXISTS idx_user_feedback_rating;
DROP INDEX IF EXISTS idx_user_feedback_created_at;
DROP INDEX IF EXISTS idx_user_feedback_response_id;
DROP TABLE IF EXISTS user_feedback;
