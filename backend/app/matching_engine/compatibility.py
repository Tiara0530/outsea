"""兼容性硬门槛（成员3 · AI 匹配引擎）。

两层判断：

1. **单项门槛** ``check()``：需求 ``components[category]`` 与供给 ``specs`` 比对。
   - ``strict``（默认）：需求 token 全部出现在供给 token 中，与接口规范 §5 一致。
   - ``smart``：先按归一化 token 判，再按结构化属性补判（功率向上兼容、接口写法
     差异），板型与接口冲突仍然直接排除。
2. **组合交叉门槛** ``cross_check()``：整机需要多部件时，检查被选中的部件之间是否
   自相矛盾（CPU 接口与主板接口、内存代与主板支持代）。两边都标注了属性才比较，
   任一侧未标注时不下结论，只作为待核实项返回。

不兼容一律 ``ok=False``，调用方必须排除该候选，不得靠扣分放过。
"""

from __future__ import annotations

from .normalize import (
    FORM_FACTORS,
    POWER_RE,
    SOCKET_RE,
    attributes,
    smart_tokens,
    strict_tokens,
)

__all__ = ["check", "cross_check", "CROSS_RULES"]

# 组合级规则：同一属性在两个品类上必须一致。可按行业目录扩展。
CROSS_RULES = (
    {
        "attr": "socket",
        "categories": ("CPU", "主板"),
        "label": "接口",
        "question": "CPU 与主板接口需一致，请确认两家供给的接口标注",
    },
    {
        "attr": "memoryGen",
        "categories": ("内存", "主板"),
        "label": "内存代",
        "question": "内存代与主板支持代需一致，请向主板厂确认支持的内存代",
    },
)


def _result(ok: bool, rule: str, missing=None, notes=None, gap: str = "") -> dict:
    return {
        "ok": ok,
        "rule": rule,
        "missing": list(missing or []),
        "notes": list(notes or []),
        "gap": gap,
    }


def check(required, specs, *, category: str = "", mode: str = "strict") -> dict:
    """判断单条供给是否通过兼容性硬门槛。

    返回 ``{"ok", "rule", "missing", "notes", "gap"}``：
    ``rule`` 说明判定依据，``missing`` 是未被满足的需求关键字，``gap`` 是给人看的
    一句话原因，``notes`` 记录 smart 模式放宽的依据。
    """
    if not str(required or "").strip():
        return _result(True, "no-requirement", notes=["该品类未给出规格要求"])

    req_strict, spec_strict = strict_tokens(required), strict_tokens(specs)
    if set(req_strict).issubset(set(spec_strict)):
        return _result(True, "token-subset")

    missing_strict = [t for t in req_strict if t not in set(spec_strict)]
    if mode != "smart":
        return _result(
            False,
            "token-subset",
            missing=missing_strict,
            gap=f"规格缺少 {' '.join(missing_strict)}",
        )

    req_tokens, spec_tokens = smart_tokens(required), smart_tokens(specs)
    spec_set = set(spec_tokens)
    missing = [t for t in req_tokens if t not in spec_set]
    if not missing:
        return _result(True, "normalized-token-subset", notes=["规格写法差异已归一"])

    req_attrs, spec_attrs = attributes(required), attributes(specs)
    notes: list[str] = []
    unresolved: list[str] = []
    for token in missing:
        if token in FORM_FACTORS:
            actual = spec_attrs.get("formFactor") or "未标注"
            return _result(
                False,
                "form-factor",
                missing=[token],
                gap=f"板型 {actual} 不满足 {token.upper()} 要求",
            )
        if SOCKET_RE.match(token):
            actual = spec_attrs.get("socket")
            if actual == token:
                notes.append(f"接口 {token.upper()} 写法不同但一致")
                continue
            return _result(
                False,
                "socket",
                missing=[token],
                gap=f"接口 {(actual or '未标注').upper()} 不匹配 {token.upper()}",
            )
        power = POWER_RE.match(token)
        if power:
            needed, actual = int(power.group(1)), spec_attrs.get("powerW")
            if actual is not None and actual >= needed:
                notes.append(f"功率 {actual}W 覆盖要求 {needed}W")
                continue
            return _result(
                False,
                "power",
                missing=[token],
                gap=f"功率 {actual if actual is not None else '未标注'}W 低于要求 {needed}W",
            )
        if token == str(req_attrs.get("memoryGen") or ""):
            actual = spec_attrs.get("memoryGen") or "未标注"
            return _result(
                False,
                "memory-gen",
                missing=[token],
                gap=f"内存代 {actual.upper()} 不满足 {token.upper()} 要求",
            )
        unresolved.append(token)

    if unresolved:
        return _result(
            False,
            "token-subset",
            missing=unresolved,
            gap=f"规格缺少 {' '.join(unresolved)}",
        )
    return _result(True, "attribute-rule", notes=notes)


def _attr(specs: str, name: str):
    """取属性；接口与内存代允许从芯片组推断（主板常只写 "ATX B760"）。"""
    attrs = attributes(specs)
    if name in attrs:
        return attrs[name]
    if name == "socket":
        return attrs.get("socket")
    if name == "memoryGen":
        return attrs.get("memGenFromChipset")
    return None


def cross_check(lines, *, mode: str = "strict") -> dict:
    """检查一个供应商组合内部的部件是否互相兼容。

    ``lines`` 为 ``[{"supplyId","category","specs",...}]``。返回
    ``{"conflicts": [...], "unverified": [...]}``：``conflicts`` 是必须修正的冲突，
    ``unverified`` 是因为一侧未标注属性而无法判定、需要向厂商确认的项。
    """
    by_category: dict[str, list[dict]] = {}
    for line in lines:
        by_category.setdefault(str(line.get("category", "")), []).append(line)

    conflicts: list[dict] = []
    unverified: list[dict] = []
    for rule in CROSS_RULES:
        left_cat, right_cat = rule["categories"]
        left, right = by_category.get(left_cat, []), by_category.get(right_cat, [])
        if not left or not right:
            continue
        for a in left:
            for b in right:
                ids = [a.get("supplyId") or a.get("id"), b.get("supplyId") or b.get("id")]
                va = _attr(a.get("specs", ""), rule["attr"])
                vb = _attr(b.get("specs", ""), rule["attr"])
                if va is None or vb is None:
                    unverified.append(
                        {
                            "attr": rule["attr"],
                            "label": rule["label"],
                            "supplyIds": ids,
                            "question": rule["question"],
                        }
                    )
                    continue
                if str(va).lower() != str(vb).lower():
                    conflicts.append(
                        {
                            "attr": rule["attr"],
                            "label": rule["label"],
                            "supplyIds": ids,
                            "message": (
                                f"{left_cat} {str(va).upper()} 与{right_cat} {str(vb).upper()} "
                                f"的{rule['label']}不一致"
                            ),
                        }
                    )
    # 未标注项按 (attr, supplyIds) 去重，避免同一组合重复追问
    seen = set()
    deduped = []
    for item in unverified:
        key = (item["attr"], tuple(item["supplyIds"]))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return {"conflicts": conflicts, "unverified": deduped}
