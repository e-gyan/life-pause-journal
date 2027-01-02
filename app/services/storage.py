"""Tenant-isolated media storage backed by Neon Object Storage (S3) with local disk fallback."""

from __future__ import annotations

import asyncio
import mimetypes
from functools import lru_cache
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings


def _object_key(user_id: str, filename: str) -> str:
    safe_name = Path(filename).name
    return f"users/{user_id}/{safe_name}"


@lru_cache(maxsize=2)
def _s3_client(endpoint_url: str, access_key: str, secret_key: str, region: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region or "auto",
        config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
    )


def _get_client() -> tuple[Any, str] | None:
    settings = get_settings()
    if not settings.is_object_storage_enabled():
        return None
    client = _s3_client(
        settings.resolved_s3_endpoint(),
        settings.resolved_s3_access_key(),
        settings.resolved_s3_secret_key(),
        settings.resolved_s3_region(),
    )
    return client, settings.neon_storage_bucket.strip().strip('"').strip("'") or "uploads"


def reset_storage_client_cache() -> None:
    _s3_client.cache_clear()


def _guess_content_type(filename: str, fallback: str = "application/octet-stream") -> str:
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or fallback


async def put_user_media(
    user_id: str,
    filename: str,
    content: bytes,
    content_type: str | None = None,
) -> dict[str, str]:
    """Store private user media in Neon Object Storage when enabled; otherwise local disk."""
    safe_name = Path(filename).name
    ctype = content_type or _guess_content_type(safe_name)
    s3_info = _get_client()

    if s3_info is not None:
        client, bucket = s3_info
        key = _object_key(user_id, safe_name)

        def _put() -> None:
            client.put_object(
                Bucket=bucket,
                Key=key,
                Body=content,
                ContentType=ctype,
            )

        await asyncio.to_thread(_put)
        return {"backend": "neon_object_storage", "bucket": bucket, "key": key, "filename": safe_name}

    settings = get_settings()
    user_dir = settings.upload_dir / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / safe_name).write_bytes(content)
    return {"backend": "local", "bucket": "", "key": str(user_dir / safe_name), "filename": safe_name}


async def get_user_media(user_id: str, filename: str) -> tuple[bytes, str] | None:
    """Fetch private user media strictly scoped to user_id."""
    safe_name = Path(filename).name
    s3_info = _get_client()

    if s3_info is not None:
        client, bucket = s3_info
        key = _object_key(user_id, safe_name)

        def _get() -> tuple[bytes, str] | None:
            try:
                obj = client.get_object(Bucket=bucket, Key=key)
                body = obj["Body"].read()
                ctype = obj.get("ContentType") or _guess_content_type(safe_name)
                return body, ctype
            except ClientError as exc:
                code = str(exc.response.get("Error", {}).get("Code", ""))
                if code in {"NoSuchKey", "404", "NotFound"}:
                    return None
                raise

        result = await asyncio.to_thread(_get)
        if result is not None:
            return result

    settings = get_settings()
    owner_root = (settings.upload_dir / user_id).resolve()
    target = (owner_root / safe_name).resolve()
    if str(target).startswith(str(owner_root)) and target.exists() and target.is_file():
        return target.read_bytes(), _guess_content_type(safe_name)
    return None


async def create_presigned_media_url(user_id: str, filename: str, expires_in: int = 300) -> str | None:
    """Generate a short-lived presigned GET URL for an object in Neon Object Storage."""
    s3_info = _get_client()
    if s3_info is None:
        return None
    client, bucket = s3_info
    key = _object_key(user_id, filename)

    def _presign() -> str:
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    return await asyncio.to_thread(_presign)


async def delete_user_media(user_id: str, filename: str | None = None) -> int:
    """Delete one object or all objects for a tenant (used for GDPR erasure and test cleanup)."""
    deleted = 0
    s3_info = _get_client()
    if s3_info is not None:
        client, bucket = s3_info
        prefix = _object_key(user_id, filename) if filename else f"users/{user_id}/"

        def _delete_s3() -> int:
            count = 0
            if filename:
                client.delete_object(Bucket=bucket, Key=prefix)
                return 1
            paginator = client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                items = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if items:
                    client.delete_objects(Bucket=bucket, Delete={"Objects": items})
                    count += len(items)
            return count

        deleted += await asyncio.to_thread(_delete_s3)

    settings = get_settings()
    owner_root = (settings.upload_dir / user_id).resolve()
    if filename:
        target = (owner_root / Path(filename).name).resolve()
        if str(target).startswith(str(owner_root)) and target.exists():
            target.unlink(missing_ok=True)
            deleted += 1
    elif owner_root.exists():
        for file_path in owner_root.iterdir():
            if file_path.is_file():
                file_path.unlink(missing_ok=True)
                deleted += 1
    return deleted


def _bible_module_key(user_id: str, filename: str) -> str:
    safe_name = Path(filename).name
    return f"users/{user_id}/bible_modules/{safe_name}"


async def put_user_bible_module(
    user_id: str,
    filename: str,
    content: bytes,
) -> dict[str, str]:
    """Durably persist a private user MySword SQLite module to Neon Object Storage when enabled."""
    safe_name = Path(filename).name
    key = _bible_module_key(user_id, safe_name)
    s3_info = _get_client()
    if s3_info is None:
        return {"backend": "local", "bucket": "", "key": key, "filename": safe_name}

    client, bucket = s3_info

    def _put() -> None:
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=content,
            ContentType="application/x-sqlite3",
        )

    await asyncio.to_thread(_put)
    return {"backend": "neon_object_storage", "bucket": bucket, "key": key, "filename": safe_name}


