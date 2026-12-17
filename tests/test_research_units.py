"""研究单元的结构约束。

`B1_BACKTEST_FINDINGS.md`（2456 行、按时间追加）2026-08-06 拆成 17 个单元。
拆分动机：同一主题的结论散落在十几处，而**后面的常常推翻前面的**
⇒ 按时间读会先读到已被作废的数字。

这份测试钉住三件事：①每个单元都有【主题/目标/结论】三段（这是拆分的组织原则）；
②每个单元都标了证据等级与状态（**没等级的结论就是猜测**）；
③README 主图覆盖全部单元，不许有孤儿文件。
"""

from __future__ import annotations

import pathlib
import re

import pytest

RESEARCH = pathlib.Path(__file__).resolve().parents[1] / "governance" / "research"
UNITS = sorted(p for p in RESEARCH.glob("R*.md") if p.name != "README.md")
LEVELS = {"L0", "L1", "L2", "L3", "L4"}


def test_units_exist():
    # 2026-08-13：+R18（优秀 B1 指纹证据层）；2026-08-21：+R19（技术分×收益终审）
    # 2026-08-23：+R20（赢家单因子富集画像）；2026-08-24：+R21（深水RSI gate 验证）
    # 2026-08-26：+R22（打分重构变体）+R23（QSX/DKX 过滤证伪）
    # 2026-08-28：+R24（打分体系严谨重建，预注册落档）
    # 2026-09-02：+R25（周线 QSX>DKS ∧ 日周 J 双低，预注册落档）
    # 2026-09-03：+R26（QG 叠加周线 B1，预注册落档）
    # 2026-09-06：+R27（标注因子家族×统一出场轴双窗对照，owner 问答驱动留证）
    # 2026-09-06：+R28（上下文维度×8 信号加值验证）
    # 2026-09-07：+R29（胜率稳定≥40%+盈亏比≥2.4 打分重建，预注册落档）
    # 2026-09-08：+R30（打分权重有界组合搜索，预注册落档）
    # 2026-09-08：+R31（QN 因子批 8 gate 入场加值验证，预注册落档）
    # 2026-09-10：+R32（LLM 进化引擎真实数据冒烟，v0.206）
    # 2026-09-14：+R33（QSX 排除态可移植回避条件，预注册落档）
    # 2026-09-14：+R34（打分系统进化 v1 新轴基因组，预注册落档 + 工具落地）
    # 2026-09-16：+R35（打分系统存在性检讨，元层反思开题）
    # 2026-09-16：+R36（完美 B1 正例监督式打分研究，预注册落档 + Phase 0 数据接入）
    # 2026-09-23：+R37（出场轴进化战役，预注册落档——出场基因组×战役壳）
    # 2026-10-08：+R39（因子×出场交互，预注册落档）+R40（0AMV 空头区间做多全栈，
    # 预注册落档）（R38 号被 live-only 出场回测化预留跳过）
    # 2026-10-09：+R41（持仓计划规则离线回放，预注册落档）+R42（打分→仓位分层，
    # 预注册落档）
    # 2026-10-14：+R43（0AMV 区间段板块与股票风格，预注册落档）
    # 2026-10-15：+R44（J 日最低价锚定止损宽度寻优，预注册落档）
    # 2026-10-15：+R45（空头区间 J<13 × 30% 仓位 × 出场网格，预注册落档）
    # 2026-10-16：+R46（V0 家族级配比，R36 配比路重开，预注册草案）
    # 2026-10-20：+R47（B1 出场浮盈保护：保本 × 移动止损，预注册草案）
    # 2026-10-21：+R48（B1 大单入场特征，右尾识别，预注册草案）
    # 2026-10-21：+R49（B1 高盈亏比交易逆向画像，探索）
    # 2026-10-23：+R50（≥20% 波段逆向匹配 B1 / QN，探索）
    # 2026-11-11：+R51（0AMV 状态机行为，探索）
    # 2026-11-17：+R52（owner 批语入场规则，预注册草案）
    # 2026-12-08：+R53（0AMV 两日合计 >4% 翻多 × B1 交易质量，预注册草案）
    # 2026-12-09：+R54（R53 判定段验证，预注册草案）
    # 2026-12-11：+R55（右侧入场 60 分钟 BBI + 底仓 / 加仓两段出场，预注册草案）
    # 2026-12-14：+R56（组合层：宽度 × 仓位方式 × 排序 × 0AMV 状态化仓位，预注册草案）
    # 2026-12-15：+R57（出场宽度按个股波动缩放，预注册草案）
    # 2026-12-17：+R58（日线入场 + 60 分钟 BBI 出场，预注册草案）
    assert len(UNITS) == 57, (
        f"预期 57 个研究单元，实际 {len(UNITS)}：{[p.name for p in UNITS]}"
    )


