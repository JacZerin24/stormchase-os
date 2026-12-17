import unittest
from datetime import datetime, timezone
from hashlib import sha256

from pipelines.model_publication import MAX_BYTES, Pointer, publish


class MemoryStore:
    def __init__(self):
        self.pointer = None
        self.blobs = {}
        self.race = None
        self.fail = False
        self.writes = 0

    def read_pointer(self):
        return self.pointer

    def ensure_blob(self, key, raw):
        if self.fail:
            raise OSError("readback failed")
        if self.blobs.setdefault(key, raw) != raw:
            raise OSError("immutable blob mismatch")

    def compare_and_swap(self, expected, candidate):
        if self.race is not None:
            self.pointer, self.race = self.race, None
        latest = None if self.pointer is None else self.pointer[1]
        if latest != expected:
            return False
        self.writes += 1
        self.pointer = candidate, str(self.writes)
        return True


class ModelPublicationTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()

    def publish(self, hour=11, **args):
        inputs = dict(valid_at=f"2026-12-17T{hour:02}:00:00Z",
                      now=datetime(2026, 12, 17, 11, tzinfo=timezone.utc),
                      assets={"older.png": b"synthetic PNG", "newer.tif": b"synthetic TIFF"},
                      validated_candidate=b"synthetic independently validated metadata")
        return publish(self.store, **{**inputs, **args})

    def test_immutable_blobs_and_idempotent_pointer(self):
        self.assertEqual(self.publish(), "advanced")
        self.assertEqual(self.publish(), "unchanged")
        self.assertEqual(self.store.writes, 1)
        self.assertEqual(len(self.store.blobs), 4)
        for key, value in self.store.blobs.items():
            self.assertEqual(key, "sha256/" + sha256(value).hexdigest())

    def test_older_or_different_same_hour_never_replaces_current(self):
        self.publish()
        self.assertEqual(self.publish(10), "older")
        with self.assertRaisesRegex(ValueError, "same valid hour"):
            self.publish(assets={"newer.png": b"different"})
        self.assertEqual(self.store.writes, 1)

    def test_losing_race_cannot_overwrite_newer_pointer(self):
        self.publish(10)
        newer = Pointer("2026-12-17T12:00:00Z", "b"*64)
        self.store.race = (newer, "other")
        self.assertEqual(self.publish(), "conflict")
        self.assertEqual(self.store.pointer, (newer, "other"))

    def test_failed_readback_never_advances_pointer(self):
        self.store.fail = True
        with self.assertRaises(OSError):
            self.publish()
        self.assertIsNone(self.store.pointer)

    def test_invalid_name_oversize_and_old_forecast_fail_before_writes(self):
        for hour, args in [(11, {"assets":{"../older.png":b"x"}}),
                           (11, {"assets":{"older.png":b"x"*MAX_BYTES}}),
                           (8, {})]:
            with self.subTest(hour=hour, args=list(args)):
                with self.assertRaises(ValueError):
                    self.publish(hour, **args)
        self.assertFalse(self.store.blobs)

    def test_unknown_cas_outcome_is_not_reported_as_success_or_retried(self):
        from unittest.mock import patch
        with patch.object(self.store, "compare_and_swap", side_effect=TimeoutError) as call:
            with self.assertRaises(TimeoutError):
                self.publish()
            call.assert_called_once()
