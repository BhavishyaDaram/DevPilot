-- Migration 0002: pgvector. The embedding column is vector(768): it matches Gemini embeddings requested with
-- output_dimensionality=768. Changing the dimension requires a NEW migration plus a full re-index.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE vector_collections (
  repository_id BIGINT PRIMARY KEY REFERENCES repositories(id) ON DELETE CASCADE,
  embedding_model TEXT NOT NULL, embedding_dimension INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE code_chunks (
  repository_id BIGINT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
  id TEXT NOT NULL, repository_name TEXT NOT NULL DEFAULT '', branch TEXT NOT NULL, file_path TEXT NOT NULL,
  programming_language TEXT NOT NULL DEFAULT '', chunk_type TEXT NOT NULL DEFAULT '',
  function_name TEXT NOT NULL DEFAULT '', class_name TEXT NOT NULL DEFAULT '',
  start_line INTEGER NOT NULL, end_line INTEGER NOT NULL, content_hash TEXT NOT NULL, content TEXT NOT NULL,
  embedding vector(768) NOT NULL, PRIMARY KEY (repository_id, id));
CREATE INDEX idx_code_chunks_file ON code_chunks (repository_id, branch, file_path);
CREATE INDEX idx_code_chunks_embedding ON code_chunks USING hnsw (embedding vector_cosine_ops);
