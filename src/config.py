import os
import boto3

# Runtime secret loading from SSM Parameter Store.
#
# Secrets live only in SSM (created as PLACEHOLDER by Terraform, set to real values by the
# local set-secrets.sh script). On the first access we pull EVERY /easterbunny/* parameter
# in a single get_parameters_by_path call and cache them for the life of the execution
# environment — so a cold start costs one SSM call total, and warm invocations cost none.
# Non-secret config (emojis, client_id, ...) still comes from env vars.

SSM_PREFIX = "/easterbunny"

_ssm = None
_cache = {}
_prefetched = False


def _client():
    global _ssm
    if _ssm is None:
        _ssm = boto3.client("ssm", region_name=os.environ["AWS_REGION"])
    return _ssm


def _prefetch():
    """Load all parameters under SSM_PREFIX into the cache in one paginated call."""
    global _prefetched
    paginator = _client().get_paginator("get_parameters_by_path")
    for page in paginator.paginate(Path=SSM_PREFIX, Recursive=True, WithDecryption=True):
        for p in page["Parameters"]:
            _cache[p["Name"].rsplit("/", 1)[-1]] = p["Value"]
    _prefetched = True


def get_secret(name):
    """Return the decrypted value of /easterbunny/<name>, cached per container."""
    if name in _cache:
        return _cache[name]
    if not _prefetched:
        _prefetch()
        if name in _cache:
            return _cache[name]
    # Fallback: parameter not found via path (shouldn't normally happen).
    res = _client().get_parameter(Name=f"{SSM_PREFIX}/{name}", WithDecryption=True)
    _cache[name] = res["Parameter"]["Value"]
    return _cache[name]
