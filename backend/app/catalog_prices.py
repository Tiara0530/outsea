"""Extract published unit prices from the source text selected during discovery."""

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


CURRENCIES = {
    "US$": "USD", "US $": "USD", "USD": "USD", "CNY": "CNY", "RMB": "CNY", "人民币": "CNY", "元": "CNY",
    "EUR": "EUR", "€": "EUR", "GBP": "GBP", "£": "GBP", "JPY": "JPY", "HKD": "HKD",
    "CAD": "CAD", "AUD": "AUD", "$": None,
}
UNITS = {
    **dict.fromkeys(("piece", "pieces", "pc", "pcs", "each"), "piece"),
    **dict.fromkeys(("unit", "units"), "unit"),
    **dict.fromkeys(("set", "sets"), "set"),
    **dict.fromkeys(("board", "boards"), "board"),
    "件": "piece", "个": "piece", "片": "piece", "台": "unit", "套": "set", "块": "board",
}
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,6})?"
COUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)"
CURRENCY = "|".join(re.escape(value) for value in CURRENCIES)
UNIT = "|".join(sorted(UNITS, key=len, reverse=True))
RANGE = r"[-–—~～至]"
TIER = re.compile(
    rf"(?<![a-z0-9.,])(?P<start>>=|≥|at least\s+)?(?P<min>{COUNT})\s*"
    rf"(?:(?:{RANGE})\s*(?P<max>{COUNT})|(?P<plus>\+))?\s*(?P<unit>{UNIT})(?![a-z])",
    re.I,
)
MONEY = re.compile(
    rf"(?<![a-z0-9])(?P<currency>{CURRENCY})\s*(?P<low>{NUMBER})"
    rf"(?:\s*{RANGE}\s*(?:(?P<end_currency>{CURRENCY})\s*)?(?P<high>{NUMBER}))?(?!\d|[.,]\d)"
    rf"\s*(?:(?:/\s*|\bper\s+)(?P<unit>{UNIT})(?![a-z])|(?P<each>\beach\b))?",
    re.I,
)
YUAN = re.compile(rf"(?<![a-z0-9.,])(?P<low>{NUMBER})(?:\s*{RANGE}\s*(?P<high>{NUMBER}))?\s*元\s*/\s*(?P<unit>{UNIT})(?![a-z])", re.I)
TABLE_ROW = re.compile(rf"(?P<qty>{COUNT})\s*\|?\s*\$(?P<unit>{NUMBER})\s*\|?\s*\$(?P<total>{NUMBER})")
BULK_PRICE = re.compile(r"unit price|bulk|wholesale|\bFOB\b|批发|单价|阶梯价|出厂价", re.I)
EXCLUDED = re.compile(r"samples? (?:price|fee)|shipping fee|deposit|retail price|starting (?:at|from)|样品价|样品费|定金|零售价|运费|起价|起$", re.I)
MOQ_LABEL = r"\bMOQ\b|minimum order|min\.?\s+order|起订量?|起批量?"
PRICE_CONTEXT = re.compile(r"reference FOB price|FOB price|all prices are in|unit price|阶梯价|批发价|出厂价|单价", re.I)


def keep_price_evidence(excerpt):
    """Retain explicit price sections that follow a long product description."""
    head = excerpt[:2500]
    extra = []
    end = len(head)
    for label in PRICE_CONTEXT.finditer(excerpt, max(0, end - 250)):
        if len(extra) == 2:
            break
        if label.end() + 240 <= end:
            continue
        start = max(0, label.start() - 60)
        end = label.end() + 420
        extra.append(excerpt[start:end])
    return "\n\n".join([head, *extra])


def source_text(page):
    return page["title"] + " " + page["excerpt"]


def exact_excerpt(page, value):
    return isinstance(value, str) and 4 <= len(value) <= 300 and value.casefold() in source_text(page).casefold()


def decimal(value):
    return Decimal(value.replace(",", ""))


