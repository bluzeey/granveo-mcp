"""Add FTS GIN index and pgvector HNSW index for hybrid retrieval.

Per architecture section 8.1: Run lexical/exact search, semantic vector search
in parallel. Per ADR-003: Start with PostgreSQL FTS + pgvector.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("granveo_core", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=[
                # GIN index for full-text search on chunk text
                "CREATE INDEX IF NOT EXISTS chunks_text_fts_idx "
                "ON chunks USING GIN (to_tsvector('english', text))",
                # HNSW index for vector similarity search on embeddings
                "CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx "
                "ON chunks USING hnsw (embedding vector_cosine_ops)",
            ],
            reverse_sql=[
                "DROP INDEX IF EXISTS chunks_text_fts_idx",
                "DROP INDEX IF EXISTS chunks_embedding_hnsw_idx",
            ],
        ),
    ]
