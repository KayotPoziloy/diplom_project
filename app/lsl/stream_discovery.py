from __future__ import annotations

from typing import Any


def list_lsl_streams(timeout: float = 2.0) -> list[dict[str, Any]]:
    try:
        import pylsl
    except ImportError:
        return []

    try:
        streams = pylsl.resolve_streams(wait_time=timeout)
    except Exception:
        return []

    return [_stream_to_dict(stream) for stream in streams]


def find_eeg_streams(timeout: float = 2.0) -> list[dict[str, Any]]:
    return [
        stream
        for stream in list_lsl_streams(timeout=timeout)
        if str(stream.get("type", "")).upper() == "EEG"
    ]


def _stream_to_dict(stream) -> dict[str, Any]:
    return {
        "name": _safe_call(stream.name, ""),
        "type": _safe_call(stream.type, ""),
        "channel_count": _safe_call(stream.channel_count, 0),
        "nominal_srate": _safe_call(stream.nominal_srate, 0.0),
        "source_id": _safe_call(stream.source_id, ""),
        "uid": _safe_call(stream.uid, ""),
    }


def _safe_call(func, fallback):
    try:
        return func()
    except Exception:
        return fallback
