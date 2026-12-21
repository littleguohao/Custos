"""b1_return_concentration（v0.700）：0AMV 做多段与天龄、集中度读数、护栏与产物字段。"""

from __future__ import annotations

import json

import pytest

from custos.research import b1_return_concentration as bc
from custos.research import result_digest


def test_episodes_and_asof_age():
    regime = {
        "2024-01-02": "空头",
        "2024-01-03": "做多",
        "2024-01-04": "做多",
        "2024-01-05": "空头",
        "2024-01-08": "做多",
    }
    ep = bc.episodes(regime)
    assert ep == {"2024-01-03": (0, 1), "2024-01-04": (0, 2), "2024-01-08": (1, 1)}
    dates = sorted(regime)
    assert bc.asof_episode(ep, dates, "2024-01-04") == (0, 2)
    assert bc.asof_episode(ep, dates, "2024-01-06") is None  # as-of 最近一条是空头
    assert bc.asof_episode(ep, dates, "2024-01-09") == (1, 1)
    assert bc.asof_episode(ep, dates, "2023-12-29") is None


def _t(date, ret, ep=0, age=1):
    return {
        "date": date,
        "ret": ret,
        "ep": ep,
        "age": age,
        "open_end": False,
        "time_stop": False,
    }


def test_concentration_weeks_and_age_bins():
    trades = [_t("2024-01-02", 30.0, 0, 1), _t("2024-01-03", 10.0, 0, 2)]  # 同一周
    trades += [
        _t(f"2024-02-{d:02d}", -1.0, 1, 25) for d in (5, 12, 19, 26)
    ]  # 4 个不同周
    out = bc.concentration(trades)
    assert out["n"] == 6 and out["total"] == pytest.approx(36.0)
    w = out["weeks"]
    assert w["n_weeks"] == 5 and w["need_for_50pct"] == 1 and w["need_for_100pct"] == 1
    assert w["top10"][0]["week"] == "2024-01-01" and w["top10"][0]["n"] == 2
    assert w["share_negative_weeks"] == pytest.approx(0.8)
    assert out["episodes"]["n_episodes"] == 2 and out["episodes"]["need_for_50pct"] == 1
    bins = {b["age"]: b for b in out["age_bins"]}
    assert bins["1~3"]["n"] == 2 and bins["1~3"]["mean"] == pytest.approx(20.0)
    assert bins["21~60"]["n"] == 4 and bins["21~60"]["p_loss"] == pytest.approx(1.0)
    assert bc.concentration([]) == {"n": 0}


def _fake(args):
    regime = {"2010-03-01": "做多", "2010-03-02": "做多", "2023-05-04": "做多"}
    trades = {
        "mining_a": [
            {
                "code": "600001",
                "date": "2010-03-01",
                "ret": 5.0,
                "open_end": False,
                "time_stop": False,
            },
            {
                "code": "600001",
                "date": "2010-03-02",
                "ret": -2.0,
                "open_end": True,
                "time_stop": False,
            },
        ],
        "mining_b": [
            {
                "code": "600002",
                "date": "2023-05-04",
                "ret": 1.0,
                "open_end": False,
                "time_stop": False,
            }
        ],
    }
    return trades, regime


def test_run_shape_legacy_and_digest(tmp_path):
    args = bc.build_parser().parse_args(["--tag", "t"])
    args.cmdline = "b1_return_concentration test"
    rep = bc.run(args, trades_fn=_fake)
    a = rep["segments"]["mining_a"]
    assert (
        a["default"]["n"] == 2
        and a["legacy_drop_open_end"]["n"] == 1
        and a["n_open_end"] == 1
    )
    assert rep["max_hold"] == 200
    _, missing = result_digest.extract(
        "b1_concentration", json.loads(json.dumps(rep, default=str))
    )
    assert missing == []


def test_empty_guard(tmp_path):
    out = tmp_path / "x.json"
    rc = bc.main(
        ["--out", str(out)], trades_fn=lambda a: ({"mining_a": [], "mining_b": []}, {})
    )
    assert rc == 2 and not out.exists()
