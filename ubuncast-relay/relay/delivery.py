"""Provider profiles normalized for the shared object upload pipeline."""

import copy


def active_provider(settings):
    return "s3" if settings["s3"]["enabled"] else "local"


def bucket_settings(settings, provider=None):
    """Return the private S3 profile when bucket delivery is selected."""
    provider = active_provider(settings) if provider is None else provider
    if provider == "local":
        return None
    if provider != "s3":
        raise ValueError("Choose S3 compatible storage or local delivery.")
    return {**copy.deepcopy(settings["s3"]), "provider": "s3", "label": "S3"}


def viewer_cors(origin):
    """Public viewer rules for an S3 bucket CORS policy."""
    return [{"AllowedOrigins": [origin.rstrip("/")], "AllowedMethods": ["GET", "HEAD"],
             "AllowedHeaders": ["*"], "ExposeHeaders": ["ETag", "Content-Length"], "MaxAgeSeconds": 300}]