async def get_user_bible_module(user_id: str, filename: str) -> bytes | None:
    """Download a private user MySword SQLite module from Neon Object Storage strictly scoped to user_id."""
    safe_name = Path(filename).name
    s3_info = _get_client()
    if s3_info is None:
        return None
    client, bucket = s3_info
    key = _bible_module_key(user_id, safe_name)

    def _get() -> bytes | None:
        try:
            obj = client.get_object(Bucket=bucket, Key=key)
            return obj["Body"].read()
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise

    return await asyncio.to_thread(_get)


async def list_user_bible_module_filenames(user_id: str) -> list[str]:
    """List filenames stored under users/<user_id>/bible_modules/ in Neon Object Storage."""
    s3_info = _get_client()
    if s3_info is None:
        return []
    client, bucket = s3_info
    prefix = f"users/{user_id}/bible_modules/"

    def _list() -> list[str]:
        names: list[str] = []
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                k = str(obj.get("Key") or "")
                if k.startswith(prefix):
                    fname = Path(k[len(prefix) :]).name
                    if fname:
                        names.append(fname)
        return sorted(dict.fromkeys(names))

    try:
        return await asyncio.to_thread(_list)
    except Exception:
        return []


async def delete_user_bible_module(user_id: str, filename: str | None = None) -> int:
    """Delete one or all private MySword modules for user_id from Neon Object Storage."""
    s3_info = _get_client()
    if s3_info is None:
        return 0
    client, bucket = s3_info
    prefix = _bible_module_key(user_id, filename) if filename else f"users/{user_id}/bible_modules/"

    def _del() -> int:
        if filename:
            client.delete_object(Bucket=bucket, Key=prefix)
            return 1
        count = 0
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            items = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
            if items:
                client.delete_objects(Bucket=bucket, Delete={"Objects": items})
                count += len(items)
        return count

    try:
        return await asyncio.to_thread(_del)
    except Exception:
        return 0


async def list_library_objects_with_diag(
    prefix: str,
    bucket: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """List shared library objects and return (objects, safe_error_message)."""
    s3_info = _get_client()
    if s3_info is None:
        settings = get_settings()
        missing = ", ".join(settings.missing_object_storage_env())
        return [], f"Neon Object Storage is not configured on this server (missing: {missing})."
    client, default_bucket = s3_info
    settings = get_settings()
    target_bucket = (bucket or settings.neon_library_bucket or default_bucket).strip().strip('"').strip("'")
    if not target_bucket:
        return [], "NEON_LIBRARY_BUCKET is not set."
    norm_prefix = prefix.lstrip("/")

    def _list() -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        paginator = client.get_paginator("list_objects_v2")
        page_kwargs: dict[str, Any] = {"Bucket": target_bucket}
        if norm_prefix:
            page_kwargs["Prefix"] = norm_prefix
        for page in paginator.paginate(**page_kwargs):
            for obj in page.get("Contents", []):
                key = str(obj.get("Key") or "")
                size = int(obj.get("Size") or 0)
                if not key or size < 100:
                    continue
                fname = Path(key).name
                if not fname or fname.startswith("."):
                    continue
                etag = str(obj.get("ETag") or "").strip('"')
                out.append(
                    {
                        "key": key,
                        "filename": fname,
                        "size": size,
                        "etag": etag,
                        "bucket": target_bucket,
                    }
                )
        return sorted(out, key=lambda x: x["filename"].lower())

    try:
        return await asyncio.to_thread(_list), ""
    except ClientError as exc:
        err = exc.response.get("Error", {}) if isinstance(exc.response, dict) else {}
        code = str(err.get("Code") or "ClientError")
        msg = str(err.get("Message") or str(exc))[:160]
        return [], f"Neon S3 error ({code}) on bucket '{target_bucket}': {msg}"
    except Exception as exc:
        return [], f"Neon S3 connection error on bucket '{target_bucket}': {type(exc).__name__}: {str(exc)[:140]}"


async def list_library_objects(prefix: str, bucket: str | None = None) -> list[dict[str, Any]]:
    """List shared library objects (e.g. bibles/ and dictionary/) from the configured Neon library bucket."""
    items, _ = await list_library_objects_with_diag(prefix, bucket=bucket)
    return items


async def get_library_object(key: str, bucket: str | None = None) -> bytes | None:
    """Download a shared library object from Neon Object Storage."""
    s3_info = _get_client()
    if s3_info is None:
        return None
    client, default_bucket = s3_info
    settings = get_settings()
    target_bucket = (bucket or settings.neon_library_bucket or default_bucket).strip().strip('"').strip("'")
    if not target_bucket or not key:
        return None

    def _get() -> bytes | None:
        try:
            obj = client.get_object(Bucket=target_bucket, Key=key)
            return obj["Body"].read()
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise

    return await asyncio.to_thread(_get)


async def check_object_storage_health() -> dict[str, Any]:
    """Verify bucket reachability on Neon Object Storage without exposing credentials."""
    s3_info = _get_client()
    if s3_info is None:
        return {"enabled": False, "status": "local_fallback"}
    client, bucket = s3_info

    def _head() -> dict[str, Any]:
        client.head_bucket(Bucket=bucket)
        return {"enabled": True, "status": "ready", "bucket": bucket}

    try:
        return await asyncio.to_thread(_head)
    except Exception as exc:
        return {"enabled": True, "status": "error", "bucket": bucket, "detail": str(exc)[:180]}
