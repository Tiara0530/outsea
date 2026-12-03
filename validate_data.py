"""数据校验与覆盖报告。用法：python validate_data.py 目录路径

校验：主外键、来源标识、报价数量区间、币种、有效期、未知值、单位；
并独立重算评测用例（候选/排除/待询项/金额）与预期对照，最后输出覆盖报告。
示例数据与已核实数据分别统计。
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

CURRENCIES = {"CNY", "USD", "EUR"}
SOURCE_TYPES = {"public_profile", "authorized_quote", "fictional_sample"}
FILES = ["industry-profiles", "suppliers", "capabilities", "products", "offers", "price-history", "evidence", "eval-cases"]


def load(d):
    return {n: json.loads((Path(d) / (n + ".json")).read_text(encoding="utf-8")) for n in FILES}


def _date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def _resolve(root, path):
    """返回 (是否存在该键, 值)。键存在但为 None 表示“未知”，键不存在表示“不提供/不适用”。"""
    cur = root
    for p in path.split("."):
        if cur is None:          # 上级整体为 null：该能力“未知”，进入待询而不是淘汰
            return True, None
        if not isinstance(cur, dict) or p not in cur:
            return False, None
        cur = cur[p]
    return True, cur


def eval_cond(cond, root):
    found, val = _resolve(root, cond["field"])
    if not found:
        return "fail", "未提供该能力"
    if val is None:
        return "unknown", None
    if cond.get("unit"):
        _, unit = _resolve(root, cond["field"].rsplit(".", 1)[0] + ".unit")
        if unit != cond["unit"]:
            return "fail", f"单位不一致（{unit} ≠ {cond['unit']}）"
    op, tgt = cond["op"], cond["value"]
    ok = {"eq": lambda: val == tgt, "contains": lambda: tgt in val,
          "lte": lambda: val <= tgt, "gte": lambda: val >= tgt}[op]()
    return ("pass", None) if ok else ("fail", "不满足")


def eval_capability(cap, sup, conds):
    root = dict(cap)
    root["role"] = sup["role"]
    fails, unknown = [], []
    for c in conds:
        r, _ = eval_cond(c, root)
        if r == "fail":
            fails.append(c["label"])
        elif r == "unknown":
            unknown.append(c["label"])
    return ("fail" if fails else "unknown" if unknown else "pass"), fails, unknown


def _band(offer, phase, qty):
    for b in offer["quantityBand"]:
        if b["phase"] == phase and b["minQty"] <= qty and (b["maxQty"] is None or qty <= b["maxQty"]):
            return b
    return None


def recompute_amount(offer, phase, qty):
    b = _band(offer, phase, qty)
    if b is None:
        return None, None, None
    fees = sum(f["amount"] for f in offer["fees"] if f["appliesTo"] == phase and f["currency"] == offer["currency"])
    if b["price"] is None:
        return None, fees, None
    return b["price"], round(fees, 2), round(qty * b["price"] + fees, 2)


def validate(data_dir):
    D = load(data_dir)
    errors, warns = [], []
    err = errors.append
    prof = D["industry-profiles"]
    industries = {i["industryId"]: i for i in prof["industries"]}
    roles = {r["roleId"] for r in prof["roles"]}
    processes = {p["processId"] for i in prof["industries"] for p in i["processes"]}
    sups = {}
    caps = {}
    offers = {}
    ev_ids = set()
    products = {p["productId"] for p in D["products"]}

    # --- 唯一性 + 来源 ---
    def uniq(items, key, store, name):
        for it in items:
            if it[key] in store:
                err(f"{name} 重复 ID: {it[key]}")
            store[it[key]] = it
    uniq(D["suppliers"], "supplierId", sups, "supplier")
    uniq(D["capabilities"], "capabilityId", caps, "capability")
    uniq(D["offers"], "id", offers, "offer")
    for e in D["evidence"]:
        if e["evidenceId"] in ev_ids:
            err(f"evidence 重复 ID: {e['evidenceId']}")
        ev_ids.add(e["evidenceId"])

    def check_source(obj, where):
        st = obj.get("sourceType")
        if st not in SOURCE_TYPES:
            err(f"{where}: sourceType 无效 {st}")
        if not obj.get("sourceRef"):
            err(f"{where}: 缺少 sourceRef")
        if st == "fictional_sample" and obj.get("verifiedAt") not in (None,) and "verifiedAt" in obj:
            err(f"{where}: 虚构样例不应有核实日期")
        if st in ("public_profile", "authorized_quote") and "verifiedAt" in obj and not _date(obj.get("verifiedAt") or ""):
            err(f"{where}: 已核实来源必须有 verifiedAt 日期")

    for s in D["suppliers"]:
        w = f"supplier {s['supplierId']}"
        check_source(s, w)
        if s["role"] not in roles:
            err(f"{w}: 角色无效 {s['role']}")
        want = "sample" if s["sourceType"] == "fictional_sample" else "verified"
        if s["dataStatus"] != want:
            err(f"{w}: dataStatus 应为 {want}")
    for e in D["evidence"]:
        check_source(e, f"evidence {e['evidenceId']}")
        if e["supplierId"] not in sups:
            err(f"evidence {e['evidenceId']}: 供应商不存在")

    # --- 能力 ---
    for c in D["capabilities"]:
        w = f"capability {c['capabilityId']}"
        if c["supplierId"] not in sups:
            err(f"{w}: supplierId 不存在")
        for i in c["industryIds"]:
            if i not in industries:
                err(f"{w}: industryId 不存在 {i}")
        for p in c["processIds"]:
            if p not in processes:
                err(f"{w}: processId 不存在 {p}")
        for e in c["evidenceIds"]:
            if e not in ev_ids:
                err(f"{w}: evidenceId 不存在 {e}")
        if not c["evidenceIds"]:
            err(f"{w}: 每项能力必须有证据记录")
        # 未知值一致性
        nulls = {k for k in ("minBatch", "capacityPerPeriod", "sampleLeadDays", "productionLeadDays") if c[k] is None}
        nulls |= {"attributes." + k for k, v in c["attributes"].items() if v is None}
        if nulls != set(c["unknowns"]):
            err(f"{w}: unknowns 与空值不一致 {sorted(nulls)} vs {sorted(c['unknowns'])}")
        # 单位
        if c["minBatch"]:
            for i in c["industryIds"]:
                if i in industries and c["minBatch"]["unit"] not in industries[i]["allowedUnits"]:
                    err(f"{w}: 起订量单位 {c['minBatch']['unit']} 不在 {i} 允许单位内")
        if c["capacityPerPeriod"] and not c["capacityPerPeriod"].get("period"):
            err(f"{w}: 产能必须写明周期")
        for k in ("sampleLeadDays", "productionLeadDays"):
            if c[k] is not None and c[k] < 0:
                err(f"{w}: {k} 为负")
        # 属性必须在行业字段定义内
        for i in c["industryIds"]:
            if i in industries:
                keys = {f["key"] for f in industries[i]["fields"]}
                for k in c["attributes"]:
                    if k not in keys:
                        err(f"{w}: 属性 {k} 未在 {i} 字段说明中定义")
        sup = sups.get(c["supplierId"])
        if sup and (sup["sourceType"] == "fictional_sample") != (c["dataStatus"] == "sample"):
            err(f"{w}: dataStatus 与供应商来源不一致")

    # --- 报价 ---
    for o in D["offers"]:
        w = f"offer {o['id']}"
        check_source(o, w)
        if o["supplierId"] not in sups:
            err(f"{w}: supplierId 不存在")
        if o["productId"] not in products:
            err(f"{w}: productId 不存在")
        cap = caps.get(o["capabilityId"])
        if not cap:
            err(f"{w}: capabilityId 不存在")
        elif cap["supplierId"] != o["supplierId"]:
            err(f"{w}: 能力不属于该供应商")
        if o["currency"] not in CURRENCIES:
            err(f"{w}: 币种无效 {o['currency']}")
        vu = _date(o["validUntil"])
        if not vu:
            err(f"{w}: validUntil 格式无效")
        elif vu < date.today():
            warns.append(f"{w}: 报价已过期 {o['validUntil']}")
        if cap and cap["minBatch"] and o["moq"] != cap["minBatch"]["value"]:
            err(f"{w}: moq 与能力起订量不一致")
        for i in (cap["industryIds"] if cap else []):
            if o["unit"] not in industries[i]["allowedUnits"]:
                err(f"{w}: 计价单位 {o['unit']} 不在行业允许单位内")
        for f in o["fees"]:
            if f["currency"] != o["currency"]:
                err(f"{w}: 费用币种与报价不同 {f['type']}")
            if f["amount"] < 0:
                err(f"{w}: 费用为负")
        by_phase = defaultdict(list)
        for b in o["quantityBand"]:
            by_phase[b["phase"]].append(b)
            if b["minQty"] < 1 or (b["maxQty"] is not None and b["maxQty"] < b["minQty"]):
                err(f"{w}: 数量区间无效 {b}")
            if b["price"] is not None and b["price"] <= 0:
                err(f"{w}: 价格必须为正数或 null（待询价），不能为 0 或负数 {b}")
        for ph, bs in by_phase.items():
            bs.sort(key=lambda x: x["minQty"])
            for a, b in zip(bs, bs[1:]):
                if a["maxQty"] is None or a["maxQty"] >= b["minQty"]:
                    err(f"{w}: {ph} 数量区间重叠或未封口 {a} / {b}")
                elif a["maxQty"] + 1 != b["minQty"]:
                    warns.append(f"{w}: {ph} 数量区间有空档 {a['maxQty']}→{b['minQty']}")
        if "mass" in by_phase and by_phase["mass"][0]["minQty"] != o["moq"]:
            err(f"{w}: 量产最低档应等于 moq")

    # --- 历史报价 ---
    last = {}
    for h in sorted(D["price-history"], key=lambda x: x["quoteVersion"]):
        w = f"price-history {h['offerId']} v{h['quoteVersion']}"
        o = offers.get(h["offerId"])
        if not o:
            err(f"{w}: offer 不存在")
            continue
        if not _date(h["date"]):
            err(f"{w}: 日期无效")
        if h["currency"] != o["currency"]:
            err(f"{w}: 币种与报价不同")
        last[(h["offerId"], h["phase"], h["minQty"])] = h
    for (oid, ph, mn), h in last.items():
        band = next((b for b in offers[oid]["quantityBand"] if b["phase"] == ph and b["minQty"] == mn), None)
        if band is None:
            err(f"price-history {oid}: 找不到对应数量档 {mn}")
        elif band["price"] != h["price"]:
            err(f"price-history {oid}: 最新历史价 {h['price']} 与当前报价 {band['price']} 不一致")

    # 供应商缺失的能力已在上面报错，后续重算与统计跳过它们，避免校验脚本自身崩溃
    valid_caps = [c for c in D["capabilities"] if c["supplierId"] in sups]

    # --- 评测用例：独立重算 ---
    passed_cases = defaultdict(int)
    total_cases = 0
    candidate_sets = defaultdict(set)   # industryId -> capabilityIds
    for case in D["eval-cases"]["cases"]:
        cid = case["caseId"]
        total_cases += 1
        ok_before = len(errors)
        if case["type"] == "brief":
            pool = [c for c in valid_caps if case["industryId"] in c["industryIds"]]
            cand, excl, unk = set(), {}, {}
            for c in pool:
                r, fails, unknown = eval_capability(c, sups[c["supplierId"]], case["mustHave"])
                if r == "fail":
                    excl[c["capabilityId"]] = fails
                else:
                    cand.add(c["capabilityId"])
                    if unknown:
                        unk[c["capabilityId"]] = unknown
            if cand != set(case["expectedCandidates"]):
                err(f"{cid}: 候选不一致 算得 {sorted(cand)} 预期 {sorted(case['expectedCandidates'])}")
            if set(excl) != {x["capabilityId"] for x in case["expectedExcluded"]}:
                err(f"{cid}: 排除项不一致 算得 {sorted(excl)}")
            if {k: set(v) for k, v in unk.items()} != {k: set(v) for k, v in case["expectedUnknown"].items()}:
                err(f"{cid}: 待询项不一致 算得 {unk}")
            if len(cand) < 2:
                err(f"{cid}: 每个行业至少要有两家能比较的候选")
            if not case["expectedExcluded"]:
                err(f"{cid}: 缺少角色或工艺不符的反例")
            if len(case["inquiryExpectations"]) < 2:
                err(f"{cid}: 需要两份逐厂询价预期")
            for ie in case["inquiryExpectations"]:
                capc = next((c for c in pool if c["supplierId"] == ie["supplierId"]), None)
                if capc and capc["unknowns"] and "forbiddenClaims" not in ie and "capacityPerPeriod" in capc["unknowns"]:
                    err(f"{cid}: {ie['supplierId']} 产能未知，必须声明 forbiddenClaims（如“能够按期量产”）")
                if capc and capc["unknowns"] and not ie["toConfirm"]:
                    err(f"{cid}: {ie['supplierId']} 有未知项但 toConfirm 为空")
            for a in case["expectedAmounts"]:
                o = offers.get(a["offerId"])
                if not o:
                    err(f"{cid}: offer 不存在 {a['offerId']}")
                    continue
                price, fees, total = recompute_amount(o, a["phase"], a["qty"])
                if price != a["unitPrice"] or total != a["total"]:
                    err(f"{cid}: 金额不一致 {a['offerId']} {a['phase']} 算得 单价{price} 合计{total} 预期 单价{a['unitPrice']} 合计{a['total']}")
                if a["total"] is None and not a.get("note"):
                    err(f"{cid}: 待询价金额须写 note")
            candidate_sets[case["industryId"]] |= cand
        elif case["type"] == "retrieval":
            hits, suppliers_hit = 0, set()
            for q in case["queries"]:
                got = {c["capabilityId"] for c in valid_caps if q["industryId"] in c["industryIds"] and q["processId"] in c["processIds"]}
                if got != set(q["expectedCapabilityIds"]):
                    err(f"{cid}: 检索结果不一致 {q['industryId']} 算得 {sorted(got)}")
                hits += len(got)
                suppliers_hit |= {caps[x]["supplierId"] for x in got}
            if hits != case["expectedTotalHits"] or len(suppliers_hit) != case["expectedDistinctSuppliers"]:
                err(f"{cid}: 命中数/去重厂商数不一致 {hits}/{len(suppliers_hit)}")
        elif case["type"] == "bom":
            if case["status"] == "definition_missing":
                warns.append(f"{cid}: BOM 基准 ¥{case['expectedTotal']:,} 缺少定义，需向成员4确认组合")
                total_cases -= 1
                continue
            total = sum(i["unitPrice"] for i in case["items"]) * case["quantity"]
            if total != case["expectedTotal"]:
                err(f"{cid}: BOM 合计 {total} ≠ {case['expectedTotal']}")
        if len(errors) == ok_before:
            for ind in ([case["industryId"]] if "industryId" in case else []):
                passed_cases[ind] += 1

    # --- 覆盖报告：行业 × 工艺 × 角色 ---
    cov = defaultdict(lambda: {"verified": 0, "sample": 0, "comparable": 0, "pending": 0})
    for c in valid_caps:
        role = sups[c["supplierId"]]["role"]
        for i in c["industryIds"]:
            for p in c["processIds"]:
                row = cov[(i, p, role)]
                row["verified" if c["dataStatus"] == "verified" else "sample"] += 1
                row["pending"] += len(c["unknowns"])
                if c["capabilityId"] in candidate_sets[i]:
                    row["comparable"] += 1
    for o in D["offers"]:
        if any(b["price"] is None for b in o["quantityBand"]):
            c = caps.get(o["capabilityId"])
            if c is None or c["supplierId"] not in sups:
                continue
            for i in c["industryIds"]:
                for p in c["processIds"]:
                    cov[(i, p, sups[c["supplierId"]]["role"])]["pending"] += 1
    per_ind = defaultdict(set)
    for c in D["capabilities"]:
        for i in c["industryIds"]:
            per_ind[i].add(c["supplierId"])
    report = {
        "rows": [{"industryId": k[0], "processId": k[1], "role": k[2], **v} for k, v in sorted(cov.items())],
        "distinctSuppliers": len({c["supplierId"] for c in D["capabilities"]}),
        "perIndustrySupplierSum": sum(len(v) for v in per_ind.values()),
        "casesPassedByIndustry": dict(passed_cases),
        "verifiedSuppliers": sum(1 for s in D["suppliers"] if s["dataStatus"] == "verified"),
        "sampleSuppliers": sum(1 for s in D["suppliers"] if s["dataStatus"] == "sample"),
    }
    return errors, warns, report


def validate_public_catalog(file):
    catalog = json.loads(file.read_text(encoding="utf-8"))
    if not catalog.get("version") or not catalog.get("capabilities"):
        raise ValueError("目录需要版本号与至少一条能力")
    ids = set()
    coverage = defaultdict(int)
    for row in catalog["capabilities"]:
        id_ = row["id"]
        if id_ in ids:
            raise ValueError(f"能力编号重复：{id_}")
        if row["role"] not in {"oem", "manufacturer", "manufacturing_service", "distributor"}:
            raise ValueError(f"合作方式不明确：{id_}")
        if not all(row.get(field) for field in ("name", "industry", "unit", "products", "processes", "source")):
            raise ValueError(f"能力资料不完整：{id_}")
        url = urlsplit(row["sourceUrl"])
        if url.scheme != "https" or not url.hostname or url.username or not _date(row["sourceDate"]):
            raise ValueError(f"缺少有效的公开来源或查阅日期：{id_}")
        ids.add(id_)
        coverage[row["industry"]] += 1
    print(f"公开目录 {catalog['version']}，能力记录 {len(ids)} 条")
    for industry, count in sorted(coverage.items()):
        print(f"{industry}：{count} 条")


def main():
    parser = argparse.ArgumentParser(description="校验厂商数据目录")
    default = Path(__file__).resolve().parent / "frontend/public/demo/factory-directory.json"
    parser.add_argument("directory", nargs="?", type=Path, default=default, help="公开目录 JSON 或完整数据包目录")
    d = parser.parse_args().directory
    if d.suffix.lower() == ".json":
        try:
            validate_public_catalog(d)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            parser.exit(1, f"公开目录校验失败：{exc}\n")
        return
    missing = [name + ".json" for name in FILES if not (d / (name + ".json")).is_file()]
    if missing:
        parser.exit(1, f"目录 {d} 缺少以下数据文件：{', '.join(missing)}\n")
    errors, warns, rep = validate(d)
    print(f"目录版本：{load(d)['industry-profiles']['version']}")
    print(f"厂商：已核实 {rep['verifiedSuppliers']} 家｜示例 {rep['sampleSuppliers']} 家（分开统计）")
    print(f"去重后厂商 {rep['distinctSuppliers']} 家（按行业分别计数相加为 {rep['perIndustrySupplierSum']}，差值来自跨行业厂商）")
    print("\n行业 × 工艺 × 角色 覆盖：")
    print(f"{'行业':<14}{'工艺':<12}{'角色':<13}{'已核实':>4}{'示例':>4}{'可比候选':>6}{'待核实项':>6}")
    for r in rep["rows"]:
        print(f"{r['industryId']:<14}{r['processId']:<12}{r['role']:<13}{r['verified']:>6}{r['sample']:>6}{r['comparable']:>8}{r['pending']:>8}")
    print("\n跑通用例（按行业）：", rep["casesPassedByIndustry"])
    for w in warns:
        print("提示：", w)
    if errors:
        print(f"\n发现 {len(errors)} 个问题：")
        for e in errors:
            print(" -", e)
        sys.exit(1)
    print("\n校验通过")


if __name__ == "__main__":
    main()