@pytest.mark.parametrize("path", UNITS, ids=lambda p: p.name)
class TestUnitStructure:
    def test_has_topic_goal_conclusion(self, path):
        """【主题：目标：结论】是拆分的组织原则，缺一段就退化成又一份日志。"""
        s = path.read_text(encoding="utf-8")
        for sec in ("## 主题", "## 目标", "## 结论"):
            assert sec in s, f"{path.name} 缺 {sec}"
        # 三段必须按序出现，且都在「证据与过程」之前
        i_t, i_g, i_c = s.index("## 主题"), s.index("## 目标"), s.index("## 结论")
        assert i_t < i_g < i_c, f"{path.name} 三段顺序不对"
        assert "## 证据与过程" in s, f"{path.name} 缺证据段"
        assert i_c < s.index("## 证据与过程"), (
            f"{path.name} 结论必须在证据之前（给人读的在前）"
        )

    def test_has_evidence_level(self, path):
        """**没有证据等级的结论就是猜测。** L3 及以下不得进 live。"""
        s = path.read_text(encoding="utf-8")
        m = re.search(r"\*\*证据等级\*\*：(L[0-4])", s)
        assert m, f"{path.name} 头部缺 **证据等级**：L0~L4"
        assert m.group(1) in LEVELS

    def test_has_state_and_deps(self, path):
        s = path.read_text(encoding="utf-8")
        assert "**状态**：" in s, f"{path.name} 缺状态标记"
        assert "**依赖**：" in s, f"{path.name} 缺依赖说明（主图靠它对账）"

    def test_conclusion_is_not_empty(self, path):
        """结论段不得是占位符——空结论比没有更糟，它看起来像有结论。"""
        s = path.read_text(encoding="utf-8")
        body = s[s.index("## 结论") + len("## 结论") : s.index("---\n\n## 证据与过程")]
        assert len(body.strip()) >= 80, (
            f"{path.name} 结论段过短（{len(body.strip())} 字）"
        )

    def test_linked_from_readme(self, path):
        """孤儿单元＝写了没人读。"""
        readme = (RESEARCH / "README.md").read_text(encoding="utf-8")
        assert path.name in readme, f"{path.name} 未在 README 主图/总账里出现"

    def test_header_conclusion_sync_when_judged(self, path):
        """#10（owner 方法论 review）：回填区出现「判毕」时，头部状态与结论段
        不得再写「待跑数」「待发令」——头尾脱节（R39 曾摆过一次：回填区判毕
        untested、头部还写「重跑待发令」）。后续阶段确需等待时换措辞
        （如「C5 终审单独终步」），别用这三个词。"""
        s = path.read_text(encoding="utf-8")
        body = s[s.index("## 证据与过程") :]
        if "判毕" not in body:
            return
        header = s[: s.index("## 主题")]
        concl = s[s.index("## 结论") : s.index("---\n\n## 证据与过程")]
        for bad in ("待跑数", "待发令", "重跑待发令"):
            assert bad not in header, f"{path.name} 已判毕但头部仍写「{bad}」"
            assert bad not in concl, f"{path.name} 已判毕但结论段仍写「{bad}」"


