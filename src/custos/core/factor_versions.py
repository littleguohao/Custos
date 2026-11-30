# -*- coding: utf-8 -*-
"""因子版本表（owner 2026-11-03，TODO #121 定义校准配套）。

单一来源 ``governance/contracts/FACTOR_VERSIONS.json``：每个因子模块（``core/factors/*.py`` 里声明
``FACTOR`` 的模块，键 = 模块名）与 ``b1_thresholds`` 一条 ``{version, source_digest, history}``。

- **version**：整数，从 1 起；**每升一次 = 判定语义变了一次**（owner 定）。
- **source_digest**：模块源码的规范化 AST 摘要（剔注释 / 空白 / docstring）。源码一变而版本没升 ⇒
  ``tests/test_factor_versions.py`` 红：语义变了就 ``--bump``，纯重构就 ``--refactor``（都要写原因）。
  局限：只覆盖本模块文件，被它调用的共用件（indicators 等）改动不在摘要里——改共用件时人工核对。
- **calibration_holdout_use**：用 holdout 期（≥2026-09-05）1800 结果做过定义校准的记录——这些因子
  在所记窗口内的 holdout 读数不再是独立证据（holdout 月报照抄此表）。

运行时只读（产物里写 ``versions()``）；改表只走 ``scripts/dev/factor_versions.py``。
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path
from typing import Any

from custos.core import code_freeze as _cf
from custos.core.paths import CONTRACTS_DIR
from custos.core.paths import read_json_or  # noqa: E402  v0.625 读 JSON 唯一写法

VERSIONS_FILE = CONTRACTS_DIR / "FACTOR_VERSIONS.json"
_CORE = Path(__file__).resolve().parent
_FACTORS = _CORE / "factors"
_SKIP = {"_template", "_util", "_shares", "__init__"}


#: 注册表外、但驱动 live 判定的检测器模块（按文件路径登记，不 import——本模块是 L0）
EXTRA_TRACKED = {
    # 持仓侧量价判定（放量中大阴 / 缩量小阴 / 两根中大阳 / 反转 K 等，驱动 b1_holding_state 信号）；
    # 🔄 v0.619 删 N 结构、v0.623 起趋势 / 箱体只作展示
    "technical_monitor": _CORE.parent
    / "pipeline"
    / "market_timing"
    / "technical_monitor.py",
}


def tracked_files() -> dict[str, Path]:
    """{因子名: 源文件}：声明了 FACTOR 的因子模块（AST 判，不 import）+ b1_thresholds + EXTRA_TRACKED。"""
    out: dict[str, Path] = {
        "b1_thresholds": _CORE / "b1_thresholds.py",
        **EXTRA_TRACKED,
    }
    for p in sorted(_FACTORS.glob("*.py")):
        if p.stem in _SKIP:
            continue
        tree = ast.parse(_cf.read_source(p))
        if any(
            isinstance(n, (ast.Assign, ast.AnnAssign))
            and any(
                isinstance(t, ast.Name) and t.id == "FACTOR"
                for t in (n.targets if isinstance(n, ast.Assign) else [n.target])
            )
            for n in tree.body
        ):
            out[p.stem] = p
    return out


class _StripDoc(ast.NodeTransformer):
    def _strip(self, node: Any) -> Any:
        self.generic_visit(node)
        body = getattr(node, "body", None)
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            node.body = body[1:] or [ast.Pass()]
        return node

    visit_Module = visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _strip


def _canon(node: object) -> str:
    """AST → 规范串：只列非空字段（None / 空列表一律省略），不依赖 ``ast.dump`` 的版本默认。

    为什么不用 ``ast.dump``：3.12+ 给 def/class 加了 ``type_params`` 字段（PEP 695），
    3.13 起 ``ast.dump`` 默认 ``show_empty=False`` 省略空列表与 None——同一份源码在
    3.11 / 3.12 / 3.13 得到三种 dump（v0.486 3.11 生成表、生产机 3.12 全红；v0.488 只剔
    type_params 后 3.13 仍全红）。自己序列化、统一省略空值，三版本逐字节一致。
    """
    if isinstance(node, ast.AST):
        parts = []
        for f in node._fields:
            v = getattr(node, f, None)
            if v is None or (isinstance(v, list) and not v):
                continue
            parts.append(f"{f}={_canon(v)}")
        return f"{type(node).__name__}({','.join(parts)})"
    if isinstance(node, list):
        return "[" + ",".join(_canon(x) for x in node) + "]"
    return repr(node)


def source_digest(path: Path) -> str:
    """规范化 AST 摘要：注释、空白、docstring 改动不影响；任何代码改动都会变。

    跨 Python 版本稳定（3.11 / 3.12 / 3.13 钉测同一期望值），口径见 ``_canon``。"""
    tree = _StripDoc().visit(ast.parse(_cf.read_source(path)))
    return hashlib.blake2b(_canon(tree).encode(), digest_size=10).hexdigest()


def load() -> dict[str, Any]:
    d = read_json_or(VERSIONS_FILE, {})
    return d if isinstance(d, dict) else {}


def versions() -> dict[str, int]:
    """{因子名: 版本号}（产物落盘用；表缺失 ⇒ 空 dict，不炸主链）。"""
    return {
        k: int(v.get("version", 0)) for k, v in (load().get("factors") or {}).items()
    }


def holdout_calibration_use() -> list[dict[str, Any]]:
    return list(load().get("calibration_holdout_use") or [])
