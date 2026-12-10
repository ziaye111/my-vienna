"""Shared JSON parameter binding for the PostgreSQL CLI adapter."""
P = "WITH p AS (SELECT convert_from(decode(:'payload','base64'),'UTF8')::json AS j) "
