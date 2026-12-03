"""可直接替换 ``backend/app/engine.py`` 的接入层（成员3 交给成员1）。

用法：把本文件内容复制为 ``backend/app/engine.py``（或在该文件里改成从此处 import）。
对后端而言行为不变：

* ``match(demand, supplies)`` 的返回体与原版逐字段一致（strict 模式，见
  ``ai-engine/tests/test_backend_parity.py``）；
* ``backend/matching.py`` 依赖的 ``WEIGHTS``、``_compatible``、``_days_until``、
  ``_normalize_higher_is_better``、``_raw``、``_reasons`` 仍然可用；
* 额外提供 ``match_report(demand, supplies)``，返回含组合方案、理由与待询问题的
  标准化 JSON，供新增的 ``sourcing-assistant`` 类接口透传，老接口不受影响。

引擎包默认通过 ``<repo>/ai-engine`` 目录定位，不需要 pip 安装；部署时若把 ai-engine
打进镜像的其他路径，设置环境变量 ``OUTSEA_AI_ENGINE_PATH`` 指向该目录即可。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _ensure_importable() -> None:
    candidates = []
    configured = os.getenv("OUTSEA_AI_ENGINE_PATH")
    if configured:
        candidates.append(Path(configured))
    here = Path(__file__).resolve()
    candidates.extend(parent / "ai-engine" for parent in here.parents)
    for candidate in candidates:
        if (candidate / "ai_engine" / "__init__.py").exists():
            if str(candidate) not in sys.path:
                sys.path.insert(0, str(candidate))
            return


try:  # pragma: no cover - 取决于部署布局
    import ai_engine  # noqa: F401
except ModuleNotFoundError:  # pragma: no cover
    _ensure_importable()

from ai_engine.compatibility import check as _check  # noqa: E402
from ai_engine.engine import match as _match_report  # noqa: E402
from ai_engine.engine import match_contract  # noqa: E402
from ai_engine.normalize import strict_tokens  # noqa: E402
from ai_engine.reasons import explain_match  # noqa: E402
from ai_engine.scoring import WEIGHTS, days_until, normalize_higher_is_better, raw_metrics  # noqa: E402

__all__ = [
    "WEIGHTS",
    "match",
    "match_report",
    "explain_match",
    "_compatible",
    "_days_until",
    "_normalize_higher_is_better",
    "_raw",
    "_reasons",
]

# 匹配模式：strict 与接口规范 §5 完全一致；改成 "smart" 会启用规格归一化与组合
# 交叉兼容判断，前者是当前默认，切换前请同步接口规范与前端预期。
MATCH_MODE = os.getenv("OUTSEA_MATCH_MODE", "strict")


def match(demand, supplies):
    """接口规范 §4.4：``{"matches_by_category": {...}, "recommendedGroup": [...]}``。"""
    return match_contract(demand, supplies, mode=MATCH_MODE)


def match_report(demand, supplies, *, llm=None):
    """标准化输出：契约字段 + ``plans`` / ``unmet`` / ``openQuestions`` / ``explanations``。"""
    return _match_report(demand, supplies, mode=MATCH_MODE, llm=llm)


# ---- 以下保留原 ``app/engine.py`` 的内部名，供 ``backend/matching.py`` 兼容层使用 ----

def _days_until(date_str):
    return days_until(date_str)


def _normalize_higher_is_better(vals):
    return normalize_higher_is_better(vals)


def _compatible(required, specs):
    return _check(required, specs, mode="strict")["ok"]


def _raw(demand, supply):
    metrics = raw_metrics(demand, supply)
    required = (demand.get("components") or {}).get(supply.get("category", ""), "")
    return {
        "cost_raw": metrics["cost_raw"],
        "profit_raw": metrics["profit_raw"],
        "efficiency": metrics["efficiency"],
        "compatible": _compatible(required, supply.get("specs", "")),
        "lead_ok": metrics["lead_ok"],
        "moq_ok": metrics["moq_ok"],
    }


def _reasons(s, r):
    return [
        "规格匹配",
        "交期" + ("满足" if r["lead_ok"] else "偏长"),
        "MOQ" + ("满足" if r["moq_ok"] else "不满足"),
        "单价" + str(s.get("price")),
    ]


assert strict_tokens("ATX B760") == ["atx", "b760"]  # 口径自检：token 切分未被改动
