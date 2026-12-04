"""Sanitized, machine-readable observation of every sourcing model/search attempt.

The public sourcing flow writes one ``sourcing_event {json}`` log line per
upstream model attempt, upstream search attempt, and application-cache action.
Only whitelisted metadata is logged: request correlation id, phase, model,
prompt version/hash/size, HTTP status, failure reason, token counts and timing.
Order text, page bodies, credentials and full prompts are never logged.

The same module parses those lines back into an acceptance summary. The CLI in
``backend/scripts/sourcing_acceptance.py`` is a thin wrapper around
:func:`summarize_file`.

Accounting rules (DeepSeek official usage semantics):

* ``prompt_cache_hit_tokens`` / ``prompt_cache_miss_tokens`` are copied from the
  provider response and summed once per attempt. They are never derived from a
  local cache hit or from output tokens.
* Missing or malformed token counts stay ``unknown``; they are never recorded
  as ``0``.
* Provider-token cache, application evidence reuse and zero-model-call responses
  are reported separately.
* A complete cost figure is only produced when the caller supplies provider
  rates, a valid billing period, and every attempt has complete usage.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable
from uuid import uuid4

from .envelope import current_request_id

logger = logging.getLogger("uvicorn.error.sourcing")

EVENT_PREFIX = "sourcing_event "
SCHEMA = "outsea-sourcing-acceptance/v1"
PROMPT_VERSIONS = {
    "brief": "brief-v2",
    "public_directory": "public-directory-v3",
    "web_evidence": "web-evidence-v4",
    "catalog_rank": "catalog-rank-v2",
}
_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")


@dataclass(frozen=True)
class Usage:
    """Provider usage as reported by DeepSeek; absent values stay unknown."""

    state: str
    hit: int | None = None
    miss: int | None = None
    output: int | None = None


def safe_token(value: Any, default: str = "unknown") -> str:
    text = str(value)
    return text if _SAFE_TOKEN.fullmatch(text) else "invalid"


def prompt_metadata(instructions: str) -> tuple[str, int]:
    """Return a short hash of the stable instruction block and its size."""

    data = instructions.encode("utf-8", "replace")
    return hashlib.sha256(data).hexdigest()[:12], len(data)


def query_fingerprint(query: str) -> str:
    return hashlib.sha256(" ".join(query.split()).encode("utf-8", "replace")).hexdigest()[:12]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def parse_usage(payload: Any) -> Usage:
    """Classify official usage without inventing zeroes."""

    usage = payload.get("usage") if isinstance(payload, dict) else None
    if not isinstance(usage, dict):
        return Usage("missing")
    raw = {
        "hit": usage.get("prompt_cache_hit_tokens"),
        "miss": usage.get("prompt_cache_miss_tokens"),
        "output": usage.get("completion_tokens"),
    }
    values: dict[str, int | None] = {}
    invalid = False
    for key, value in raw.items():
        if value is None:
            values[key] = None
        elif type(value) is not int or value < 0:
            invalid = True
            values[key] = None
        else:
            values[key] = value
    prompt = usage.get("prompt_tokens")
    if prompt is not None:
        if type(prompt) is not int or prompt < 0:
            invalid = True
        elif values["hit"] is not None and values["miss"] is not None and prompt != values["hit"] + values["miss"]:
            invalid = True
    if invalid:
        return Usage("invalid")
    known = sum(value is not None for value in values.values())
    state = "complete" if known == 3 else "partial"
    return Usage(state, values["hit"], values["miss"], values["output"])


def _emit(event: dict) -> None:
    clean = {"id": uuid4().hex, "at": _now(), **event}
    line = json.dumps(clean, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    logger.info("%s%s", EVENT_PREFIX, line)


def _http_value(value: Any) -> int | str:
    return value if type(value) is int else "unknown"


def _int_or_unknown(value: Any) -> int | str:
    return value if type(value) is int else "unknown"


def record_model_attempt(
    *, phase: str, model: str, prompt_version: str, instructions: str, text: str,
    status: str, duration_ms: float, reason: str | None = None, http: int | None = None,
    request_id: str | None = None, usage: Usage | None = None, finish_reason: str | None = None,
) -> None:
    """Emit exactly one event for one upstream model attempt."""

    prompt_hash, prompt_bytes = prompt_metadata(instructions)
    usage = usage or Usage("missing")
    event = {
        "event": "model_attempt",
        "request": safe_token(request_id or current_request_id(), "-"),
        "phase": safe_token(phase),
        "model": safe_token(model),
        "prompt": safe_token(prompt_version),
        "promptHash": prompt_hash,
        "promptBytes": prompt_bytes + len(text.encode("utf-8", "replace")),
        "status": "ok" if status == "ok" else "failed",
        "http": _http_value(http),
        "durationMs": max(0, int(round(duration_ms))),
        "usage": usage.state,
        "finishReason": safe_token(finish_reason or "unknown"),
        "hit": _int_or_unknown(usage.hit),
        "miss": _int_or_unknown(usage.miss),
        "output": _int_or_unknown(usage.output),
    }
    if event["status"] == "failed":
        event["reason"] = safe_token(reason or "unknown")
    _emit(event)


def record_search_attempt(
    *, kind: str, query: str, cache: str, status: str, duration_ms: float,
    reason: str | None = None, http: int | None = None, results: int | None = None,
    request_id: str | None = None,
) -> None:
    """Emit one event for a search attempt or an application cache response."""

    event = {
        "event": "search_attempt",
        "request": safe_token(request_id or current_request_id(), "-"),
        "kind": safe_token(kind),
        "queryHash": query_fingerprint(query),
        "cache": cache if cache in {"miss", "hit", "wait"} else "miss",
        "status": "ok" if status == "ok" else "failed",
        "http": _http_value(http),
        "durationMs": max(0, int(round(duration_ms))),
        "results": _int_or_unknown(results),
    }
    if event["status"] == "failed":
        event["reason"] = safe_token(reason or "unknown")
    _emit(event)


def record_app_event(action: str, *, reason: str | None = None, duration_ms: float | None = None,
                     request_id: str | None = None) -> None:
    event = {
        "event": "app_cache",
        "request": safe_token(request_id or current_request_id(), "-"),
        "action": safe_token(action),
        "durationMs": max(0, int(round(duration_ms or 0))),
    }
    if reason:
        event["reason"] = safe_token(reason)
    _emit(event)


def record_source_pack(*, reused: int, sources: int, before_bytes: int, after_bytes: int) -> None:
    _emit({"event": "app_cache", "request": safe_token(current_request_id(), "-"),
           "action": "web_source_pack", "reused": reused, "sources": sources,
           "beforeBytes": before_bytes, "afterBytes": after_bytes})


def parse_event_line(line: str) -> dict | None:
    index = line.find(EVENT_PREFIX)
    if index < 0:
        return None
    try:
        event = json.loads(line[index + len(EVENT_PREFIX):].strip())
    except (ValueError, TypeError):
        return None
    return event if isinstance(event, dict) and isinstance(event.get("event"), str) else None


def events_from_lines(lines: Iterable[str]) -> list[dict]:
    events = []
    for line in lines:
        event = parse_event_line(line)
        if event is not None:
            events.append(event)
        elif EVENT_PREFIX in line:
            events.append({"event": "invalid_record"})
    return events


def events_from_file(path) -> list[dict]:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return events_from_lines(handle)


def _new_bucket() -> dict:
    return {
        "attempts": 0, "succeeded": 0, "failed": 0,
        "failures": Counter(), "usageStates": Counter(),
        "hitTokens": 0, "missTokens": 0, "outputTokens": 0,
        "measuredInputAttempts": 0, "knownOutputAttempts": 0,
        "durationMs": 0,
    }


def _add_model(bucket: dict, event: dict) -> None:
    bucket["attempts"] += 1
    if event.get("status") == "ok":
        bucket["succeeded"] += 1
    else:
        bucket["failed"] += 1
        bucket["failures"][str(event.get("reason") or "unknown")] += 1
    usage = event.get("usage") if event.get("usage") in {"complete", "partial", "missing", "invalid"} else "missing"
    counts = [event.get(key) for key in ("hit", "miss", "output")]
    if usage == "complete" and not all(type(value) is int and value >= 0 for value in counts):
        usage = "invalid"
    bucket["usageStates"][usage] += 1
    hit, miss, output = event.get("hit"), event.get("miss"), event.get("output")
    if type(hit) is int and type(miss) is int and hit >= 0 and miss >= 0 and usage not in {"invalid", "missing"}:
        bucket["hitTokens"] += hit
        bucket["missTokens"] += miss
        bucket["measuredInputAttempts"] += 1
    if type(output) is int and output >= 0 and usage not in {"invalid", "missing"}:
        bucket["outputTokens"] += output
        bucket["knownOutputAttempts"] += 1
    duration = event.get("durationMs")
    bucket["durationMs"] += duration if type(duration) is int and duration >= 0 else 0


def _finish_bucket(bucket: dict) -> dict:
    attempts = bucket["attempts"]
    input_tokens = bucket["hitTokens"] + bucket["missTokens"]
    return {
        "attempts": attempts,
        "succeeded": bucket["succeeded"],
        "failed": bucket["failed"],
        "failureReasons": dict(bucket["failures"]),
        "usageStates": {state: bucket["usageStates"][state]
                        for state in ("complete", "partial", "missing", "invalid")},
        "tokens": {
            "cacheHit": bucket["hitTokens"] if bucket["measuredInputAttempts"] else None,
            "cacheMiss": bucket["missTokens"] if bucket["measuredInputAttempts"] else None,
            "output": bucket["outputTokens"] if bucket["knownOutputAttempts"] else None,
            "weightedHitRatePct": round(100 * bucket["hitTokens"] / input_tokens, 2) if input_tokens else None,
            "measuredInputAttempts": bucket["measuredInputAttempts"],
            "knownOutputAttempts": bucket["knownOutputAttempts"],
        },
        "usageCoveragePct": round(100 * bucket["usageStates"]["complete"] / attempts, 2) if attempts else None,
        "tokenAccountingCoveragePct": round(100 * bucket["measuredInputAttempts"] / attempts, 2) if attempts else None,
        "durationMs": bucket["durationMs"],
        "averageDurationMs": round(bucket["durationMs"] / attempts, 1) if attempts else None,
    }


def _as_utc(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def _parse_period(period: Any) -> tuple[datetime, datetime] | None:
    if not isinstance(period, dict):
        return None
    start, end = _as_utc(period.get("start")), _as_utc(period.get("end"))
    if start is None or end is None or end <= start:
        return None
    return start, end


def _cost_summary(model: dict, search: dict, *, live: bool, pricing: dict | None,
                  period: dict | None, events: list[dict]) -> dict:
    rates = pricing if isinstance(pricing, dict) else {}
    reasons: list[str] = []
    if any(event.get("event") == "invalid_record" for event in events):
        reasons.append("malformed event records prevent complete accounting")
    if not live:
        reasons.append("records are not declared as a real paid run")
    if model["attempts"] == 0:
        reasons.append("no model attempts observed")
    incomplete = model["attempts"] - model["usageStates"]["complete"]
    if incomplete:
        reasons.append(f"usage missing or incomplete for {incomplete} model attempt(s)")
    parsed_period = _parse_period(period)
    if parsed_period is None:
        reasons.append("billing period missing or invalid")
    else:
        start, end = parsed_period
        missing_at = outside = 0
        for event in events:
            if event.get("event") not in {"model_attempt", "search_attempt"}:
                continue
            at = _as_utc(event.get("at"))
            if at is None:
                missing_at += 1
            elif not start <= at <= end:
                outside += 1
        if missing_at:
            reasons.append(f"{missing_at} provider event(s) missing timestamps")
        if outside:
            reasons.append(f"{outside} provider event(s) outside the billing period")
    for key, label in (("hit", "cache-hit input"), ("miss", "cache-miss input"),
                       ("output", "output"), ("currency", "currency")):
        if rates.get(key) in (None, ""):
            reasons.append(f"{label} price not supplied")
    if search["attempts"] and rates.get("search") in (None, ""):
        reasons.append("search unit price not supplied")
    model_names = {event.get("model") for event in events if event.get("event") == "model_attempt"}
    if model_names != {rates.get("model")}:
        reasons.append("prices are not bound to exactly the observed model")
    validity = _parse_period({"start": rates.get("validFrom"), "end": rates.get("validTo")})
    invalid_window = validity is None
    for event in events:
        if event.get("event") not in {"model_attempt", "search_attempt"}:
            continue
        at, duration = _as_utc(event.get("at")), event.get("durationMs")
        if at is None or type(duration) is not int or duration < 0 or validity is None:
            invalid_window = True
        elif not validity[0] <= at - timedelta(milliseconds=duration) <= at <= validity[1]:
            invalid_window = True
    if invalid_window:
        reasons.append("price validity is missing or does not cover the observations")
    if any(kind != "web" and bucket["attempts"] for kind, bucket in search["byKind"].items()):
        reasons.append("independent provider search prices are unknown")
    if search["failed"]:
        reasons.append("billing of failed search attempts is unknown")
    if reasons:
        return {"status": "unknown", "reasons": reasons}
    try:
        hit_rate, miss_rate = float(rates["hit"]), float(rates["miss"])
        output_rate = float(rates["output"])
        search_rate = float(rates.get("search") or 0)
        if any(not math.isfinite(rate) or rate < 0 for rate in (hit_rate, miss_rate, output_rate, search_rate)):
            raise ValueError
    except (TypeError, ValueError):
        return {"status": "unknown", "reasons": ["provider prices are not usable numbers"]}
    token_cost = (model["tokens"]["cacheHit"] * hit_rate
                  + model["tokens"]["cacheMiss"] * miss_rate
                  + model["tokens"]["output"] * output_rate) / 1_000_000
    search_cost = search["succeeded"] * search_rate
    return {
        "status": "computed",
        "currency": str(rates["currency"]),
        "total": round(token_cost + search_cost, 6),
        "tokenCost": round(token_cost, 6),
        "searchCost": round(search_cost, 6),
        "basis": {
            "pricesPerMillionTokens": {
                "cacheHit": hit_rate, "cacheMiss": miss_rate, "output": output_rate,
            },
            "searchUnitPrice": search_rate,
            "period": period,
            "note": "Operator-supplied model-specific rates valid for this period. Only successful upstream "
                    "web searches are priced; application cache reuse adds no charge.",
        },
    }


def summarize(events: list[dict], *, live: bool = False, pricing: dict | None = None,
              period: dict | None = None) -> dict:
    """Aggregate sanitized events without double counting or inventing zeroes."""

    seen = set()
    unique = []
    for event in events:
        if not isinstance(event, dict):
            continue
        ident = event.get("id")
        if isinstance(ident, str) and ident:
            if ident in seen:
                continue
            seen.add(ident)
        unique.append(event)
    events = unique
    model_bucket = _new_bucket()
    by_phase: dict[str, dict] = defaultdict(_new_bucket)
    by_model: dict[str, dict] = defaultdict(_new_bucket)
    by_prompt: dict[str, dict] = defaultdict(_new_bucket)
    by_request: dict[str, dict] = defaultdict(_new_bucket)
    model_requests: set[str] = set()
    request_ids: set[str] = set()

    search = {
        "attempts": 0, "succeeded": 0, "failed": 0, "cacheHits": 0, "cacheWaits": 0,
        "failures": Counter(), "durationMs": 0, "knownResultAttempts": 0, "results": 0,
        "byKind": defaultdict(lambda: {"attempts": 0, "failed": 0, "cacheHits": 0}),
    }
    app = Counter()
    web_packs = Counter()
    app_duration = 0

    for event in events:
        if not isinstance(event, dict):
            continue
        request = event.get("request")
        if isinstance(request, str) and request not in {"-", "unknown", "invalid"}:
            request_ids.add(request)
        kind = event.get("event")
        if kind == "model_attempt":
            _add_model(model_bucket, event)
            phase = safe_token(event.get("phase"))
            by_phase[phase] = by_phase.get(phase) or _new_bucket()
            _add_model(by_phase[phase], event)
            model_name = safe_token(event.get("model"))
            by_model[model_name] = by_model.get(model_name) or _new_bucket()
            _add_model(by_model[model_name], event)
            prompt = safe_token(event.get("prompt"))
            by_prompt[prompt] = by_prompt.get(prompt) or _new_bucket()
            _add_model(by_prompt[prompt], event)
            if isinstance(request, str) and request not in {"-", "unknown", "invalid"}:
                model_requests.add(request)
                _add_model(by_request[request], event)
        elif kind == "search_attempt":
            cache = event.get("cache") if event.get("cache") in {"miss", "hit", "wait"} else "miss"
            search_kind = safe_token(event.get("kind"))
            search["byKind"][search_kind] = search["byKind"].get(search_kind) or {
                "attempts": 0, "failed": 0, "cacheHits": 0}
            if cache == "miss":
                search["attempts"] += 1
                search["byKind"][search_kind]["attempts"] += 1
                if event.get("status") == "ok":
                    search["succeeded"] += 1
                else:
                    search["failed"] += 1
                    search["byKind"][search_kind]["failed"] += 1
                    search["failures"][str(event.get("reason") or "unknown")] += 1
                results = event.get("results")
                if type(results) is int and results >= 0:
                    search["knownResultAttempts"] += 1
                    search["results"] += results
            elif cache == "hit":
                search["cacheHits"] += 1
                search["byKind"][search_kind]["cacheHits"] += 1
            else:
                search["cacheWaits"] += 1
            duration = event.get("durationMs")
            search["durationMs"] += duration if type(duration) is int and duration >= 0 else 0
        elif kind == "app_cache":
            action = safe_token(event.get("action"))
            app[action] += 1
            if action == "web_source_pack":
                for key in ("sources", "reused", "beforeBytes", "afterBytes"):
                    value = event.get(key)
                    if type(value) is int and value >= 0:
                        web_packs[key] += value
            duration = event.get("durationMs")
            app_duration += duration if type(duration) is int and duration >= 0 else 0

    model = _finish_bucket(model_bucket)
    phases = {name: _finish_bucket(bucket) for name, bucket in sorted(by_phase.items())}
    models = {name: _finish_bucket(bucket) for name, bucket in sorted(by_model.items())}
    prompts = {name: _finish_bucket(bucket) for name, bucket in sorted(by_prompt.items())}
    evidence_reused = app.get("evidence_reused", 0)
    zero_model_requests = request_ids - model_requests
    all_at = sorted(at for at in (_as_utc(event.get("at")) for event in events) if at is not None)
    search_summary = {
        "attempts": search["attempts"],
        "succeeded": search["succeeded"],
        "failed": search["failed"],
        "failureReasons": dict(search["failures"]),
        "cacheHits": search["cacheHits"],
        "cacheWaits": search["cacheWaits"],
        "averageResultCount": (round(search["results"] / search["knownResultAttempts"], 2)
                               if search["knownResultAttempts"] else None),
        "durationMs": search["durationMs"],
        "byKind": {name: dict(bucket) for name, bucket in sorted(search["byKind"].items())},
    }
    provider_cache = {
        "metric": "DeepSeek usage.prompt_cache_hit_tokens / (hit + miss), token weighted",
        "cacheHitTokens": model["tokens"]["cacheHit"],
        "cacheMissTokens": model["tokens"]["cacheMiss"],
        "weightedHitRatePct": model["tokens"]["weightedHitRatePct"],
        "usageCoveragePct": model["usageCoveragePct"],
        "measuredInputAttempts": model["tokens"]["measuredInputAttempts"],
        "unknownInputAttempts": model["attempts"] - model["tokens"]["measuredInputAttempts"],
        "recordCoverageComplete": not any(event.get("event") == "invalid_record" for event in events),
    }
    verification_status = ("live-observed" if live and model["attempts"] else
                           "live-no-model-attempts" if live else "offline")
    summary = {
        "schema": SCHEMA,
        "verification": {
            "status": verification_status,
            "liveDeclared": bool(live),
            "message": ("Real provider usage observed in a run declared live."
                        if verification_status == "live-observed" else
                        "This summary is not proof of a real DeepSeek cache hit; offline or "
                        "declared-live criteria were not met."),
        },
        "window": {
            "events": len(events),
            "invalidRecords": sum(event.get("event") == "invalid_record" for event in events),
            "firstAt": all_at[0].isoformat() if all_at else None,
            "lastAt": all_at[-1].isoformat() if all_at else None,
            "phases": sorted(phases),
            "models": sorted(models),
            "promptVersions": sorted(prompts),
        },
        "requests": {
            "total": len(request_ids),
            "withModelAttempts": len(model_requests),
            "zeroModelCalls": len(zero_model_requests),
            "evidenceReused": evidence_reused,
        },
        "model": {**model, "byPhase": phases, "byModel": models, "byPrompt": prompts,
                  "byRequest": {request: _finish_bucket(bucket) for request, bucket in sorted(by_request.items())}},
        "providerTokenCache": provider_cache,
        "search": search_summary,
        "applicationCache": {
            "evidenceReused": evidence_reused,
            "evidenceRejected": app.get("evidence_rejected", 0),
            "snapshotsStored": app.get("snapshot_stored", 0),
            "webSearchHits": search["cacheHits"],
            "webSearchWaits": search["cacheWaits"],
            "webSourcePacks": {
                "requests": app["web_source_pack"],
                "sources": web_packs["sources"],
                "reusedSourceCards": web_packs["reused"],
                "originalSourceBytes": web_packs["beforeBytes"],
                "packedSourceBytes": web_packs["afterBytes"],
            },
            "durationMs": app_duration,
            "note": "Application reuse avoids requests; it is never provider prompt-cache usage.",
        },
        "zeroModelCalls": {
            "requests": len(zero_model_requests),
            "evidenceReuseRequests": evidence_reused,
            "note": "Zero-model responses are reported as application cache reuse, never as model inference.",
        },
        "targets": {
            "optimizationGoalPct": 80,
            "officialTokenCacheGoal": "80% weighted prompt-cache hit rate on real traffic",
            "note": "Offline tests must not be presented as real cache acceptance.",
        },
        "cost": _cost_summary(model, search_summary, live=live, pricing=pricing,
                              period=period, events=events),
    }
    return summary


def summarize_file(path, *, live: bool = False, pricing: dict | None = None,
                   period: dict | None = None) -> dict:
    return summarize(events_from_file(path), live=live, pricing=pricing, period=period)
