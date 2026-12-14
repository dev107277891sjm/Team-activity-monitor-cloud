"""Add PostgreSQL BYTEA columns for screenshot originals and thumbnails.

The initial migration builds from current metadata for fresh installs. This
revision also upgrades databases that already applied the original S3 schema.
"""
from alembic import op
import sqlalchemy as sa


revision = "0002_screenshot_bytea"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns():
    return {column["name"]: column for column in sa.inspect(op.get_bind()).get_columns("screenshots")}


def upgrade():
    columns = _columns()
    if "image_data" not in columns:
        op.add_column("screenshots", sa.Column("image_data", sa.LargeBinary(), nullable=True))
    if "thumbnail_data" not in columns:
        op.add_column("screenshots", sa.Column("thumbnail_data", sa.LargeBinary(), nullable=True))
    if "content_type" not in columns:
        op.add_column(
            "screenshots",
            sa.Column("content_type", sa.String(length=80), nullable=False, server_default="image/webp"),
        )
    if "thumbnail_content_type" not in columns:
        op.add_column(
            "screenshots",
            sa.Column("thumbnail_content_type", sa.String(length=80), nullable=False, server_default="image/webp"),
        )
    columns = _columns()
    legacy_keys_to_alter = [
        key for key in ("original_key", "thumbnail_key")
        if key in columns and not columns[key]["nullable"]
    ]
    if legacy_keys_to_alter:
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table("screenshots") as batch:
                for legacy_key in legacy_keys_to_alter:
                    batch.alter_column(
                        legacy_key,
                        existing_type=sa.String(length=700),
                        nullable=True,
                    )
        else:
            for legacy_key in legacy_keys_to_alter:
                op.alter_column(
                    "screenshots",
                    legacy_key,
                    existing_type=sa.String(length=700),
                    nullable=True,
                )

    # Legacy S3 records have no local BYTEA payload. Keep their metadata but
    # hide them from the new gallery until an explicit export/import is done.
    if "original_key" in columns:
        op.execute(sa.text(
            "UPDATE screenshots SET status='legacy_external' "
            "WHERE image_data IS NULL AND original_key IS NOT NULL"
        ))
        op.execute(sa.text(
            "UPDATE screenshots SET content_type=CASE "
            "WHEN lower(original_key) LIKE '%.png' THEN 'image/png' ELSE 'image/webp' END "
            "WHERE original_key IS NOT NULL"
        ))
    if "thumbnail_key" in columns:
        op.execute(sa.text(
            "UPDATE screenshots SET thumbnail_content_type=CASE "
            "WHEN lower(thumbnail_key) LIKE '%.png' THEN 'image/png' ELSE 'image/webp' END "
            "WHERE thumbnail_key IS NOT NULL"
        ))


def downgrade():
    bind = op.get_bind()
    columns = _columns()
    if "image_data" in columns:
        exists = bind.execute(sa.text("SELECT 1 FROM screenshots WHERE image_data IS NOT NULL LIMIT 1")).first()
        if exists:
            raise RuntimeError("Refusing to drop stored screenshot originals during downgrade.")
    if "thumbnail_data" in columns:
        exists = bind.execute(sa.text("SELECT 1 FROM screenshots WHERE thumbnail_data IS NOT NULL LIMIT 1")).first()
        if exists:
            raise RuntimeError("Refusing to drop stored screenshot thumbnails during downgrade.")
    for column in ("thumbnail_content_type", "content_type", "thumbnail_data", "image_data"):
        if column in _columns():
            op.drop_column("screenshots", column)