def price_terms(page, quote):
    """Return the published price and quantity bounds. Bounds can be unknown."""
    document = source_text(page)
    dollar = "USD" if re.search(r"prices? (?:are )?in USD|currency\s*:\s*USD|unit price\s*\(USD\)", document, re.I) else None
    table = TABLE_ROW.fullmatch(quote.strip().strip("|").strip()) if dollar and re.search(r"Unit Price.{0,45}Ext\.? Price", document, re.I) else None
    if table:
        qty, price, extended = (decimal(table[key]) for key in ("qty", "unit", "total"))
        if qty > 0 and 0 < price <= 1_000_000 and abs(qty * price - extended) <= Decimal("0.01"):
            return dollar, price, price, "piece", int(qty), int(qty)

    # Listings often publish a price adjacent to a range such as "100-999 Pieces US$5.00".
    prices = list(MONEY.finditer(quote)) + list(YUAN.finditer(quote))
    if len(prices) != 1:
        return None
    price = prices[0]
    fields = price.groupdict()
    currency = CURRENCIES.get((fields.get("currency") or "元").upper()) or dollar
    if not currency or (fields.get("end_currency") and CURRENCIES[fields["end_currency"].upper()] != currency):
        return None
    low, high = decimal(price["low"]), decimal(price["high"] or price["low"])
    if not 0 < low <= high <= 1_000_000:
        return None
    unit = fields.get("unit") or fields.get("each")
    tail = quote[:price.start()] + " " + quote[price.end():]
    tier = next(TIER.finditer(tail), None)
    if tier and re.search(MOQ_LABEL, tail, re.I):
        tier = None
    # Search snippets can return a row separately from its price-table heading.
    # Use only a nearby heading in the same source passage.
    section = next((part for part in document.split("\n\n") if quote.casefold() in part.casefold()), "")
    quote_start = section.casefold().find(quote.casefold())
    prefix = section[max(0, quote_start - 100):quote_start]
    if EXCLUDED.search(prefix) and not BULK_PRICE.search(quote):
        return None
    if not (BULK_PRICE.search(quote + " " + page["title"] + " " + prefix)
            or tier and (tier["max"] or tier["plus"] or tier["start"])):
        return None
    if tier:
        tier_unit = UNITS[tier["unit"].lower()]
        if unit and UNITS[unit.lower()] != tier_unit:
            return None
        minimum = int(decimal(tier["min"]))
        maximum = int(decimal(tier["max"])) if tier["max"] else (None if tier["plus"] or tier["start"] else minimum)
        if minimum <= 0 or maximum is not None and maximum < minimum:
            return None
        return currency, low, high, tier_unit, minimum, maximum
    if unit:
        return currency, low, high, UNITS[unit.lower()], None, None
    return None


def collect_prices(pages, entries, local, discovered):
    official = {row["id"]: (urlsplit(row.get("sourceUrl") or "").hostname or "").removeprefix("www.") for row in local}
    supplier_prices, market_prices = {}, []
    seen = set()
    if not isinstance(entries, list):
        return supplier_prices, market_prices
    for entry in entries[:10]:
        if not isinstance(entry, dict):
            continue
        index, spec, quote = (entry.get(key) for key in ("page", "spec", "quote"))
        if type(index) is not int or not 0 <= index < len(pages):
            continue
        page = pages[index]
        if not exact_excerpt(page, spec) or not exact_excerpt(page, quote) or EXCLUDED.search(quote):
            continue
        terms = price_terms(page, quote)
        if not terms or (page["url"], terms) in seen:
            continue
        seen.add((page["url"], terms))
        currency, low, high, unit, minimum, maximum = terms
        host = urlsplit(page["url"]).hostname.removeprefix("www.")
        candidate = entry.get("id")
        target = discovered.get(str(index))
        # A new lead must use the same listing. Directory matches must use their own website.
        supplier = target[0] if target and candidate == str(index) else candidate if isinstance(candidate, str) and official.get(candidate) == host else None
        record = {"currency": currency, "low": float(low), "high": float(high), "unit": unit,
                  "minQty": minimum, "maxQty": maximum, "spec": spec, "evidence": quote,
                  "exactSpec": entry.get("exactSpec") is True, "url": page["url"],
                  "checkedAt": datetime.now(timezone.utc).date().isoformat()}
        if supplier:
            supplier_prices.setdefault(supplier, []).append(record)
        else:
            market_prices.append(record)
    return supplier_prices, market_prices[:4]


def include_price_references(brief, candidate_ids, supplier_prices, market_prices):
    """Fill gaps with dated reference listings for recognized products."""
    path = Path(__file__).with_name("price_references.json")
    context = f"{brief.product} {brief.requirements}"
    for group in json.loads(path.read_text(encoding="utf-8")):
        name, *details = group["terms"]
        if brief.role not in group["roles"] or not re.search(name, brief.product, re.I):
            continue
        if not all(re.search(term, context, re.I) for term in details):
            continue
        for listing in group["listings"]:
            supplier = listing.get("supplier")
            if supplier in candidate_ids and supplier_prices.get(supplier):
                continue
            page = {"title": listing["spec"], "excerpt": listing["excerpt"], "url": listing["url"]}
            tiers = []
            for quote in listing["tiers"]:
                currency, low, high, unit, minimum, maximum = price_terms(page, quote)
                tiers.append({"currency": currency, "low": float(low), "high": float(high), "unit": unit,
                              "minQty": minimum, "maxQty": maximum, "spec": listing["spec"], "evidence": quote,
                              "exactSpec": False, "url": listing["url"], "checkedAt": listing["checkedAt"],
                              "orderMinimum": listing.get("orderMinimum"), "recorded": True})
            if supplier in candidate_ids:
                supplier_prices[supplier] = tiers
            elif not any(record["url"] == page["url"] for record in market_prices):
                quantity = brief.batchQty or 0
                best = next((tier for tier in tiers if tier["minQty"] is not None and tier["minQty"] <= quantity
                             and (tier["maxQty"] is None or quantity <= tier["maxQty"])), tiers[0])
                market_prices.append(best)