class TestReadmeIndex:
    def _readme(self):
        return (RESEARCH / "README.md").read_text(encoding="utf-8")

    def test_has_main_graph(self):
        s = self._readme()
        assert "```mermaid" in s, "主图是索引的核心，不能只有表格"
        assert "flowchart" in s

    def test_graph_marks_refutation(self):
        """**推翻关系必须在图上可见**——R11 推翻 R10 的可用性前提是当前最要紧的一条，
        若图上看不出来，读者会按顺序读完 R10 就以为有可用策略。"""
        s = self._readme()
        assert "==>" in s, "推翻关系要用粗箭头区别于普通依赖"
        assert "推翻" in s

    def test_defines_evidence_levels(self):
        s = self._readme()
        for lv in sorted(LEVELS):
            assert f"**{lv}**" in s, f"README 未定义 {lv}"

    def test_old_numbering_map_present(self):
        """旧编号（结论#N / §N）在正文里仍被引用，必须给对照表，否则读者查无此章。"""
        s = self._readme()
        assert "旧编号对照表" in s
        for old in ("结论#8", "结论#11", "§3"):
            assert old in s, f"对照表缺 {old}"

    def test_no_dead_link_to_split_source(self):
        """原文件已删（历史在 git），README 不得把它当活链接。"""
        s = self._readme()
        assert not (RESEARCH / "B1_BACKTEST_FINDINGS.md").exists()
        # 提到原文件是可以的（说明来历），但必须点明它在 git 历史里而非现存文件
        assert "B1_BACKTEST_FINDINGS" not in s or "git 历史" in s, (
            "提到原文件必须说明它已在 git 历史里，否则读者会去找一个不存在的文件"
        )


class TestNoStaleReferences:
    """全仓不得再有指向已删单文件的引用（拆分时改了 18 处）。"""

    def test_repo_has_no_findings_reference_outside_research(self):
        root = RESEARCH.parents[1]
        bad = []
        for p in root.rglob("*"):
            if p.suffix not in {".py", ".md", ".json", ".cmd"}:
                continue
            # 排除 research/ 目录（单元头部指向 git 历史是有意的）与本测试自身；
            # 另排除影子对照 worktree（#76① factor67_shadow/worktree_pre67 =
            # 钉死在迁移前 commit 的合法历史检出，其旧文档引用属历史内容，
            # 2026-09-16 生产机实测被误报）
            if (
                ".git" in p.parts
                or RESEARCH == p.parent
                or p.name == pathlib.Path(__file__).name
                or "worktree_pre67" in p.parts
            ):
                continue
            try:
                # v0.159：巨型数据产物（研究日志 bt_b1.json 1.7GB、artifacts/logs
                # 里的数百 MB 回测 JSON）跳过——读它们找引用既无意义又把测试打爆
                # （MemoryError，2026-08-31 实测峰值 8.8GB）。
                if p.stat().st_size > 5_000_000:
                    continue
                s = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for i, ln in enumerate(s.splitlines(), 1):
                if "B1_BACKTEST_FINDINGS" in ln:
                    bad.append(f"{p.relative_to(root)}:{i}")
        assert not bad, (
            "这些引用指向已拆分删除的文件，请改到具体单元：\n  " + "\n  ".join(bad)
        )


class TestRerunMarks:
    """结论不稳的单元必须**标出来**，且标记与索引不许脱节。

    2026-08-06 数据层 review 查出三件事波及已有结论：
    ① qlib `2021_2026` 是加法调整（收益放大 13~21%）已弃用；
    ② 2021 年后退市的票一只都没有 ⇒ 近期窗口无法去幸存者偏差；
    ③ 基准边际随样本量崩塌（R11）。
    受影响的单元头部带 `**重跑**：Pn`，README 有对应清单。

    为什么要用测试钉住：**结论不稳这件事最容易随时间被遗忘** ——
    半年后有人读 R4 会看到「✅ 成立 L4」就直接用，而不知道它的 OOS 资格还没重新取得。
    """

    PRI = ("P0", "P1", "P2")

    def _marked(self):
        out = {}
        for p in UNITS:
            s = p.read_text(encoding="utf-8")
            m = re.search(r"\*\*重跑\*\*：\*\*(P[0-2])\*\*", s)
            if m:
                out[p.name] = m.group(1)
        return out

    def test_expected_units_are_marked(self):
        """这些单元的结论依赖已失效的口径，必须带重跑标记。

        R4 于 2026-08-09 完成重跑（16 格 2×2 × 4 窗）后移出本集合——
        重取完成的单元应摘标记，而不是永久挂着。
        R9/R10 同日完成（s3000 已实现口径全扫描）；R1 量级随前置闭环重写；
        R2 于 2026-08-11 完成翻转归因分离（宇宙主因/源次因）。
        """
        want = {
            "R3_selection_discriminability_recall.md",
        }
        got = set(self._marked())
        assert want <= got, f"缺重跑标记：{sorted(want - got)}"

    def test_mark_has_reason_and_method(self):
        """只标「要重跑」没用——必须写清**为什么不稳**与**用什么口径重跑**。"""
        for name in self._marked():
            s = (RESEARCH / name).read_text(encoding="utf-8")
            assert "**重跑口径**：" in s, f"{name} 有重跑标记但没写重跑口径"

    def test_readme_lists_every_marked_unit(self):
        """标了却不在清单里 = 没人会去跑。"""
        readme = (RESEARCH / "README.md").read_text(encoding="utf-8")
        assert "重跑清单" in readme
        seg = readme[readme.index("重跑清单") :]
        for name in self._marked():
            assert name in seg, f"{name} 未列入 README 重跑清单"

    def test_p0_is_the_live_dependency(self):
        """P0 的定义是「live 正在依赖它」。

        R4（择时腿）曾是唯一 P0，2026-08-09 重跑完成后摘标记 ⇒ 当前 P0 为空。
        若哪天 P0 变多，说明有更多 live 决策建立在待重跑的结论上 —— 那是要立即处理的信号。
        """
        p0 = [k for k, v in self._marked().items() if v == "P0"]
        assert p0 == [], f"P0 集合变了：{p0}"

    def test_level_and_state_not_contradicting_mark(self):
        """带重跑标记的单元，**不许**同时宣称干净的 L4 + ✅成立 —— 那会误导读者。"""
        bad = []
        for name in self._marked():
            s = (RESEARCH / name).read_text(encoding="utf-8")
            head = s[: s.index("## 主题")]
            if re.search(r"\*\*证据等级\*\*：L4\s*　", head) and "**状态**：✅" in head:
                bad.append(name)
        assert not bad, f"这些单元的等级/状态与重跑标记自相矛盾：{bad}"


