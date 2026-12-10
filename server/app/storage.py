import boto3
from botocore.config import Config
from app.config import settings


class StorageNotConfigured(RuntimeError):
    pass


class ObjectStorage:
    def __init__(self) -> None:
        if not settings.storage_configured:
            raise StorageNotConfigured(
                "Configure S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY"
            )
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            config=Config(signature_version="s3v4", s3={"addressing_style": settings.s3_addressing_style}),
        )
        self.bucket = settings.s3_bucket

    def presign_put(self, key: str, content_type: str, sha256: str, content_md5: str) -> str:
        return self.client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket, "Key": key, "ContentType": content_type,
                "Metadata": {"sha256": sha256}, "ContentMD5": content_md5,
            },
            ExpiresIn=settings.presigned_url_ttl_seconds,
        )

    def presign_get(self, key: str) -> str:
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=settings.presigned_url_ttl_seconds,
        )

    def head(self, key: str) -> dict:
        return self.client.head_object(Bucket=self.bucket, Key=key)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


_storage: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    global _storage
    if _storage is None:
        _storage = ObjectStorage()
    return _storage
