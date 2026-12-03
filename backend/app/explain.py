"""匹配理由解释（成员3）。放在 backend/app/，与 engine.py 并列。

输入：demand（需求，见 03 §2.1）+ engine.match() 的返回值
输出：每个品类一段人话解释 + 一句总结

原则：
1. 默认用模板拼句子：不依赖大模型，数字全部来自引擎结果。
2. 传入 llm(prompt)->str 时，让大模型润色；润色结果出现"原文没有的数字"就丢弃，回退模板。
3. 任何异常都回退模板，保证演示稳定。
"""
from __future__ import annotations

import re
from typing import Callable, Optional


def _name(s: dict) -> str:
    # 演示数据里供应商用 supplierId（a、a2…）区分，没有 name 字段
    return str(s.get("supplierId") or s.get("name") or s.get("id", "?"))


def _facts(cat: str, ranked: list, required: str) -> dict:
    if not ranked:
        return {"category": cat, "empty": True}
    ok = [r for r in ranked if not r["excluded"]]
    bad = [r for r in ranked if r["excluded"]]
    f = {"category": cat, "required": required, "empty": False,
         "winner": None, "runner_up": None, "excluded": []}
    if ok:
        w = ok[0]["supply"]
        f["winner"] = {"id": w.get("id"), "name": _name(w), "price": w.get("price"),
                       "leadTime": w.get("leadTime"), "moq": w.get("moq"),
                       "score": ok[0]["score"], "reasons": ok[0]["reasons"]}
    if len(ok) > 1:
        r = ok[1]["supply"]
        f["runner_up"] = {"id": r.get("id"), "name": _name(r), "price": r.get("price"),
                          "leadTime": r.get("leadTime"), "score": ok[1]["score"]}
    for b in bad:
        s = b["supply"]
        f["excluded"].append({"id": s.get("id"), "name": _name(s), "specs": s.get("specs", "")})
    return f


def _money(x) -> str:
    try:
        x = float(x)
        return str(int(x)) if x == int(x) else f"{x:.2f}"
    except Exception:
        return str(x)


def template_text(f: dict) -> str:
    cat = f["category"]
    if f.get("empty"):
        return f"【{cat}】暂无供应商上架该品类。"
    w, r = f["winner"], f["runner_up"]
    req = f["required"]

    def excl_sentence(e):
        return f"{e['name']}（{e['id']}）规格不匹配（需求要求 {req}，其规格为 {e['specs']}），已排除。"

    if not w:
        return f"【{cat}】没有符合要求（{req}）的供应商。" + "".join(excl_sentence(e) for e in f["excluded"])

    parts = [f"【{cat}】推荐 {w['name']}（{w['id']}）：单价 {_money(w['price'])} 元，"
             f"交期 {w['leadTime']} 天，起订量 {w['moq']}。"]
    if any("偏长" in x for x in w["reasons"]):
        parts.append("注意：该供应商交期可能赶不上需求截止日。")
    if any("不满足" in x for x in w["reasons"]):
        parts.append("注意：需求数量低于其起订量。")
    if r:
        dp = float(r["price"]) - float(w["price"])
        dl = int(r["leadTime"]) - int(w["leadTime"])
        bits = []
        if dp > 0:
            bits.append(f"便宜 {_money(dp)} 元")
        elif dp < 0:
            bits.append(f"贵 {_money(-dp)} 元")
        if dl > 0:
            bits.append(f"交期短 {dl} 天")
        elif dl < 0:
            bits.append(f"交期长 {-dl} 天")
        head = f"与同样兼容的 {r['name']} 相比，"
        if bits:
            parts.append(head + "、".join(bits) + f"，综合得分更高（{w['score']} 对 {r['score']}）。")
        else:
            parts.append(f"与 {r['name']} 条件接近，综合得分更高（{w['score']} 对 {r['score']}）。")
    parts.extend(excl_sentence(e) for e in f["excluded"])
    return "".join(parts)


_NUM = re.compile(r"\d+(?:\.\d+)?")

LLM_PROMPT = """你是采购助手。把下面的【事实】改写成一段通顺自然的中文推荐理由，面向采购方。
要求：
1. 只能使用【事实】里出现的数字和名称，不得新增、修改或估算任何数字。
2. 保留：推荐谁、关键数据、与备选的对比、被排除的原因。
3. 不超过 120 个字，不要标题或序号，不要夸张。
4. 只输出改写后的一段话。

【事实】
{facts_text}
"""


def _polish(base: str, llm: Callable[[str], str]) -> str:
    out = (llm(LLM_PROMPT.format(facts_text=base)) or "").strip()
    if not out or len(out) > 240:
        return base
    if not set(_NUM.findall(out)).issubset(set(_NUM.findall(base))):
        return base
    return out


def explain_match(demand: dict, result: dict, llm: Optional[Callable[[str], str]] = None) -> dict:
    """返回 {"byCategory": {品类: {"text","source"}}, "summary": str}。
    source 为 "template" 或 "llm"。"""
    comps = demand.get("components", {})
    by_cat = {}
    for cat, ranked in result.get("matches_by_category", {}).items():
        f = _facts(cat, ranked, comps.get(cat, ""))
        base = template_text(f)
        text, source = base, "template"
        if llm is not None and f.get("winner"):
            try:
                p = _polish(base, llm)
                if p != base:
                    text, source = p, "llm"
            except Exception:
                pass
        by_cat[cat] = {"text": text, "source": source}

    n_all = len(result.get("matches_by_category", {}))
    n_rec = len(result.get("recommendedGroup", []))
    summary = f"共 {n_all} 个品类，其中 {n_rec} 个已找到推荐供应商。"
    if n_rec < n_all:
        summary += "其余品类暂无符合要求的供应商，建议放宽规格或联系更多供应商。"
    return {"byCategory": by_cat, "summary": summary}
