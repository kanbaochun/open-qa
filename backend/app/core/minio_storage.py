"""MinIO storage helpers for uploaded files and parsed images."""

from dataclasses import dataclass
from datetime import timedelta
from io import BytesIO
from pathlib import Path
import re
import threading
from typing import Iterable
from urllib.parse import unquote, urlparse
import uuid

from minio import Minio
import urllib3

from app.config import settings


_client = Minio(
    endpoint=settings.MINIO_ENDPOINT,
    access_key=settings.MINIO_ACCESS_KEY,
    secret_key=settings.MINIO_SECRET_KEY,
    secure=settings.MINIO_SECURE,
    http_client=urllib3.PoolManager(
        timeout=urllib3.Timeout(
            connect=settings.MINIO_CONNECT_TIMEOUT_SECONDS,
            read=settings.MINIO_READ_TIMEOUT_SECONDS,
        ),
        retries=urllib3.Retry(
            total=settings.MINIO_MAX_RETRIES,
            connect=settings.MINIO_MAX_RETRIES,
            read=settings.MINIO_MAX_RETRIES,
            backoff_factor=0.5,
        ),
        maxsize=10,
    ),
)

MAX_MINIO_OBJECT_BASENAME_LENGTH = 100
MIN_MULTIPART_PART_SIZE = 5 * 1024 * 1024
_upload_lock = threading.Lock()


@dataclass(frozen=True)
class StoredObject:
    object_name: str
    url: str


def _clean_prefix(prefix: str) -> str:
    return prefix.strip("/")


def _safe_name(value: str, fallback: str = "file") -> str:
    name = Path(value).name.strip()
    name = re.sub(r"[\\/:*?\"<>|\s]+", "_", name)
    name = name.strip("._")
    return name or fallback


