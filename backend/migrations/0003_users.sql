-- Migration 0003: users for authentication / role-based access control.
CREATE TABLE users (
  id BIGSERIAL PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin', 'user')), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
