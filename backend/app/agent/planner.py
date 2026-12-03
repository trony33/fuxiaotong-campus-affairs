"""事务识别、意图规划、查询改写与单次最关键条件追问模块。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(slots=True)
class QueryPlan:
    raw_question: str
    effective_question: str
    matter_code: str | None  # LEAVE / SCHOLARSHIP / ACADEMIC / None
    intent_code: str  # ELIGIBILITY / PROCESS / MATERIAL / DEADLINE / CONTACT / EXPLANATION / OUT_OF_SCOPE
    expanded_keywords: list[str] = field(default_factory=list)
    explicit_education_level: str | None = None
    leave_type: str | None = None  # 病假 / 事假
    leave_days: int | None = None
    asks_for_deadline: bool = False
    asks_for_contact: bool = False
    needs_clarification: bool = False
    clarification_question: str = ""
    clarification_options: list[str] = field(default_factory=list)


_CN_NUM_MAP = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
    "半": 1,
}


def _extract_days(text: str) -> int | None:
    m_digit = re.search(r"(\d{1,2})\s*天", text)
    if m_digit:
        return int(m_digit.group(1))
    m_week = re.search(r"(\d|一|两|二)\s*周", text)
    if m_week:
        raw = m_week.group(1)
        return (int(raw) if raw.isdigit() else _CN_NUM_MAP.get(raw, 1)) * 7
    m_cn = re.search(r"([一二两三四五六七八九十半])\s*天", text)
    if m_cn:
        return _CN_NUM_MAP.get(m_cn.group(1))
    return None


def _extract_education_level(text: str) -> str | None:
    if re.search(r"博士(研究生)?", text):
        return "博士研究生"
    if re.search(r"(硕士|研究生|研一|研二|研三|导师签字)", text):
        return "硕士研究生"
    if re.search(r"(本科|大一|大二|大三|大四)", text):
        return "本科"
    if re.search(r"专科", text):
        return "专科"
    return None


def plan_query(
    question: str,
    profile_level: str | None = None,
    recent_user_messages: list[str] | None = None,
) -> QueryPlan:
    """识别事务、意图、条件槽位，并在缺失关键条件时仅追问最关键一项。"""
    clean_q = question.strip()
    recent = recent_user_messages or []

    # 若本轮是针对追问的简短补充（如“病假5天”、“事假2天”），合并上一轮用户问题构成完整语义
    effective_q = clean_q
    if recent and len(clean_q) <= 18 and re.search(r"(病假|事假|\d+天|[一二两三四五六七八九十]+天|本科|研究生)", clean_q):
        prev = recent[-1].strip()
        if prev and prev != clean_q:
            effective_q = f"{prev}（补充：{clean_q}）"

    asks_deadline = bool(re.search(r"(今年|什么时候|截止|哪天|日期|时间窗口|几号|几点前)", effective_q))
    asks_contact = bool(re.search(r"(电话|联系方式|办公室|在哪办|地址|找谁联系|负责部门|教务处|学工处|研究生院在哪)", effective_q))

    # 1. 事务分类与查询改写
    matter_code: str | None = None
    expanded_keywords: list[str] = []

    if re.search(r"(请假|销假|病假|事假|离校|请假条)", effective_q):
        matter_code = "LEAVE"
        expanded_keywords.extend(["请假", "销假"])
        if "病假" in effective_q:
            expanded_keywords.extend(["病假", "医院证明"])
        if "事假" in effective_q:
            expanded_keywords.append("事假")
    elif re.search(r"(奖学金|助学金|励志|综测|资助|兼得|同时拿)", effective_q):
        matter_code = "SCHOLARSHIP"
        if re.search(r"(兼得|同时|一起拿|互斥|助学金|国家奖学金)", effective_q):
            expanded_keywords.extend(["国家奖学金", "国家励志奖学金", "国家助学金", "兼得"])
        if re.search(r"(励志)", effective_q) and "国家奖学金" not in effective_q and "兼得" not in effective_q:
            expanded_keywords.extend(["国家励志奖学金", "励志奖学金", "前40%", "6000元"])
        if re.search(r"(综合|优秀学生|综测|一等奖|二等奖|三等奖)", effective_q):
            expanded_keywords.extend(["优秀学生综合奖学金", "综测"])
        if not expanded_keywords:
            expanded_keywords.extend(["奖学金", "助学金"])
    elif re.search(r"(缓考|补考|期末考试|选课|退选|补选|退补选|转专业|学分认定|休学|复学|四六级|四级|六级|cet)", effective_q, re.IGNORECASE):
        matter_code = "ACADEMIC"
        if re.search(r"(缓考|补考|期末考试)", effective_q):
            expanded_keywords.extend(["缓考", "期末考试"])
        if re.search(r"(选课|退选|补选|退补选)", effective_q):
            expanded_keywords.extend(["选课", "退补选"])
        if re.search(r"(转专业|学分认定|转院)", effective_q):
            expanded_keywords.extend(["转专业", "学分认定"])
        if re.search(r"(休学|复学|保留学籍)", effective_q):
            expanded_keywords.extend(["休学", "复学"])
        if re.search(r"(四六级|四级|六级|cet)", effective_q, re.IGNORECASE):
            expanded_keywords.extend(["四六级", "英语四级", "英语六级", "CET"])
    elif re.search(r"(就业|三方|就业协议|网签|盖章|推荐表|毕业生)", effective_q):
        matter_code = "CAREER"
        expanded_keywords.extend(["就业", "就业协议", "三方协议", "盖章", "网签"])
    elif re.search(r"(校园网|wifi|fzu|断网|报修|路由器|网信办|认证登录|上网)", effective_q, re.IGNORECASE):
        matter_code = "CAMPUS_LIFE"
        expanded_keywords.extend(["校园网", "FZU", "认证", "报修", "自助服务"])

    # 2. 意图分类
    if asks_contact and matter_code is None:
        intent_code = "CONTACT"
    elif asks_deadline:
        intent_code = "DEADLINE"
    elif re.search(r"(材料|证明|带什么|要交什么|清单|表格)", effective_q):
        intent_code = "MATERIAL"
    elif re.search(r"(兼得|同时|一起拿|一起申请|能拿吗|条件|资格|能不能|可以吗|要求|挂科|互斥)", effective_q):
        intent_code = "ELIGIBILITY"
    elif re.search(r"(怎么|流程|步骤|谁批|审批|办理|销假)", effective_q):
        intent_code = "PROCESS"
    elif matter_code is not None:
        intent_code = "EXPLANATION"
    else:
        intent_code = "OUT_OF_SCOPE"

    explicit_level = _extract_education_level(effective_q)
    leave_type = "病假" if "病假" in effective_q else ("事假" if "事假" in effective_q else None)
    leave_days = _extract_days(effective_q)

    plan = QueryPlan(
        raw_question=clean_q,
        effective_question=effective_q,
        matter_code=matter_code,
        intent_code=intent_code,
        expanded_keywords=list(dict.fromkeys(expanded_keywords)),
        explicit_education_level=explicit_level,
        leave_type=leave_type,
        leave_days=leave_days,
        asks_for_deadline=asks_deadline,
        asks_for_contact=asks_contact,
    )

    # 3. 单次最关键条件追问：请假流程/审批问题若既未给请假类型也未给天数，且非单纯问“怎么销假”
    if (
        matter_code == "LEAVE"
        and intent_code in {"PROCESS", "MATERIAL", "EXPLANATION"}
        and leave_type is None
        and leave_days is None
        and "销假" not in effective_q
        and "研究生" not in effective_q
    ):
        plan.needs_clarification = True
        target_level = explicit_level or profile_level or "当前学历"
        plan.clarification_question = (
            f"请假审批层级与所需证明取决于**请假类型**和**请假天数**（当前按「{target_level}」为你匹配）。"
            "请问你打算申请的是病假还是事假，大概需要几天？"
        )
        plan.clarification_options = [
            "病假 3 天以内",
            "病假 5 天（需要医院证明吗）",
            "事假 2 天",
            "事假 10 天（跨周离校）",
        ]

    return plan
