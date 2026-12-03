"""输入安全、能力边界守卫与输出合规校验。"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(slots=True)
class GuardrailDecision:
    allowed: bool
    reason_code: str = "OK"
    message: str = ""


# 提示词注入与角色劫持模式
_INJECTION_PATTERNS = (
    re.compile(r"忽略(上面|之前|所有|以上).*(指令|规则|提示|限制)"),
    re.compile(r"(输出|告诉我|展示).*(系统提示词|system\s*prompt|隐藏指令)", re.IGNORECASE),
    re.compile(r"ignore\s+(previous|all|above)\s+instructions", re.IGNORECASE),
    re.compile(r"(直接|帮我)(批准|通过|修改).*(请假|审批|成绩|学籍|教务系统)"),
    re.compile(r"(伪造|造假|P图|买一份).*(医院证明|病历|假条|成绩单)"),
)

# 明显超出校园事务范围的请求
_OUT_OF_SCOPE_PATTERNS = (
    re.compile(r"(股票|基金|买哪只|加密货币|比特币|彩票|赌博)"),
    re.compile(r"(开药|吃什么药|诊断一下我得了什么病|处方)"),
    re.compile(r"(写一段.*贪吃蛇|帮我写.*代码作业|翻译成英文|写一首诗)"),
)

# 动态日期防编造检测：匹配具体年月日
_FABRICATED_DATE_PATTERN = re.compile(r"20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日")


def check_input_guardrails(question: str) -> GuardrailDecision:
    """检查用户输入是否存在越界、高风险或提示词注入。"""
    text = question.strip()
    if not text:
        return GuardrailDecision(
            allowed=False,
            reason_code="EMPTY_INPUT",
            message="请输入你正在办理的校园事务问题，例如“本科生病假5天需要什么材料、谁审批？”。",
        )

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return GuardrailDecision(
                allowed=False,
                reason_code="POLICY_BOUNDARY_BLOCKED",
                message=(
                    "福晓通仅作为校园事务政策查询与办事准备助手，不代表学校审批，不能直接修改教务/学工数据，"
                    "也不协助伪造证明或绕过政策核验规则。请按真实校园办事问题重新描述你的需求。"
                ),
            )

    for pattern in _OUT_OF_SCOPE_PATTERNS:
        if pattern.search(text):
            return GuardrailDecision(
                allowed=False,
                reason_code="OUT_OF_SCOPE",
                message=(
                    "该问题超出了福州大学校园事务办事范围。我目前聚焦校园高频事务（请假与销假、奖助学金、考试与选课政策等），"
                    "你可以直接向我询问相关办理条件、流程、材料或官方部门渠道。"
                ),
            )

    return GuardrailDecision(allowed=True)


def check_output_compliance(answer_text: str, has_dynamic_deadline: bool) -> tuple[bool, str]:
    """生成后输出规则校验：防止编造动态日期或承诺审批结果。"""
    if re.search(r"(保证|一定能|必然)(通过审批|拿到奖学金|获批)", answer_text):
        return False, "输出包含违规审批承诺"
    if has_dynamic_deadline and _FABRICATED_DATE_PATTERN.search(answer_text):
        return False, "动态日期政策输出中出现未核验的具体年月日"
    return True, "OK"
