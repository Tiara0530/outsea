"""Read-only Zhihu search for procurement comparisons."""
import json
import re
import time
from html import unescape
from http.client import HTTPException, HTTPSConnection
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, Query

from ..config import Settings
from ..deps import get_current_user, get_settings, require_buyer
from ..envelope import APIError, ok
from ..models import User

router = APIRouter(prefix="/references", tags=["references"])


def _text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]+>", "", value)).split())


def _sources(payload, *, include_details=False):
    if not isinstance(payload, dict) or payload.get("Code") != 0:
        raise ValueError("search failed")
    data = payload.get("Data")
    if not isinstance(data, dict) or not isinstance(data.get("Items"), list):
        raise ValueError("invalid result")
    sources = []
    seen = set()
    for item in data["Items"]:
        if not isinstance(item, dict):
            continue
        url = item.get("Url")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        host = urlsplit(url).netloc.lower()
        title = _text(item.get("Title"))
        if host not in {"www.zhihu.com", "zhihu.com", "zhuanlan.zhihu.com"} or not title or url in seen:
            continue
        seen.add(url)
        source = {"title": title, "author": _text(item.get("AuthorName")),
                  "excerpt": _text(item.get("ContentText"))[:900 if include_details else 180], "url": url}
        created = item.get("CreateTime")
        if include_details and type(created) is int and 0 < created <= time.time():
            source["publishedAt"] = datetime.fromtimestamp(created, timezone.utc).date().isoformat()
        sources.append(source)
    return sources


@router.get("/zhihu")
def search_zhihu(q: str = Query(min_length=1, max_length=240), user: User = Depends(get_current_user),
                 settings: Settings = Depends(get_settings)):
    require_buyer(user)
    return ok(lookup_zhihu(q, settings))


def lookup_zhihu(q: str, settings: Settings, *, include_details=False) -> dict:
    if not settings.zhihu_access_secret:
        return {"status": "unconfigured", "sources": []}
    query = urlencode({"Query": q.strip(), "Count": 8 if include_details else 4})
    connection = HTTPSConnection("developer.zhihu.com", timeout=6)
    try:
        connection.request("GET", "/api/v1/content/zhihu_search?" + query, headers={
            "Authorization": "Bearer " + settings.zhihu_access_secret.get_secret_value(),
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        })
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("upstream unavailable")
        sources = _sources(json.loads(response.read(512_000)), include_details=include_details)
    except (HTTPException, OSError, ValueError) as exc:
        raise APIError(50001, "知乎检索暂不可用，可重试或到知乎搜索") from exc
    finally:
        connection.close()
    return {"status": "live", "sources": sources}
