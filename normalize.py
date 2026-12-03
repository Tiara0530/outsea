"""规格文本归一化与属性抽取（成员3 · AI 匹配引擎）。

两套 token 口径：

* ``strict_tokens``：与 ``backend/app/engine.py`` 的 ``_compatible`` 逐字一致
  （``str(x).lower().split()``），保证 strict 模式下引擎输出与接口规范 §5 完全相同。
* ``smart_tokens``：NFKC 归一、统一分隔符、合并被空格拆开的型号（``lga 1700`` →
  ``lga1700``）、按同义词表折叠写法差异，只在 smart 模式下使用。

属性抽取只认有明确写法的字段，取不到就留空（未知值不猜测，交由待询问题处理）。
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "strict_tokens",
    "smart_tokens",
    "attributes",
    "FORM_FACTORS",
    "POWER_RE",
    "SOCKET_RE",
]

# 板型互不兼容：M-ATX 主板不能当作 ATX 使用，必须保持区分。
FORM_FACTORS = {"e-atx", "atx", "m-atx", "itx"}

_SYNONYMS = {
    "micro-atx": "m-atx",
    "microatx": "m-atx",
    "matx": "m-atx",
    "uatx": "m-atx",
    "mini-itx": "itx",
    "m-itx": "itx",
    "mitx": "itx",
    "eatx": "e-atx",
    "ddr-4": "ddr4",
    "ddr-5": "ddr5",
    "gb": "g",
}
# 品牌或渠道前缀不构成规格差异，smart 模式下忽略。
_NOISE = {"geforce", "nvidia", "amd", "intel", "radeon", "原厂", "全新", "现货"}

_SEP_RE = re.compile(r"[\s/,，、|；;]+")
_JOIN_SOCKET_RE = re.compile(r"\b(lga|am|sp|trx)\s+(\d{1,4})\b", re.I)
_JOIN_POWER_RE = re.compile(r"\b(\d{2,4})\s*w\b", re.I)
_JOIN_SIZE_RE = re.compile(r"\b(\d{1,3})\s*(g|gb|t|tb)\b", re.I)
# 显卡型号两种写法都要落到同一组 token：RTX4060 / RTX 4060 → ["rtx", "4060"]
_SPLIT_GPU_RE = re.compile(r"\b(rtx|gtx|rx)\s*(\d{3,4})\b", re.I)

POWER_RE = re.compile(r"^(\d{2,4})w$")
SOCKET_RE = re.compile(r"^(lga\d{3,4}|am[45]|sp[35]|trx\d{2,4})$")

# 芯片组 → CPU 接口。主板规格常只写芯片组（如 "ATX B760"），据此推断接口比留空更有用；
# 只收录有确定对应关系的型号，未收录的一律不推断。
CHIPSET_SOCKET = {
    "h610": "lga1700", "b660": "lga1700", "h670": "lga1700", "b760": "lga1700",
    "h770": "lga1700", "z690": "lga1700", "z790": "lga1700",
    "b460": "lga1200", "b560": "lga1200", "h510": "lga1200", "z590": "lga1200",
    "a620": "am5", "b650": "am5", "x670": "am5", "b650e": "am5", "x670e": "am5",
    "a520": "am4", "b550": "am4", "x570": "am4",
}
# 芯片组 → 支持的内存代（向下兼容的代际一并列出，取最新一代为主）。
CHIPSET_MEMORY = {
    "h610": "ddr4", "b660": "ddr4", "h670": "ddr4", "b760": "ddr5",
    "h770": "ddr5", "z690": "ddr5", "z790": "ddr5",
    "b460": "ddr4", "b560": "ddr4", "h510": "ddr4", "z590": "ddr4",
    "a620": "ddr5", "b650": "ddr5", "x670": "ddr5", "b650e": "ddr5", "x670e": "ddr5",
    "a520": "ddr4", "b550": "ddr4", "x570": "ddr4",
}
_MEM_GEN_RE = re.compile(r"^ddr[2345]$")
_SIZE_RE = re.compile(r"^(\d{1,3})(g|t)$")
_GPU_SUFFIXES = {"ti", "super", "xt", "xtx"}


def strict_tokens(text) -> list[str]:
    """接口规范 §5 的 token 口径：仅转小写 + 按空白切分。"""
    return str(text if text is not None else "").lower().split()


def smart_tokens(text) -> list[str]:
    """归一化 token：用于 smart 模式，消除写法差异但保留真实规格差异。"""
    raw = unicodedata.normalize("NFKC", str(text if text is not None else "")).lower()
    raw = _JOIN_SOCKET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}", raw)
    raw = _JOIN_POWER_RE.sub(lambda m: f"{m.group(1)}w", raw)
    raw = _JOIN_SIZE_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}", raw)
    raw = _SPLIT_GPU_RE.sub(lambda m: f"{m.group(1)} {m.group(2)}", raw)
    out: list[str] = []
    for piece in _SEP_RE.split(raw):
        token = piece.strip("()[]（）").strip()
        if not token:
            continue
        token = _SYNONYMS.get(token, token)
        if not token or token in _NOISE:
            continue
        if token not in out:
            out.append(token)
    return out


def attributes(text) -> dict:
    """抽取结构化属性：接口、板型、内存代、容量、功率、显卡型号。

    返回值只包含能从文字里读到的键，取不到的字段不出现（避免把未知当成 0）。
    """
    attrs: dict = {}
    tokens = smart_tokens(text)
    for index, token in enumerate(tokens):
        # 显卡型号归一后是相邻两个 token（"rtx" + "4060"）
        if token in {"rtx", "gtx", "rx"} and index + 1 < len(tokens) and tokens[index + 1].isdigit():
            attrs.setdefault("gpuSeries", token)
            attrs.setdefault("gpuModel", int(tokens[index + 1]))
            suffix = tokens[index + 2] if index + 2 < len(tokens) else ""
            if suffix in _GPU_SUFFIXES:
                attrs.setdefault("gpuSuffix", suffix)
    for token in tokens:
        if token in FORM_FACTORS:
            attrs.setdefault("formFactor", token)
            continue
        if SOCKET_RE.match(token):
            attrs.setdefault("socket", token)
            continue
        if _MEM_GEN_RE.match(token):
            attrs.setdefault("memoryGen", token)
            continue
        power = POWER_RE.match(token)
        if power:
            attrs.setdefault("powerW", int(power.group(1)))
            continue
        size = _SIZE_RE.match(token)
        if size:
            value = int(size.group(1))
            attrs.setdefault("capacityGB", value * 1024 if size.group(2) == "t" else value)
            continue
        if token in CHIPSET_SOCKET:
            attrs.setdefault("chipset", token)
            attrs.setdefault("socket", CHIPSET_SOCKET[token])
            attrs.setdefault("memGenFromChipset", CHIPSET_MEMORY[token])
    return attrs