class TestStrategyDocsFlagUnstableNumbers:
    """策略层文档引用了研究量级数字，必须指向重跑清单。

    ⚠️ 这是**跨目录**的约束：research/ 的结论被推翻时，strategy/ 里抄过去的数字
    不会自动更新。2026-08-06 实查发现两处：
    `90_research_summary.md` 写「幸存者已部分去除(含退市 qlib)」（近期窗口其实没去除）、
    `01_swing_rules.md` 写「含退市跨年 OOS」（对 2021-08 后的窗口不成立）。
    """

    DOCS = (
        "governance/strategy/b1/90_regime_overview.md",
        "governance/strategy/b1/01_swing_rules.md",
    )

    @pytest.mark.parametrize("rel", DOCS)
    def test_points_to_rerun_list(self, rel):
        root = RESEARCH.parents[1]
        s = (root / rel).read_text(encoding="utf-8")
        assert "重跑清单" in s, f"{rel} 引用了研究量级但没指向重跑清单"

    @pytest.mark.parametrize("rel", DOCS)
    def test_no_stale_debias_claim(self, rel):
        """不得再声称近期窗口「含退市/已去偏」而不加限定。"""
        root = RESEARCH.parents[1]
        for i, ln in enumerate(
            (root / rel).read_text(encoding="utf-8").splitlines(), 1
        ):
            if "含退市" in ln and "⚠️" not in ln and "不成立" not in ln:
                assert "1999" in ln or "老 bundle" in ln or "qlib" not in ln, (
                    f"{rel}:{i} 无限定地声称含退市：{ln.strip()[:80]!r}"
                )


