"""Offline reference contract for monotonic model publication, not a live adapter."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
import re
from typing import NamedTuple, Protocol

MAX_BYTES = 850_000
MAX_ASSETS = 5


class Pointer(NamedTuple):
    valid_at: str
    manifest_sha256: str


class PublicationStore(Protocol):
    def read_pointer(self) -> tuple[Pointer, str] | None:
        """Read authoritative pointer plus opaque, nonempty revision; never from CDN."""
    def ensure_blob(self, key: str, raw: bytes) -> None:
        """Atomically create if absent, then verify durable readback (including existing data)."""
    def compare_and_swap(self, expected: str | None, candidate: Pointer) -> bool:
        """Write atomically iff revision matches; None means create only if absent.

        Return False only on a proven revision conflict. Propagate ambiguous
        writes rather than reporting rejection, success, or retrying blindly.
        """


def _hour(value: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:00:00Z", value):
        raise ValueError("Expected canonical UTC valid hour")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def publish(store: PublicationStore, *, valid_at: str, now: datetime,
            assets: dict[str, bytes], validated_candidate: bytes) -> str:
    """Use a separately science-validated candidate; this is not a scientific validator."""
    valid = _hour(valid_at)
    if now.utcoffset() != timedelta(0) or not -timedelta(hours=1) <= now-valid <= timedelta(hours=2):
        raise ValueError("Candidate outside publisher valid-time gate")
    if not isinstance(validated_candidate, bytes) or not validated_candidate:
        raise ValueError("Missing scientific candidate")
    if not 1 <= len(assets) <= MAX_ASSETS:
        raise ValueError("Invalid asset count")
    records = {}
    total = len(validated_candidate)
    for name, raw in assets.items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*\.(png|tif)", name) or not isinstance(raw, bytes) or not raw:
            raise ValueError("Invalid asset name or bytes")
        total += len(raw)
        if total > MAX_BYTES:
            raise ValueError("Candidate exceeds byte budget")
        records[name] = {"sha256": _digest(raw), "bytes": len(raw)}
    manifest = json.dumps(
        {"schema": "stormchase-model-publication/1", "validAt": valid_at,
         "scientificCandidateSha256": _digest(validated_candidate), "assets": records},
        sort_keys=True, separators=(",", ":"),
    ).encode()
    if total + len(manifest) > MAX_BYTES:
        raise ValueError("Candidate exceeds byte budget")
    candidate = Pointer(valid_at, _digest(manifest))

    current = store.read_pointer()
    revision = None
    if current is not None:
        old, revision = current
        if not isinstance(revision, str) or not revision or not re.fullmatch(r"[a-f0-9]{64}", old.manifest_sha256):
            raise ValueError("Invalid authoritative pointer")
        old_valid = _hour(old.valid_at)
        if old_valid > valid:
            return "older"
        if old_valid == valid and old != candidate:
            raise ValueError("Different payload for the same valid hour")

    store.ensure_blob("sha256/" + _digest(validated_candidate), validated_candidate)
    for name, raw in sorted(assets.items()):
        store.ensure_blob("sha256/" + records[name]["sha256"], raw)
    store.ensure_blob("sha256/" + candidate.manifest_sha256, manifest)
    if current is not None and current[0] == candidate:
        return "unchanged"
    return "advanced" if store.compare_and_swap(revision, candidate) else "conflict"
