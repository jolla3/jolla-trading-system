#!/usr/bin/env python3
"""Validate and atomically publish closed XAUUSD MT5 snapshot handoffs.

The source handoff is append-only evidence. This publisher never edits or
removes source payloads/manifests and never reads the collector's CSV tree.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

PROTOCOL_VERSION = "jolla.snapshot-handoff.v1"
SCHEMA_VERSION = "xauusd.market-state.v1"
EXPECTED_COMPANY_TOKEN = "HFM"
EXPECTED_ENVIRONMENT = "LIVE"
EXPECTED_SERVERS = {
    "LIVE": "HFMarketsKE-Live2",
    "DEMO": "HFMarketsKE-Demo2",
}
EXPECTED_ACCOUNT_MODES = {
    "LIVE": "real",
    "DEMO": "demo",
}
EXPECTED_SYMBOL = "XAUUSD"
EXPECTED_SERVER = EXPECTED_SERVERS["LIVE"]
EXPECTED_ACCOUNT_MODE = EXPECTED_ACCOUNT_MODES["LIVE"]
SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
MANIFEST_FIELDS = {
    "protocol_version",
    "status",
    "snapshot_id",
    "payload_file",
    "payload_bytes",
    "schema_version",
    "exporter_version",
    "account_environment",
    "server",
    "symbol",
    "contract_fingerprint",
    "payload_sha256",
    "created_at",
}
TIMEFRAMES = ("M1", "M5", "M15", "H1", "H4")
DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parents[3]
    / "schemas"
    / "xauusd-market-state-v1.schema.json"
)


class HandoffError(RuntimeError):
    """A handoff failed a safety or integrity check."""


@dataclass(frozen=True)
class PublishResult:
    snapshot_id: str
    status: str
    sha256: str
    payload_bytes: int
    published_path: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HandoffError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_nonfinite_constant(token: str) -> None:
    raise HandoffError(f"non-standard JSON numeric constant is forbidden: {token}")


def _decode_json(data: bytes, label: str) -> Any:
    try:
        return json.loads(
            data.decode("utf-8-sig"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HandoffError(f"{label} is not valid UTF-8 JSON: {exc}") from exc


def _schema_error_details(error: Any) -> list[str]:
    """Expose nested oneOf/anyOf causes instead of hiding them behind a generic error."""
    context = getattr(error, "context", ())
    if context:
        details: list[str] = []
        for child in context:
            details.extend(_schema_error_details(child))
        return details

    location = ".".join(str(part) for part in error.absolute_path) or "$"
    return [f"{location}: {error.message}"]


def load_schema_validator(schema_path: Path) -> Callable[[Any], None]:
    try:
        import jsonschema
    except ImportError as exc:
        raise HandoffError(
            "missing dependency 'jsonschema'; install "
            "research/tools/xauusd_market_data/requirements-snapshot-publisher.txt"
        ) from exc

    try:
        schema_bytes = schema_path.read_bytes()
        schema = _decode_json(schema_bytes, "input schema")
        validator_type = jsonschema.validators.validator_for(schema)
        validator_type.check_schema(schema)
        validator = validator_type(
            schema,
            format_checker=jsonschema.FormatChecker(),
        )
    except (OSError, HandoffError, jsonschema.SchemaError) as exc:
        raise HandoffError(f"cannot load input schema {schema_path}: {exc}") from exc

    def validate(instance: Any) -> None:
        errors = sorted(
            validator.iter_errors(instance),
            key=lambda error: (list(map(str, error.absolute_path)), error.message),
        )
        if errors:
            details = []
            for error in errors:
                details.extend(_schema_error_details(error))
            shown_details = details[:20]
            suffix = (
                ""
                if len(details) <= 20
                else f" (and {len(details) - 20} more)"
            )
            raise HandoffError(
                "snapshot does not satisfy xauusd.market-state.v1: "
                + "; ".join(shown_details)
                + suffix
            )

    return validate


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise HandoffError(message)


def validate_manifest(
    manifest: Any,
    ready_path: Path,
    expected_environment: str = EXPECTED_ENVIRONMENT,
) -> tuple[str, str, int]:
    _require(isinstance(manifest, dict), "readiness manifest root must be an object")
    _require(set(manifest) == MANIFEST_FIELDS, "readiness manifest fields differ from protocol v1")
    _require(manifest["protocol_version"] == PROTOCOL_VERSION, "unsupported handoff protocol")
    _require(manifest["status"] == "READY", "readiness manifest status is not READY")

    snapshot_id = manifest["snapshot_id"]
    _require(
        isinstance(snapshot_id, str) and SNAPSHOT_ID_RE.fullmatch(snapshot_id) is not None,
        "snapshot_id contains unsupported characters or length",
    )
    _require(
        ready_path.name == f"{snapshot_id}.ready.json",
        "readiness filename does not match snapshot_id",
    )

    payload_file = manifest["payload_file"]
    _require(
        isinstance(payload_file, str) and payload_file == f"{snapshot_id}.pending.json",
        "payload_file must be the exact pending basename for snapshot_id",
    )
    payload_bytes = manifest["payload_bytes"]
    _require(
        isinstance(payload_bytes, int)
        and not isinstance(payload_bytes, bool)
        and 0 < payload_bytes <= 2_000_000,
        "payload_bytes must be between 1 byte and 2,000,000 bytes",
    )
    _require(manifest["schema_version"] == SCHEMA_VERSION, "unsupported input schema version")
    _require(
        isinstance(manifest["exporter_version"], str) and bool(manifest["exporter_version"]),
        "exporter_version is missing",
    )
    _require(expected_environment in EXPECTED_SERVERS, "unsupported expected account environment")
    _require(manifest["account_environment"] == expected_environment, "wrong account environment")
    _require(
        manifest["server"] == EXPECTED_SERVERS[expected_environment],
        "wrong MT5 server",
    )
    _require(manifest["symbol"] == EXPECTED_SYMBOL, "wrong broker symbol")
    fingerprint = manifest["contract_fingerprint"]
    _require(
        isinstance(fingerprint, str) and re.fullmatch(r"[0-9A-Fa-f]{64}", fingerprint) is not None,
        "manifest contract_fingerprint is not SHA-256",
    )
    payload_digest = manifest["payload_sha256"]
    _require(
        isinstance(payload_digest, str)
        and re.fullmatch(r"[0-9A-Fa-f]{64}", payload_digest) is not None,
        "manifest payload_sha256 is not SHA-256",
    )
    _require(isinstance(manifest["created_at"], str) and bool(manifest["created_at"]),
             "manifest created_at is missing")
    return snapshot_id, payload_file, payload_bytes


def validate_published_snapshot_contract(
    packet: Any,
    validate_schema: Callable[[Any], None],
    expected_environment: str = EXPECTED_ENVIRONMENT,
) -> None:
    """Validate a published packet without assuming its original READY manifest survives."""
    validate_schema(packet)
    _require(isinstance(packet, dict), "snapshot root must be an object")
    _require(packet.get("schema_version") == SCHEMA_VERSION, "snapshot schema version mismatch")
    snapshot_id = packet.get("snapshot_id")
    _require(
        isinstance(snapshot_id, str) and SNAPSHOT_ID_RE.fullmatch(snapshot_id) is not None,
        "snapshot_id contains unsupported characters or length",
    )
    captured_at = packet.get("captured_at")
    _require(
        isinstance(captured_at, dict)
        and captured_at.get("clock") == "broker_server"
        and isinstance(captured_at.get("value"), str)
        and bool(captured_at.get("value")),
        "snapshot captured_at must contain a broker_server timestamp",
    )
    _require(
        packet.get("snapshot_hash_sha256") in (None, ""),
        "payload cannot contain its own SHA-256; digest belongs in the publisher record",
    )

    scope = packet.get("decision_scope")
    instrument = packet.get("instrument")
    quote = packet.get("quote")
    bars = packet.get("bars")
    _require(isinstance(scope, dict), "decision_scope must be an object")
    _require(isinstance(instrument, dict), "instrument must be an object")
    _require(isinstance(quote, dict), "quote must be an object")
    _require(isinstance(bars, dict), "bars must be an object")

    company = instrument.get("broker_company")
    normalized_company = (
        re.sub(r"[^A-Z0-9]", "", company.upper())
        if isinstance(company, str)
        else ""
    )
    _require(
        normalized_company.startswith(EXPECTED_COMPANY_TOKEN),
        "snapshot broker company is not HFM",
    )
    _require(
        instrument.get("account_mode") == EXPECTED_ACCOUNT_MODES[expected_environment],
        "snapshot account mode does not match requested environment",
    )
    _require(
        instrument.get("server") == EXPECTED_SERVERS[expected_environment],
        "snapshot server mismatch",
    )
    _require(instrument.get("symbol") == EXPECTED_SYMBOL, "snapshot instrument mismatch")
    _require(scope.get("kind") == "entry", "snapshot decision scope must be entry")
    _require(scope.get("symbol") == EXPECTED_SYMBOL, "decision scope symbol mismatch")
    fingerprint = instrument.get("contract_fingerprint")
    _require(
        isinstance(fingerprint, str)
        and re.fullmatch(r"[0-9A-Fa-f]{64}", fingerprint) is not None,
        "snapshot contract_fingerprint is not SHA-256",
    )

    bid = quote.get("bid")
    ask = quote.get("ask")
    age_ms = quote.get("age_ms")
    _require(
        isinstance(bid, (int, float)) and not isinstance(bid, bool) and bid > 0,
        "quote bid must be positive",
    )
    _require(
        isinstance(ask, (int, float)) and not isinstance(ask, bool) and ask >= bid,
        "quote ask must be at least bid",
    )
    _require(quote.get("status") == "fresh", "snapshot quote is not marked fresh")
    _require(
        isinstance(age_ms, int) and not isinstance(age_ms, bool) and 0 <= age_ms <= 30_000,
        "quote age exceeds the publisher's 30-second safety ceiling",
    )

    for timeframe in TIMEFRAMES:
        series = bars.get(timeframe)
        _require(isinstance(series, dict), f"{timeframe} bar series is missing")
        _require(series.get("status") == "complete", f"{timeframe} bar series is not complete")
        completed = series.get("completed_bars")
        _require(
            isinstance(completed, list) and len(completed) == 64,
            f"{timeframe} must contain exactly 64 completed bars",
        )
        _require(isinstance(series.get("forming_bar"), dict),
                 f"{timeframe} forming bar is missing")
        bar_times = [bar.get("bar_open_server_time") for bar in completed]
        _require(
            all(isinstance(value, str) for value in bar_times)
            and bar_times == sorted(bar_times)
            and len(set(bar_times)) == 64,
            f"{timeframe} completed-bar timestamps are not strictly ordered",
        )

    ticks = packet.get("ticks")
    _require(isinstance(ticks, dict), "ticks section is missing")
    _require(
        ticks.get("cursor_status") in {"incomplete", "not_started", "stalled"},
        "snapshot tick sample must not claim continuous cursor coverage",
    )


def validate_snapshot_contract(
    packet: Any,
    manifest: dict[str, Any],
    validate_schema: Callable[[Any], None],
    expected_environment: str = EXPECTED_ENVIRONMENT,
) -> None:
    """Validate packet invariants and the original handoff-manifest bindings."""
    validate_published_snapshot_contract(packet, validate_schema, expected_environment)
    _require(packet.get("snapshot_id") == manifest["snapshot_id"], "snapshot_id mismatch")
    captured_at = packet.get("captured_at", {})
    _require(
        captured_at.get("value") == manifest["created_at"],
        "snapshot capture time does not match readiness manifest",
    )
    instrument = packet.get("instrument", {})
    _require(
        instrument.get("contract_fingerprint") == manifest["contract_fingerprint"],
        "contract fingerprint differs from readiness manifest",
    )


def _read_stable_file(path: Path, expected_size: int) -> bytes:
    try:
        before = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise HandoffError(f"cannot stat handoff file: {exc}") from exc
    _require(path.is_file() and not path.is_symlink(), "handoff path is not a regular file")
    _require(before.st_size == expected_size, "handoff file size does not match expected size")

    try:
        data = path.read_bytes()
        after = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise HandoffError(f"cannot read handoff file: {exc}") from exc

    _require(
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
        "handoff file changed while being read",
    )
    _require(len(data) == expected_size, "handoff file byte length changed during read")
    return data


def _fsync_directory(path: Path) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_publish(
    payload: bytes,
    digest: str,
    destination: Path,
) -> str:
    if destination.is_symlink():
        raise HandoffError("published destination is a symlink")
    if destination.exists():
        _require(destination.is_file(), "published destination exists but is not a regular file")
        try:
            existing_bytes = destination.read_bytes()
        except OSError as exc:
            raise HandoffError(f"cannot read existing published snapshot: {exc}") from exc
        existing_digest = sha256_bytes(existing_bytes)
        if existing_digest == digest:
            return "already_published"
        raise HandoffError("snapshot_id already exists with a different SHA-256")

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{destination.stem}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())

        temp_stat = temporary_path.stat()
        destination_dir_stat = destination.parent.stat()
        _require(
            temp_stat.st_dev == destination_dir_stat.st_dev,
            "temporary and final paths are not on the same filesystem",
        )
        os.replace(temporary_path, destination)
        _fsync_directory(destination.parent)

        published = destination.read_bytes()
        _require(sha256_bytes(published) == digest, "published bytes failed SHA-256 verification")
        return "published"
    except OSError as exc:
        raise HandoffError(f"atomic publish failed: {exc}") from exc
    finally:
        if temporary_path is not None and temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                pass


def publish_ready_manifest(
    ready_path: Path,
    handoff_dir: Path,
    published_dir: Path,
    validate_schema: Callable[[Any], None],
    expected_environment: str = EXPECTED_ENVIRONMENT,
    archive_root: Path | None = None,
    catalogue_db: Any = None,
) -> PublishResult:
    handoff_root = handoff_dir.resolve()
    published_root = published_dir.resolve()

    _require(not ready_path.is_symlink(), "readiness manifest is a symlink")
    _require(ready_path.resolve().parent == handoff_root, "readiness manifest escapes handoff directory")
    _require(ready_path.is_file(), "readiness manifest is not a regular file")

    try:
        manifest_stat = ready_path.stat(follow_symlinks=False)
    except OSError as exc:
        raise HandoffError(f"cannot stat readiness manifest: {exc}") from exc
    _require(
        manifest_stat.st_size > 0 and manifest_stat.st_size <= 64 * 1024,
        "readiness manifest size is invalid",
    )
    manifest_bytes = _read_stable_file(ready_path, manifest_stat.st_size)
    manifest = _decode_json(manifest_bytes, "readiness manifest")
    snapshot_id, payload_file, payload_bytes = validate_manifest(
        manifest, ready_path, expected_environment
    )

    payload_path = handoff_dir / payload_file
    _require(not payload_path.is_symlink(), "payload is a symlink")
    _require(payload_path.resolve().parent == handoff_root, "payload escapes handoff directory")

    raw = _read_stable_file(payload_path, payload_bytes)
    digest = sha256_bytes(raw)
    _require(
        digest.casefold() == manifest["payload_sha256"].casefold(),
        "payload SHA-256 does not match readiness manifest",
    )
    packet = _decode_json(raw, "snapshot payload")
    validate_snapshot_contract(packet, manifest, validate_schema, expected_environment)

    destination = published_root / f"{snapshot_id}.json"
    status = _atomic_publish(raw, digest, destination)

    if archive_root is not None and catalogue_db is not None:
        from archive_catalogue import archive_published_snapshot, ArchiveObjectConflict
        try:
            archive_published_snapshot(
                catalogue_db,
                archive_root,
                snapshot_id=snapshot_id,
                payload=raw,
                account_mode=EXPECTED_ACCOUNT_MODES.get(expected_environment),
                server=EXPECTED_SERVERS.get(expected_environment),
                schema_version=manifest.get("schema_version"),
            )
            catalogue_db.commit()
        except ArchiveObjectConflict as exc:
            raise HandoffError(f"archive conflict for snapshot {snapshot_id}: {exc}") from exc

    return PublishResult(
        snapshot_id=snapshot_id,
        status=status,
        sha256=digest,
        payload_bytes=len(raw),
        published_path=str(destination),
    )


def _publisher_lock(published_dir: Path):
    class Lock:
        def __enter__(self) -> None:
            lock_path = published_dir / ".snapshot-publisher.lock"
            self.fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                os.close(self.fd)
                raise HandoffError("another snapshot publisher is already running") from exc
            return None

        def __exit__(self, exc_type, exc, traceback) -> None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)

    return Lock()


def publish_once(
    handoff_dir: Path,
    published_dir: Path,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    expected_environment: str = EXPECTED_ENVIRONMENT,
    archive_root: Path | None = None,
) -> tuple[list[PublishResult], list[str]]:
    _require(handoff_dir.is_dir(), f"handoff directory does not exist: {handoff_dir}")
    published_dir.mkdir(parents=True, exist_ok=True)
    _require(published_dir.is_dir(), "published path is not a directory")
    validate_schema = load_schema_validator(schema_path)

    catalogue_db = None
    if archive_root is not None:
        from archive_catalogue import connect_catalogue
        catalogue_db = connect_catalogue(archive_root / "index.sqlite3")

    results: list[PublishResult] = []
    errors: list[str] = []
    try:
        with _publisher_lock(published_dir):
            for ready_path in sorted(handoff_dir.glob("*.ready.json")):
                try:
                    results.append(
                        publish_ready_manifest(
                            ready_path,
                            handoff_dir,
                            published_dir,
                            validate_schema,
                            expected_environment,
                            archive_root=archive_root,
                            catalogue_db=catalogue_db,
                        )
                    )
                except HandoffError as exc:
                    errors.append(f"{ready_path.name}: {exc}")
    finally:
        if catalogue_db is not None:
            catalogue_db.close()
    return results, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate closed XAUUSD MT5 handoffs and atomically publish immutable snapshots."
    )
    parser.add_argument("--handoff-dir", type=Path, required=True)
    parser.add_argument("--published-dir", type=Path, required=True)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA_PATH)
    parser.add_argument("--environment", choices=tuple(EXPECTED_SERVERS), default="LIVE")
    parser.add_argument(
        "--archive-root",
        type=Path,
        default=None,
        help="Optional archive root for content-addressed snapshot JSON registration in the SQLite catalogue",
    )
    args = parser.parse_args(argv)

    try:
        results, errors = publish_once(
            args.handoff_dir,
            args.published_dir,
            args.schema,
            args.environment,
            archive_root=args.archive_root,
        )
    except HandoffError as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, sort_keys=True))
        return 2

    for result in results:
        print(json.dumps({
            "snapshot_id": result.snapshot_id,
            "status": result.status,
            "sha256": result.sha256,
            "payload_bytes": result.payload_bytes,
            "published_path": result.published_path,
        }, sort_keys=True))

    summary = {
        "status": "failed" if errors else "ok",
        "published": sum(result.status == "published" for result in results),
        "already_published": sum(result.status == "already_published" for result in results),
        "errors": errors,
    }
    print(json.dumps(summary, sort_keys=True))
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