class TestSummaryTracksRerunState:
    """⚠️ 摘要页的「待重跑」标记必须与研究侧**重跑清单的实际状态**一致。

    2026-08-11 实测到的漂移（两个方向都出现过）：

    ① **说了已被证伪的事**：R4 把板块相位降级后，`90_research_summary` 与
       `b1/README` 仍写「板块相位 稳定加值」、价值排序仍把它排在选股之前（08-10 修）。
    ② **说「别信」而其实已经重新取得**：R1 量级 08-09 重取完成后，摘要页仍写
       「量级数字待重跑 / 量级数字勿引用」，并指着一组**已经不在本页**的旧数字
       （-46/-42/-31/-25 早已换成重跑口径）（08-11 修）。

    ⇒ 单元完成重跑后，凡在摘要页点名它「待重跑」的措辞都必须同步。
    """

    SUMMARY = "governance/strategy/b1/90_regime_overview.md"

    def _rerun_table(self) -> str:
        s = (RESEARCH / "README.md").read_text(encoding="utf-8")
        i = s.index("## ⚠️ 重跑清单")
        # ⚠️ 终止于**下一个任意级别的标题**（h2/h3/...都算）：清单后面紧跟的
        # 「### 三个根因」是 h3，只认 "\n## " 会让后续小节里带 [Rn] 的表格行
        # 静默混进两个桶（2026-08-11 评审指出的脆弱点）。
        m = re.search(r"\n#{2,6} ", s[i + 5 :])
        return s[i : i + 5 + m.start()] if m else s[i:]

    def _rows(self):
        """重跑清单的表格数据行：(状态列, 单元号)。表头/分隔行被剔除。

        ⚠️ 完成与否只看**状态列**（第一列 `~~**P0**~~ ✅` 的删除线），
        不看整行是否含 `~~` —— 待跑行的正文里出现删除线会被误判成已完成。
        """
        for ln in self._rerun_table().split("\n"):
            if not ln.startswith("|"):
                continue
            cells = [c.strip() for c in ln.split("|")]
            # cells[0] 是行首 "|" 前的空串；cells[1]=状态列，cells[2]=单元列
            if (
                len(cells) < 4
                or cells[1] in ("", "优先级")
                or set(cells[1]) <= set("-: ")
            ):
                continue
            m = re.search(r"\[(R\d+)\]", cells[2])
            if m:
                yield cells[1], m.group(1)

    def _done_units(self) -> set[str]:
        """重跑清单里状态列被删除线划掉（`~~P?~~ ✅`）的单元号。"""
        return {u for status, u in self._rows() if status.startswith("~~")}

    def _pending_units(self) -> set[str]:
        return {u for status, u in self._rows() if not status.startswith("~~")}

    def test_table_parses_into_both_buckets(self):
        """⚠️ 守卫自证：done 桶必须非空，否则下面的断言会**空转通过**。

        2026-09-10：重跑清单已全部闭环（R3 已于 2026-08-13 重算收尾）——按本断言
        原注释的指示（「全跑完了就把本条改成断言 done 全覆盖」）改为：done 非空且
        pending 必须为空。**若未来出现新的待跑单元，把本断言改回双桶非空**。
        """
        done, pending = self._done_units(), self._pending_units()
        assert done, "解析不出「已完成」单元 —— 重跑清单格式变了？"
        assert not pending, (
            f"重跑清单出现待跑单元：{pending} —— 若属实，把本断言改回双桶非空"
        )
        assert not (done & pending), f"同一单元既完成又待跑：{done & pending}"

    def test_summary_does_not_say_dont_cite_when_r1_is_done(self):
        """R1（量级）已重取时，摘要页不得再写「量级数字勿引用 / 量级待重跑」。

        这句话的代价是实的：它会让读者放弃使用**已经重新取得**的量级，
        转而去引用别处的旧数字。
        """
        if "R1" not in self._done_units():
            pytest.skip("R1 仍在重跑清单待跑区 —— 「勿引用」是正确的")
        s = (RESEARCH.parents[1] / self.SUMMARY).read_text(encoding="utf-8")
        for bad in ("量级数字勿引用", "量级数字待重跑", "量级待重跑", "量级待重估"):
            assert bad not in s, (
                f"R1 量级已重取，但摘要页仍写「{bad}」—— 请同步（见 R1「量级」节）"
            )

    def test_summary_still_points_at_pending_units(self):
        """⚠️ 仍有单元待重跑时，摘要页必须点名它们 —— 不能只说「见重跑清单」。

        点名的理由：摘要页第三节「已证伪/无价值」正建立在 R2 上，
        而 R2 是还没重跑的那个。读者要能在这一页看到「哪条结论还悬着」。
        """
        pending = self._pending_units()
        if not pending:
            pytest.skip("重跑清单已清空")
        s = (RESEARCH.parents[1] / self.SUMMARY).read_text(encoding="utf-8")
        # ⚠️ 带边界的匹配：子串 `u in s` 会让「R2」误中未来的「R20/R21」。
        missing = [u for u in pending if not re.search(rf"\b{u}\b", s)]
        assert not missing, (
            f"以下单元仍待重跑但摘要页未点名：{missing}；"
            f"摘要页的结论若依赖它们，读者无从知道哪条还悬着"
        )
