"""Provider profiles normalized for the shared object upload pipeline."""

import copy


def active_provider(settings):
    if settings.get("r2", {}).get("enabled"):
        return "r2"
    return "s3" if settings["s3"]["enabled"] else "local"


def r2_endpoint(account_id, jurisdiction="default"):
    suffix = "" if jurisdiction == "default" else "." + jurisdiction
    return f"https://{account_id.lower()}{suffix}.r2.cloudflarestorage.com"


def bucket_settings(settings, provider=None):
    """Return a private upload configuration; never include this in public viewer data."""
    provider = active_provider(settings) if provider is None else provider
    if provider == "local":
        return None
    if provider == "s3":
        return {**copy.deepcopy(settings["s3"]), "provider": "s3", "label": "S3"}
    if provider != "r2":
        raise ValueError("Choose S3 compatible storage, Cloudflare R2, or local delivery.")
    profile = settings["r2"]
    return {"provider": "r2", "label": "Cloudflare R2", "enabled": profile["enabled"],
            "endpoint": r2_endpoint(profile["account_id"], profile["jurisdiction"]),
            "region": "auto", "addressing": "path", "public_read": False,
            "bucket": profile["bucket"], "prefix": profile["prefix"],
            "access_key": profile["access_key_id"], "secret_key": profile["secret_access_key"],
            "session_token": "", "public_base_url": profile["public_url"],
            "delete_expired": profile["delete_expired"], "retention_seconds": profile["retention_seconds"]}


def viewer_cors(origin):
    """Compatible with Cloudflare's CORS Policy JSON editor and S3 CORS rules."""
    return [{"AllowedOrigins": [origin.rstrip("/")], "AllowedMethods": ["GET", "HEAD"],
             "AllowedHeaders": ["*"], "ExposeHeaders": ["ETag", "Content-Length"], "MaxAgeSeconds": 300}]
