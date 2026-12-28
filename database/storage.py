"""Настройка закрытых бакетов и отдельного пользователя API."""

from minio import Minio, MinioAdmin
from minio.commonconfig import ENABLED
from minio.credentials.providers import StaticProvider
from minio.versioningconfig import VersioningConfig

from apps.api.settings import secret


def provision(client: Minio) -> None:
    bucket = "polis-quarantine"
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    client.set_bucket_versioning(bucket, VersioningConfig(ENABLED))
    admin = MinioAdmin(
        endpoint="minio:9000",
        credentials=StaticProvider("polisstorage", secret("storage")),
        secure=False,
    )
    admin.user_add("polisocr", secret("ocr_key"))
    admin.policy_add(
        "polis-ocr",
        policy={
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": ["s3:GetObjectVersion"],
                    "Resource": ["arn:aws:s3:::polis-documents/*"],
                }
            ],
        },
    )
    admin.policy_set("polis-ocr", user="polisocr")
    admin.user_add("polisfiles", secret("files_key"))
    admin.policy_add(
        "polis-files",
        policy={
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": ["s3:PutObject", "s3:GetObjectVersion", "s3:AbortMultipartUpload"],
                    "Resource": ["arn:aws:s3:::polis-documents/*"],
                },
                {
                    "Effect": "Allow",
                    "Action": [
                        "s3:PutObject",
                        "s3:DeleteObject",
                        "s3:DeleteObjectVersion",
                        "s3:AbortMultipartUpload",
                    ],
                    "Resource": ["arn:aws:s3:::polis-quarantine/*"],
                },
            ],
        },
    )
    admin.policy_set("polis-files", user="polisfiles")
