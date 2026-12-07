"""0905 / 1700 共用的「美股重要动态」筛选与渲染（v0.640；v0.641 聚焦 AI 产业与 AI+）。

只消费当日已落盘的规范化新闻，不新增网络请求，不调用 LLM，不改变任何交易权限。

v0.641（owner 2026-12-02「美股主要关注 AI 相关的产业和 AI+ 相关的新闻」）：

- **AI 产业**：芯片 / 算力 / 存储 / 设备 / 云与大模型公司的消息（财报、指引、资本开支、产品、订单、
  出口管制、美股股价异动），以及有美国语境的 AI 政策与产业新闻；费城半导体指数异动也归此类；
- **AI+**：机器人、自动驾驶、AI 软件与应用，以及 AI 赋能的传统行业（v0.642，owner 2026-12-02）：
  医疗医药、生物、科学研究（物理 / 化学 / 材料 / 气象 / 核聚变）、能源与制造、金融、消费与传媒等。
  须标题同时有 AI 词与行业词，且有美国语境（美国 / 美企 / FDA 或名单里的美国公司）；
  AI 产业与 AI+ 有候选时各至少保留 1 条；核心 AI 公司业绩风险优先，不被保底替换；
- 背景各最多 1 条：标题带 AI / 芯片 / 科技股字样的「美股收盘」综述、美联储利率与通胀动态；
  超过 5 条时先让出美联储，不挤占 AI 条目。纯指数涨跌（纳指 / 标普 / 道指）不再单列，0905 第 3 节已有指数行情。
- **核心 AI 公司业绩风险**（v0.654）：标题或摘要出现营收 / 利润未达预期或目标时，绑定真实事件公司，
  与股价异动分开去重；同一事件跨时点合并，标题前显示事件标签，AI+ 保底只替换普通条目。
  v0.655：按短句判——「低于 / 未达…」与「预期 / 目标」在同一短句，营收 / 利润在同句或前一句；
  「收益率」不算业绩，句里有超预期 / 好于预期 / 担忧缓解不算；「美股收盘」综述不读摘要。

🔄 v0.640 的「科技巨头」按公司名后 20 字内出现单字「涨 / 跌」判定，郑商所苹果期货、A 股苹果 / 特斯拉概念股、
台股台积电、iPhone 涨价都会被选中；v0.641 起排除期货 / 概念股 / 产业链 / A 股港股台股等，股价异动须有美股语境。
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from custos.core.paths import CN_TZ, DATA, RSS_FILTER_CONFIG_FILE, read_json_or
from custos.core.runtime_guards import previous_confirmed_trading_day
from custos.datasource.news.cls_priority import cls_collection_issue, render_cls_article
from custos.datasource.news.industry_news import impact_narrative, industry_assessment

MAX_ITEMS = 5
#: 同一公司同类消息在此分钟数内算同一事件（跨源 / 改写标题都合并为一条）
DEDUPE_MINUTES = 30

#: AI 产业链公司：这些公司的消息都算 AI 产业（别名 → 规范名）
AI_CHAIN = {
    "英伟达": "英伟达",
    "黄仁勋": "英伟达",
    "AMD": "AMD",
    "苏姿丰": "AMD",
    "博通": "博通",
    "台积电": "台积电",
    "美光": "美光",
    "迈威尔": "迈威尔",
    "Marvell": "迈威尔",
    "Arm": "Arm",
    "高通": "高通",
    "英特尔": "英特尔",
    "超微电脑": "超微电脑",
    "戴尔": "戴尔",
    "甲骨文": "甲骨文",
    "CoreWeave": "CoreWeave",
    "OpenAI": "OpenAI",
    "奥特曼": "OpenAI",
    "Anthropic": "Anthropic",
    "xAI": "xAI",
    "阿斯麦": "阿斯麦",
    "ASML": "阿斯麦",
    "应用材料": "应用材料",
    "泛林": "泛林",
    "科磊": "科磊",
    "闪迪": "闪迪",
    "西部数据": "西部数据",
    "希捷": "希捷",
    "Vertiv": "Vertiv",
}
#: 平台巨头：业务不全是 AI，须标题带 AI 词或有股价异动才算（苹果只认 AI 词）
PLATFORMS = {
    "微软": "微软",
    "谷歌": "谷歌",
    "Alphabet": "谷歌",
    "亚马逊": "亚马逊",
    "AWS": "亚马逊",
    "Meta": "Meta",
    "苹果": "苹果",
}
#: AI+ 公司：机器人 / 自动驾驶 / AI 软件
AI_PLUS = {
    "特斯拉": "特斯拉",
    "Waymo": "Waymo",
    "Palantir": "Palantir",
    "Salesforce": "Salesforce",
    "ServiceNow": "ServiceNow",
    "Adobe": "Adobe",
    "Figure": "Figure",
}
#: 两地上市：股价异动须有美股语境（台股台积电、阿姆斯特丹阿斯麦不算）
DUAL_LISTED = {"台积电", "阿斯麦"}
#: AI 赋能的传统美企（v0.642）：标题须带 AI 词才算（别名 → (规范名, 默认领域)）
TRADITIONAL = {
    "礼来": ("礼来", "医疗医药"),
    "辉瑞": ("辉瑞", "医疗医药"),
    "默沙东": ("默沙东", "医疗医药"),
    "强生": ("强生", "医疗医药"),
    "艾伯维": ("艾伯维", "医疗医药"),
    "安进": ("安进", "医疗医药"),
    "联合健康": ("联合健康", "医疗医药"),
    "雅培": ("雅培", "医疗医药"),
    "美敦力": ("美敦力", "医疗医药"),
    "直觉外科": ("直觉外科", "医疗医药"),
    "Tempus": ("Tempus", "医疗医药"),
    "Recursion": ("Recursion", "生物"),
    "因美纳": ("因美纳", "生物"),
    "Illumina": ("因美纳", "生物"),
    "赛默飞": ("赛默飞", "生物"),
    "摩根大通": ("摩根大通", "金融"),
    "美国银行": ("美国银行", "金融"),
    "Visa": ("Visa", "金融"),
    "万事达": ("万事达", "金融"),
    "沃尔玛": ("沃尔玛", "消费与传媒"),
    "迪士尼": ("迪士尼", "消费与传媒"),
    "卡特彼勒": ("卡特彼勒", "能源与制造"),
    "通用电气": ("通用电气", "能源与制造"),
    "霍尼韦尔": ("霍尼韦尔", "能源与制造"),
    "波音": ("波音", "能源与制造"),
    "埃克森美孚": ("埃克森美孚", "能源与制造"),
    "洛克希德": ("洛克希德", "能源与制造"),
}
#: AI+ 领域（按顺序取第一个命中的）；机器人 / 自动驾驶 / AI 软件本身即 AI+，其余须同时有 AI 词
AI_PLUS_DOMAINS: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    (
        "机器人与自动驾驶",
        re.compile(
            r"机器人|具身|物理AI|自动驾驶|智能驾驶|无人驾驶|Robotaxi|FSD|Optimus"
        ),
        False,
    ),
    (
        "医疗医药",
        re.compile(
            r"医疗|医药|制药|药企|药物|新药|创新药|临床|诊断|影像|病理|医院|医生|患者|手术|FDA"
        ),
        True,
    ),
    ("生物", re.compile(r"生物|基因|蛋白质?|细胞|抗体|测序|分子"), True),
    (
        "科学研究",
        re.compile(r"物理|化学|材料|数学|气象|天气|核聚变|科研|科学发现|实验室|量子"),
        True,
    ),
    (
        "能源与制造",
        re.compile(
            r"能源|电力|电网|核电|石油|制造|工业|工厂|汽车|航空|航天|矿业|农业|国防"
        ),
        True,
    ),
    ("金融", re.compile(r"金融|银行|保险|投顾|支付|交易所"), True),
    ("消费与传媒", re.compile(r"零售|电商|广告|游戏|影视|传媒|教育|法律|招聘"), True),
    (
        "AI 软件",
        re.compile(
            r"智能体|Agent|AI应用|AI 应用|AI眼镜|AI手机|AI PC|软件|编程|Copilot"
        ),
        False,
    ),
)
#: AI 基建词：与能源 / 电力同时出现时归 AI 产业（算力配套），不归 AI+
AI_INFRA = re.compile(r"数据中心|算力|GPU|芯片|服务器|液冷")
#: 「AI 赋能」须有的 AI 词（比 AI_TERMS 严：不含芯片 / 存储 / 机器人这类产业词）
AI_CORE = re.compile(
    r"(?<![A-Za-z])AI(?![A-Za-z])|人工智能|大模型|生成式|机器学习|深度学习|智能体|ChatGPT|GPT|Gemini|Claude|Copilot"
)

#: AI+ 里业务不全是 AI 的：须标题带 AI / AI+ 词或有股价异动（特斯拉销量、价格新闻不算）
PLUS_NEEDS_AI = {"特斯拉"}
#: 股价异动也不算、只认 AI 词的
AI_WORD_ONLY = {"苹果"}
BELLWETHERS = {
    "英伟达",
    "台积电",
    "博通",
    "微软",
    "谷歌",
    "亚马逊",
    "Meta",
    "OpenAI",
    "特斯拉",
}

AI_TERMS = re.compile(
    r"(?<![A-Za-z])AI(?![A-Za-z])|人工智能|大模型|生成式|算力|GPU|数据中心|智能体|HBM|芯片|半导体|存储|"
    r"云计算|资本开支|机器人|自动驾驶|Robotaxi|FSD|Optimus|科技股"
)
AI_PLUS_TERMS = re.compile(
    r"机器人|自动驾驶|智能驾驶|Robotaxi|FSD|Optimus|智能体|Agent|AI应用|AI 应用|AI医疗|AI眼镜|AI手机|AI PC|软件"
)
#: 美国语境（无公司名的 AI 新闻须有其一，防止国内 AI 新闻混入美股节）
US_CONTEXT = re.compile(
    r"美股|美国|美企|白宫|华尔街|硅谷|纳斯达克|纽交所|费城半导体|FDA|美国食品药品监督管理局"
)
#: 美股股价语境（两地上市公司的股价异动须有其一）
US_QUOTE_CONTEXT = re.compile(r"美股|盘前|盘后|夜盘|ADR|纳斯达克|纽交所")
#: 经营数字：标题里有这些词时，涨跌说的是销量 / 价格等，不是股价
BUSINESS = re.compile(
    r"销量|交付|出货|营收|收入|利润|产量|价格|售价|涨价|降价|订单|份额"
)
#: 股价动作：不用单字「涨 / 跌」——「涨价」「下跌风险」等会误配
MOVE = re.compile(
    r"收涨|收跌|大涨|大跌|暴涨|暴跌|飙升|跳水|走高|走低|拉升|跌破|创(?:历史)?新高|创新低|上涨|下跌|"
    r"涨幅|跌幅|[涨跌](?:超|近|逾|约)?\s*\d"
)
MOVE_PCT = re.compile(
    r"(?:[涨跌](?:超|近|逾|约|幅)?|飙升|暴涨|暴跌|大涨|大跌|跳水|上涨|下跌|收涨|收跌|走高|走低)"
    r"(?:扩大至|收窄至|达)?\s*(\d+(?:\.\d+)?)\s*%"
)
#: 不属于美股 AI 动态：期货（含郑商所苹果）、A 股 / 港股 / 台股及其概念股、基金产品、券商目标价评级
EXCLUDE = re.compile(
    r"期货|概念股|概念板块|产业链|供应链(?:公司|个股|概念|板块|标的|走强|走弱|拉升|大涨|涨停)|A股|港股|台股|沪指|深成指|创业板|科创板|恒生|恒指|日经|韩国综合|"
    r"KOSPI|ETF|标普中国|中概股|金龙指数|目标价|评级|唱多|唱空"
)
EVENT_GROUPS = (
    ("业绩", re.compile(r"财报|业绩|营收|收入|利润|指引|资本开支"), 15.0),
    (
        "政策",
        re.compile(r"出口管制|禁令|制裁|关税|许可证|商务部|白宫|反垄断|调查|诉讼|起诉"),
        10.0,
    ),
    (
        "产品与交易",
        re.compile(
            r"发布|推出|亮相|获批|批准|临床|突破|订单|合作|签约|协议|收购|并购|融资|投资|估值|上市|量产|交付|扩产|裁员"
        ),
        8.0,
    ),
)
FED_TERMS = re.compile(
    r"加息|降息|利率|通胀|CPI|PCE|非农|就业|缩表|货币政策|点阵图|议息"
)

#: 核心 AI 公司业绩风险：标题没有公司名时，也从摘要提取这一特定事件；不做泛化摘要分类。
EARNINGS_MISS_KIND = "业绩风险"
EARNINGS_MISS_SCORE = 95.0
EARNINGS_METRIC = re.compile(
    r"营收|收入|利润|盈利|净利润|收益(?!率)|EBITDA", re.IGNORECASE
)  # v0.655：收益率（美债 / 回报）不是业绩
EARNINGS_MISS = re.compile(
    r"未达|不及|低于|逊于|弱于|差于|落后|低(?=了|约|近|超|逾|\d)"
)
EARNINGS_TARGET = re.compile(r"预期|目标|指引")
#: v0.655：反方向说法——业绩好于预期，或「低于预期的担忧」已缓解
EARNINGS_BEAT = re.compile(
    r"超出|超过|好于|高于|优于|超预期|(?:担忧|忧虑|顾虑)(?:缓解|消退|减轻|打消)"
)
_CLAUSE_SPLIT = re.compile(r"[，,：:]")


def _entity_mentions(text: str) -> list[tuple[int, str, str]]:
    """文本里出现的 (位置, 分组, 规范名)；供普通分类与公司级事件切片共用。"""
    hits = []
    trad = {a: n for a, (n, _d) in TRADITIONAL.items()}
    for table, group in (
        (AI_CHAIN, "chain"),
        (PLATFORMS, "platform"),
        (AI_PLUS, "plus"),
        (trad, "trad"),
    ):
        for alias, name in table.items():
            for m in re.finditer(
                r"(?<![A-Za-z])" + re.escape(alias) + r"(?![A-Za-z])"
                if alias.isascii()
                else re.escape(alias),
                text,
            ):
                hits.append((m.start(), group, name))
    return sorted(hits)


def _entities(title: str) -> list[tuple[str, str]]:
    """标题里出现的 (分组, 规范名)，按出现位置排序；分组 ∈ chain / platform / plus / trad。"""
    return [(g, n) for _, g, n in _entity_mentions(title)]


def _core_ai_earnings_miss(title: str, summary: str) -> str | None:
    """识别核心 AI 公司营收／利润不达预期，返回规范公司名。

    只在这一个特定事件上使用摘要。每个公司名只检查到下一个公司名之前的文本，
    避免「甲骨文因 OpenAI 营收失速下跌」误归甲骨文，也避免汇编摘要跨事件串扰。
    v0.655 按短句判（逗号 / 冒号切开）：「低于 / 未达…」与「预期 / 目标」须在同一短句，营收 / 利润在该句或前一句
    （「年化营收 500 亿，较内部预期低了近 20%」）；该句有超预期 / 担忧缓解不算，前一句有超预期就不借它的营收。
    🔄 v0.654 三类词在整段里各自出现即算：「美债收益率低于预期」「收入超出预期，此前担忧指引低于目标」「低于预期的担忧缓解」都被判成业绩风险。
    """
    for sentence in re.split(r"[。；！？\n]+", f"{title}。{summary}"):
        mentions = [
            (pos, name)
            for pos, _group, name in _entity_mentions(sentence)
            if name in BELLWETHERS
        ]
        for i, (pos, name) in enumerate(mentions):
            end = mentions[i + 1][0] if i + 1 < len(mentions) else len(sentence)
            clauses = _CLAUSE_SPLIT.split(sentence[pos:end])
            for k, clause in enumerate(clauses):
                if not (
                    EARNINGS_MISS.search(clause) and EARNINGS_TARGET.search(clause)
                ):
                    continue
                if EARNINGS_BEAT.search(clause):
                    continue
                prev = clauses[k - 1] if k else ""
                if EARNINGS_METRIC.search(clause) or (
                    EARNINGS_METRIC.search(prev) and not EARNINGS_BEAT.search(prev)
                ):
                    return name
    return None


def _entity(title: str) -> tuple[str, str] | None:
    """最早出现的公司 (分组, 规范名)。"""
    ents = _entities(title)
    return ents[0] if ents else None


def _us_move(title: str, name: str, alias_names: list[str]) -> bool:
    """公司名后同一句内出现股价动作；两地上市公司另须美股语境；经营数字的涨跌不算。"""
    if BUSINESS.search(title):
        return False
    if name in DUAL_LISTED and not US_QUOTE_CONTEXT.search(title):
        return False
    for alias in alias_names:
        if re.search(
            re.escape(alias) + r"[^，。；]{0,20}?(?:" + MOVE.pattern + ")", title
        ):
            return True
    return False


def plus_domain(title: str, *, ai_word: bool) -> str | None:
    """AI+ 领域；机器人 / 自动驾驶 / AI 软件不要求 AI 词，其余领域须 ``ai_word``（AI 赋能该行业）。"""
    infra = bool(AI_INFRA.search(title))
    for name, pat, needs_ai in AI_PLUS_DOMAINS:
        if name == "能源与制造" and infra:
            continue  # AI 数据中心 / 算力带动的电力需求属 AI 产业，不是 AI 赋能能源
        if pat.search(title) and (ai_word or not needs_ai):
            return name
    return None


def _move_bonus(title: str) -> float:
    """排序加分只认涨跌幅（「涨超 3%」），不把「概率 94.1%」之类当涨跌幅。"""
    values = [float(x) for x in MOVE_PCT.findall(title)]
    return min(10.0, max(values, default=0.0))


def _event(title: str) -> tuple[str, float]:
    for name, pat, bonus in EVENT_GROUPS:
        if pat.search(title):
            return name, bonus
    return "其他", 0.0


def classify(title: str, summary: str = "") -> dict[str, Any] | None:
    """标题 + 特定业绩风险摘要 → {category, entity, kind, score}；不属于本节 ⇒ None。"""
    title = title.strip()
    if not title:
        return None
    if "美股收盘" not in title and EXCLUDE.search(title):
        return None
    # v0.655：「美股收盘」综述照收盘处理，不读摘要找业绩风险（汇编摘要里的美债收益率等会被误判）
    earnings_miss = (
        None if "美股收盘" in title else _core_ai_earnings_miss(title, summary)
    )
    if earnings_miss:
        return {
            "category": "AI 产业",
            "domain": "",
            "entity": earnings_miss,
            "kind": EARNINGS_MISS_KIND,
            "score": EARNINGS_MISS_SCORE,
            "event_label": f"{earnings_miss} 营收／利润不达预期",
        }
    if "美股收盘" in title:  # 综述常带「中概股」等字样，先于排除词判
        if not AI_TERMS.search(title) and _entity(title) is None:
            return None  # 无 AI 信息的收盘综述：0905 第 3 节已有指数行情
        return {
            "category": "美股收盘",
            "domain": "",
            "entity": "美股收盘",
            "kind": "收盘",
            "score": 100.0,
        }
    if "费城半导体" in title and MOVE.search(title):
        return {
            "category": "AI 产业",
            "domain": "",
            "entity": "费城半导体指数",
            "kind": "异动",
            "score": 80.0 + _move_bonus(title),
        }
    fed = "美联储" in title or ("联储" in title and "美国" in title)
    if fed and FED_TERMS.search(title):
        return {
            "category": "美联储",
            "domain": "",
            "entity": "美联储",
            "kind": "利率",
            "score": 70.0,
        }
    ent = _entity(title)
    ai_word = bool(AI_TERMS.search(title))
    domain = plus_domain(title, ai_word=bool(AI_CORE.search(title)))
    if ent is None:
        if not (ai_word and US_CONTEXT.search(title)):
            return None
        kind, bonus = _event(title)
        return {
            "category": "AI+" if domain else "AI 产业",
            "domain": domain or "",
            "entity": "",
            "kind": kind,
            "score": 55.0 + bonus,
        }
    group, name = ent
    aliases = [
        a for t in (AI_CHAIN, PLATFORMS, AI_PLUS) for a, n in t.items() if n == name
    ] + [a for a, (n, _d) in TRADITIONAL.items() if n == name]
    moved = _us_move(title, name, aliases)
    kind, bonus = _event(title)
    if (
        name in DUAL_LISTED
        and not moved
        and not BUSINESS.search(title)
        and not US_QUOTE_CONTEXT.search(title)
        and any(
            re.search(re.escape(a) + r"[^，。；]{0,20}?(?:" + MOVE.pattern + ")", title)
            for a in aliases
        )
    ):
        return None  # 两地上市公司在别的市场的股价异动（台股台积电、阿姆斯特丹阿斯麦）
    if group == "trad":
        # AI 赋能的传统企业：只认带 AI 词的消息（礼来的普通新药、沃尔玛财报不进本节）
        if not AI_CORE.search(title):
            return None
        return {
            "category": "AI+",
            "domain": domain or TRADITIONAL[aliases[-1]][1],
            "entity": name,
            "kind": "异动" if moved and kind == "其他" else kind,
            "score": 60.0 + bonus + (_move_bonus(title) if moved else 0.0),
        }
    has_chain = any(g == "chain" for g, _ in _entities(title))
    plus_word = bool(AI_PLUS_TERMS.search(title))
    if not has_chain:
        # 产业链公司的消息都算；平台巨头 / 特斯拉的非 AI 消息（iPhone 涨价、欧盟罚款、销量）不进本节
        if name in AI_WORD_ONLY and not ai_word:
            return None
        if group == "platform" and not (ai_word or moved):
            return None
        if name in PLUS_NEEDS_AI and not (ai_word or plus_word or moved):
            return None
    # v0.642：赋能领域优先——「礼来与英伟达合作用 AI 研发新药」归 AI+·医疗医药，不归 AI 产业
    plus = group == "plus" or plus_word or domain is not None
    score = 60.0 + bonus + (_move_bonus(title) if moved else 0.0)
    score += 5.0 if name in BELLWETHERS else 0.0
    return {
        "category": "AI+" if plus else "AI 产业",
        "domain": (domain or "AI 软件") if plus else "",
        "entity": name,
        "kind": "异动" if moved and kind == "其他" else kind,
        "score": score,
    }


def _norm_title(title: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", title.lower())


def _local_time(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=CN_TZ)
    return parsed.astimezone(CN_TZ)


def _impact(row: dict[str, Any], category: str, cfg: dict[str, Any]) -> str:
    text = f"{row.get('title') or ''} {row.get('summary') or ''}".lower()
    themes = [
        theme
        for theme, words in (cfg.get("theme_keywords") or {}).items()
        if any(str(word).lower() in text for word in words)
    ]
    assessed = industry_assessment(
        themes=themes, category=str(row.get("category") or ""), text=text, cfg=cfg
    )
    if assessed["matched_industries"]:
        names = "、".join(assessed["matched_industries"])
        return f"{names}：{impact_narrative({**row, **assessed})}"
    if category == "美联储":
        return "全球风险偏好与成长股估值；仅作信息分析，不改变交易权限"
    if category == "AI+":
        return "A 股 AI 应用 / 机器人情绪映射；仅作信息分析，不改变交易权限"
    return "A 股 AI 算力链情绪映射；仅作信息分析，不改变交易权限"


def _window(day: str, session: str) -> tuple[datetime | None, datetime | None]:
    """``day`` 是报告日历日（0905 休市日也是当天日期，不是上一交易日）。"""
    if session == "1700":
        start = datetime.fromisoformat(f"{day}T08:50:00").replace(tzinfo=CN_TZ)
        end = datetime.fromisoformat(f"{day}T17:00:00").replace(tzinfo=CN_TZ)
        return start, end
    if session != "0905":
        raise ValueError(f"不支持的美股报告时点: {session}")
    previous = previous_confirmed_trading_day(day)
    if not previous:
        return None, None
    return (
        datetime.fromisoformat(f"{previous}T17:00:00").replace(tzinfo=CN_TZ),
        datetime.fromisoformat(f"{day}T08:50:00").replace(tzinfo=CN_TZ),
    )


def _dedupe(cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """跨源去重：规范化标题相同，或同一公司（事件）同类消息相隔 ≤DEDUPE_MINUTES 分钟 ⇒ 一条。
    核心 AI 公司业绩风险不受 30 分钟限制，避免同一营收失速事件因报道时间不同重复占位。
    展示优先财联社那条（有文章链接），其次分高、较早；排序分取组内最高。来源合并计数。"""
    clusters: list[dict[str, Any]] = []
    for c in sorted(cands, key=lambda x: x["_local"]):
        hit = None
        for cl in clusters:
            same_title = c["_norm"] in cl["_norms"]
            same_event = (
                c["entity"]
                and c["entity"] == cl["entity"]
                and c["kind"] == cl["kind"]
                and (
                    c["kind"] == EARNINGS_MISS_KIND
                    or c["_local"] - cl["_last"] <= timedelta(minutes=DEDUPE_MINUTES)
                )
            )
            if same_title or same_event:
                hit = cl
                break
        if hit is None:
            clusters.append(
                {**c, "_norms": {c["_norm"]}, "_last": c["_local"], "_members": [c]}
            )
            continue
        hit["_norms"].add(c["_norm"])
        hit["_last"] = max(hit["_last"], c["_local"])
        hit["_members"].append(c)
    out = []
    for cl in clusters:
        best = max(
            cl["_members"],
            key=lambda m: (
                m.get("source_id") == "cls_telegraphs",
                m["importance_score"],
                -m["_local"].timestamp(),
            ),
        )
        best = {
            **best,
            "importance_score": max(m["importance_score"] for m in cl["_members"]),
        }
        out.append(
            {
                **best,
                "source_ids": sorted(
                    {str(m.get("source_id") or "unknown") for m in cl["_members"]}
                ),
                "source_names": sorted(
                    {
                        str(m.get("source_name") or m.get("source_id") or "unknown")
                        for m in cl["_members"]
                    }
                ),
            }
        )
    return out


def _select(items: list[dict[str, Any]], max_items: int) -> list[dict[str, Any]]:
    """美股收盘 ≤1（首位）→ AI 产业 / AI+ 按分数 → 美联储 ≤1（末位，名额不够时先让出）。

    v0.642：AI 产业与 AI+ 有候选时各至少保留 1 条（AI 产业分数普遍高，不保底的话 AI+ 常被挤掉）。
    v0.654：保底只替换普通条目，不替换核心 AI 公司业绩风险。"""

    def rank(x: dict[str, Any]) -> tuple:
        return (x["importance_score"], x["published_at"])

    close = sorted(
        (x for x in items if x["category"] == "美股收盘"), key=rank, reverse=True
    )[:1]
    fed = sorted(
        (x for x in items if x["category"] == "美联储"), key=rank, reverse=True
    )[:1]
    ai = sorted(
        (x for x in items if x["category"] in ("AI 产业", "AI+")),
        key=rank,
        reverse=True,
    )
    room = max(0, max_items - len(close))
    chosen = ai[:room]
    if room >= 2:
        for cat in ("AI+", "AI 产业"):
            if any(x["category"] == cat for x in chosen):
                continue
            best = next((x for x in ai if x["category"] == cat), None)
            if best is None:
                continue
            drop = next(
                (
                    x
                    for x in reversed(chosen)
                    if x["category"] != cat and x["kind"] != EARNINGS_MISS_KIND
                ),
                None,
            )  # 另一类分最低的普通条目；核心 AI 业绩风险不被保底替换
            if drop is None:
                continue
            chosen.remove(drop)
            chosen.append(best)
    chosen.sort(key=rank, reverse=True)
    picked = close + chosen
    if len(picked) < max_items:
        picked += fed
    return picked[: max(0, max_items)]


def build_us_market_report(
    day: str,
    session: str,
    *,
    rows: list[dict[str, Any]] | None = None,
    news_path: Path | None = None,
    max_items: int = MAX_ITEMS,
) -> dict[str, Any]:
    """构造单时点小节数据；``day`` = 报告日历日。测试可直接注入 rows，生产只读当日 normalized JSON。"""
    start, end = _window(day, session)
    issue = cls_collection_issue(day)
    base: dict[str, Any] = {
        "date": day,
        "session": session,
        "window_start": start.isoformat() if start else None,
        "window_end": end.isoformat() if end else None,
        "collection_issue": issue,
        "items": [],
    }
    if start is None or end is None:
        # v0.641：窗口算不出来不是「无新增」
        return {**base, "status": "unavailable", "reason": "window_unknown"}
    if rows is None:
        path = (
            news_path
            or DATA / "news" / "rss" / "normalized" / f"{day}_rss_evidence.json"
        )
        rows = read_json_or(path, None)
    if not isinstance(rows, list):
        return {
            **base,
            "status": "unavailable",
            "reason": "normalized_news_unavailable",
        }
    cands = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "").strip()
        local = _local_time(row.get("published_at"))
        # 所有时点统一左闭右开：08:50 只归当日 1700，17:00 只归下一交易日 0905。
        if local is None or not (start <= local < end):
            continue
        hit = classify(title, str(row.get("summary") or ""))
        if hit is None:
            continue
        cands.append(
            {
                **row,
                "title": title,
                "published_at": local.isoformat(timespec="seconds"),
                "category": hit["category"],
                "domain": hit["domain"],
                "entity": hit["entity"],
                "kind": hit["kind"],
                "event_label": hit.get("event_label", ""),
                "importance_score": hit["score"],
                "_local": local,
                "_norm": _norm_title(title),
            }
        )
    items = _dedupe(cands)
    picked = _select(items, max_items)
    cfg = read_json_or(RSS_FILTER_CONFIG_FILE, {})
    for item in picked:
        for k in [k for k in item if k.startswith("_")]:
            item.pop(k)
        item["source_count"] = len(item["source_ids"])
        item["impact"] = _impact(item, item["category"], cfg)
    return {
        **base,
        "status": "degraded" if issue else "ok",
        "candidate_count": len(items),
        "items": picked,
    }


def _window_text(report: dict[str, Any]) -> str:
    a, b = (
        _local_time(report.get("window_start")),
        _local_time(report.get("window_end")),
    )
    if a is None or b is None:
        return "待确认"
    return f"{a:%m-%d %H:%M}～{b:%m-%d %H:%M}"


def _category_text(row: dict[str, Any]) -> str:
    cat = str(row.get("category") or "待确认")
    return f"{cat}·{row['domain']}" if cat == "AI+" and row.get("domain") else cat


def render_us_market_news(
    lines: list[str],
    day: str,
    *,
    session: str,
    report: dict[str, Any] | None = None,
) -> None:
    """就地追加同一小节（0905 / 1700 共用）；``day`` = 报告日历日。

    旁路隔离：本节只读本地文件、不影响交易权限，生成异常只 WARN 并在节内写明，不打断整份报告。"""
    try:
        report = report or build_us_market_report(day, session)
    except Exception as exc:  # noqa: BLE001 — 信息节旁路隔离，异常写进报告
        print(f"[WARN] 美股重要动态生成失败：{exc!r}", file=sys.stderr)
        lines += [
            "",
            "### 美股重要动态",
            "",
            f"- 本节生成失败（{type(exc).__name__}），不影响报告其他部分。",
        ]
        return
    issue_note = (
        "；财联社采集不完整（见上方消息节），可能有遗漏"
        if report.get("collection_issue")
        else ""
    )
    lines += [
        "",
        "### 美股重要动态",
        "",
        f"> 窗口：{_window_text(report)}（北京时间）{issue_note}。聚焦 AI 产业与 AI+（含 AI 赋能的医疗医药、生物、科研、能源制造等），另附 AI 相关的美股收盘综述、"
        f"美联储动态各最多 1 条；最多展示 {MAX_ITEMS} 条，不影响交易权限。",
        "",
    ]
    if report.get("status") == "unavailable":
        if report.get("reason") == "window_unknown":
            lines.append("- 交易日历取不到上一交易日，窗口待确认，本节不作空窗推断。")
        else:
            lines.append("- 美股规范化消息源不可用，本节不作空窗推断。")
        return
    items = report.get("items") or []
    if not items:
        if report.get("collection_issue"):
            lines.append(
                "- 当前窗口未见符合条件的 AI 相关美股动态；采集不完整，不能据此判断无新增。"
            )
        else:
            lines.append("- 当前窗口无符合条件的 AI 相关美股动态。")
        return
    lines += [
        "| 时间 | 类别 | 动态 | 行业影响 |",
        "|---|---|---|---|",
    ]
    for row in items:
        local = _local_time(row.get("published_at"))
        time_text = local.strftime("%m-%d %H:%M") if local else "待确认"
        title = str(row.get("title") or "待确认").replace("|", "／")
        event_label = str(row.get("event_label") or "").replace("|", "／")
        if event_label and event_label not in title:
            title = f"{event_label}｜{title}"
        impact = str(row.get("impact") or "待确认").replace("|", "／")
        source = "、".join(row.get("source_names") or [])
        lines.append(
            f"| {time_text} | {_category_text(row)} | {render_cls_article({**row, 'title': title})}"
            f"<br>{source} | {impact} |"
        )
