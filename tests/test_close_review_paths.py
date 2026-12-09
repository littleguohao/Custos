"""TODO #137（v0.674）：收盘复盘按 base 取路径——不再手拼 ``base / "data"`` / ``base / "artifacts"``。"""

import ast
from pathlib import Path

from custos.core import paths

CLOSE_REVIEW = Path(paths.TOOLS) / "pipeline" / "close_review"


def test_close_review_never_joins_data_or_artifacts_literals():
    """close_review 包里不许出现以 data / artifacts 开头的路径字面量拼接（快照改道不跟随、文件名多处定义的来源）。"""
    bad = []
    for p in sorted(CLOSE_REVIEW.glob("*.py")):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
                for side in (n.left, n.right):
                    if isinstance(side, ast.Constant) and isinstance(side.value, str):
                        if side.value.replace("\\", "/").split("/")[0] in (
                            "data",
                            "artifacts",
                        ):
                            bad.append(f"{p.name}:{n.lineno} {side.value!r}")
    assert not bad, "改用 paths.data_dir / artifacts_dir：" + "；".join(bad)


def test_base_roots_follow_module_roots_for_project_base(monkeypatch, tmp_path):
    """项目根 ⇒ 读本模块当前 DATA / ARTIFACTS（快照 / 测试改道跟随）；其他 base ⇒ base 下的 data / artifacts。"""
    monkeypatch.setattr(paths, "DATA", tmp_path / "snap" / "data")
    monkeypatch.setattr(paths, "ARTIFACTS", tmp_path / "art")
    assert paths.data_dir() == paths.data_dir(paths.BASE) == tmp_path / "snap" / "data"
    assert paths.artifacts_dir(paths.BASE) == tmp_path / "art"
    assert paths.data_dir(tmp_path) == tmp_path / "data"
    assert paths.artifacts_dir(tmp_path) == tmp_path / "artifacts"


def test_file_name_helpers():
    t = Path("x") / "trades"
    assert paths.master_ledger_file(t) == t / "master_trade_ledger.csv"
    assert paths.position_confirmations_file(t) == t / "position_confirmations.json"
    assert paths.position_plans_file(t) == t / "position_plans.json"
    assert paths.plan_shadow_ledger_file(t) == t / "plan_shadow_observations.jsonl"
    assert (
        paths.trade_counterfactual_dir(Path("l")) == Path("l") / "trade_counterfactual"
    )
    assert paths.POSITION_PLANS_FILE == paths.TRADES_DIR / "position_plans.json"
    assert (
        paths.PLAN_SHADOW_LEDGER == paths.TRADES_DIR / "plan_shadow_observations.jsonl"
    )