def _truncate_name(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value

    suffix = Path(value).suffix
    if suffix and len(suffix) < max_length:
        stem_length = max_length - len(suffix)
        return f"{Path(value).stem[:stem_length]}{suffix}"
    return value[:max_length]


def _safe_stem(value: str, fallback: str = "file") -> str:
    return _safe_name(Path(value).stem, fallback=fallback)


def _filename_with_extension(
    filename: str,
    extension: str,
    max_length: int | None = None,
) -> str:
    ext = extension if extension.startswith(".") else f".{extension}"
    safe_filename = _safe_name(filename, fallback=f"image{ext.lower()}")
    if Path(safe_filename).suffix:
        stem = _safe_stem(safe_filename, fallback="image")
        result = f"{stem}{ext.lower()}"
    else:
        result = f"{safe_filename}{ext.lower()}"
    if max_length is not None:
        return _truncate_name(result, max_length)
    return result


def ensure_bucket() -> None:
    if not _client.bucket_exists(settings.MINIO_BUCKET):
        _client.make_bucket(settings.MINIO_BUCKET)


def build_public_url(object_name: str) -> str:
    base_url = settings.MINIO_PUBLIC_BASE_URL.rstrip("/")
    return f"{base_url}/{settings.MINIO_BUCKET}/{object_name}"


def presigned_download_url(
    object_name: str,
    filename: str | None = None,
    expires_seconds: int = 3600,
) -> str:
    response_headers = {}
    if filename:
        response_headers["response-content-disposition"] = _content_disposition_attachment(filename)
    return _client.presigned_get_object(
        settings.MINIO_BUCKET,
        object_name,
        expires=timedelta(seconds=max(60, expires_seconds)),
        response_headers=response_headers or None,
    )


def _content_disposition_attachment(filename: str) -> str:
    from urllib.parse import quote

    original_name = Path(filename or "download").name
    suffix = Path(original_name).suffix
    ascii_name = f"download{suffix or ''}"
    encoded_name = quote(original_name)
    return f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{encoded_name}'


def object_name_from_public_url(url: str) -> str | None:
    """Return the object name for URLs served by this app's MinIO bucket."""
    parsed_url = urlparse(url.strip())
    parsed_base = urlparse(settings.MINIO_PUBLIC_BASE_URL.rstrip("/"))
    if not parsed_url.scheme or not parsed_url.netloc:
        return None
    if (parsed_url.scheme, parsed_url.netloc) != (parsed_base.scheme, parsed_base.netloc):
        return None

    base_path = parsed_base.path.rstrip("/")
    bucket_prefix = f"{base_path}/{settings.MINIO_BUCKET}/".replace("//", "/")
    if not parsed_url.path.startswith(bucket_prefix):
        return None

    object_name = unquote(parsed_url.path[len(bucket_prefix):])
    return object_name or None


def make_object_name(
    prefix: str,
    extension: str,
    filename: str | None = None,
    compact_name: bool = False,
) -> str:
    ext = extension if extension.startswith(".") else f".{extension}"
    if compact_name:
        safe_filename = _filename_with_extension(filename or f"file{ext.lower()}", ext, max_length=64)
        return f"{_clean_prefix(prefix)}/{safe_filename}"

    object_id = uuid.uuid4().hex
    filename_max_length = MAX_MINIO_OBJECT_BASENAME_LENGTH - len(object_id) - 1
    if filename:
        safe_filename = _filename_with_extension(filename, ext, max_length=filename_max_length)
    else:
        safe_filename = _truncate_name(f"file{ext.lower()}", filename_max_length)
    return f"{_clean_prefix(prefix)}/{object_id}_{safe_filename}"


def make_image_folder(filename: str) -> str:
    object_id = uuid.uuid4().hex[:8]
    return f"{_clean_prefix(settings.MINIO_IMAGE_PREFIX)}/{object_id}"


def _upload_part_size(content_length: int) -> int:
    single_put_limit = max(1, settings.MINIO_SINGLE_PUT_MAX_MB) * 1024 * 1024
    if content_length <= single_put_limit:
        return max(MIN_MULTIPART_PART_SIZE, content_length + 1)
    configured_part_size = max(
        MIN_MULTIPART_PART_SIZE,
        settings.MINIO_MULTIPART_PART_SIZE_MB * 1024 * 1024,
    )
    return configured_part_size


def upload_bytes(
    content: bytes,
    prefix: str,
    extension: str,
    content_type: str = "application/octet-stream",
    filename: str | None = None,
    compact_name: bool = False,
) -> StoredObject:
    with _upload_lock:
        ensure_bucket()
        object_name = make_object_name(prefix, extension, filename=filename, compact_name=compact_name)
        _client.put_object(
            bucket_name=settings.MINIO_BUCKET,
            object_name=object_name,
            data=BytesIO(content),
            length=len(content),
            content_type=content_type,
            part_size=_upload_part_size(len(content)),
            num_parallel_uploads=1,
        )
    return StoredObject(object_name=object_name, url=build_public_url(object_name))


def upload_file_bytes(
    content: bytes,
    filename: str,
    content_type: str = "application/octet-stream",
) -> StoredObject:
    extension = Path(filename).suffix or ".bin"
    return upload_bytes(
        content=content,
        prefix="files",
        extension=extension,
        content_type=content_type,
        filename=filename,
    )


def upload_image_bytes(
    content: bytes,
    extension: str,
    content_type: str,
    folder: str | None = None,
    filename: str | None = None,
    compact_name: bool = False,
) -> str:
    return upload_bytes(
        content=content,
        prefix=folder or settings.MINIO_IMAGE_PREFIX,
        extension=extension,
        content_type=content_type,
        filename=filename,
        compact_name=compact_name,
    ).url


def delete_object(object_name: str) -> None:
    _client.remove_object(settings.MINIO_BUCKET, object_name)


def delete_objects(object_names: Iterable[str]) -> None:
    for object_name in object_names:
        delete_object(object_name)


def download_object_bytes(object_name: str) -> bytes:
    response = _client.get_object(settings.MINIO_BUCKET, object_name)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()
