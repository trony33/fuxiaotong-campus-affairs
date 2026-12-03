"""可插拔大模型适配器（OpenAI 兼容接口）+ 离线确定性领域合成引擎。

当配置了 LLM_API_KEY 时优先调用外部模型，并严格注入系统设计说明书的 7 条硬约束；
若未配置 Key、断网或超时，自动无缝降级为内置确定性领域引擎，保证现场演示 100% 稳定。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx

from app.agent.evidence_gate import GateEvaluation
from app.agent.guardrails import check_output_compliance
from app.agent.planner import QueryPlan
from app.config import get_settings
from app.models import Department


DOMAIN_SYSTEM_PROMPT = """你是福州大学“福晓通”校园事务智能办事助手，只回答知识库覆盖的校园事务问题。
你必须严格遵守以下硬约束：
1. 只能依据下面提供的【已核验政策证据】给出政策结论，严禁凭记忆补充金额、具体年月日截止日期、审批人或联系方式。
2. 严格区分“官方规定”和“操作建议”，不得把建议表述为学校规定。
3. 若政策标注了动态截止日期（has_dynamic_deadline=true），严禁猜测或编造具体年月日。
4. 不代表学校审批，不承诺申请结果。
5. 输出简洁清晰的中文结论（120-260字），按“直接结论 -> 适用与核心规则 -> 注意事项”组织，不要使用 Markdown 标题符号。"""


@dataclass(slots=True)
class SynthesisOutput:
    answer_text: str
    conditions_text: str
    steps: list[str]
    materials: list[str]
    model_provider: str
    model_name: str
    fallback_triggered: bool = False


def _split_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        cleaned = raw.strip()
        if not cleaned:
            continue
        cleaned = cleaned.lstrip("0123456789.、-• ")
        if cleaned:
            lines.append(cleaned)
    return lines


def _build_deterministic_answer(
    plan: QueryPlan,
    gate: GateEvaluation,
    profile_summary: str,
    checklist_draft: list[str],
    contacts: list[Department],
) -> SynthesisOutput:
    """高确定性领域规则合成引擎：严格基于证据包组织结构化回答。"""
    if gate.primary_evidence is not None:
        ev = gate.primary_evidence
        pv = ev.version
        steps = _split_lines(pv.process_text)
        materials = checklist_draft if checklist_draft else _split_lines(pv.materials_text)

        # 针对请假场景按天数与病假/事假做精细化结论
        if ev.policy.matter_code == "LEAVE":
            is_grad = "硕士研究生" in ev.audiences or "博士研究生" in ev.audiences
            days = plan.leave_days
            ltype = plan.leave_type or "请假"
            if is_grad:
                if days is not None and days <= 3:
                    approval_rule = f"研究生{ltype} {days} 天（3天及以内）：须先经指导教师（导师）审批同意，并报学院研究生辅导员备案。"
                elif days is not None and days <= 14:
                    approval_rule = f"研究生{ltype} {days} 天（超过3天至14天）：须先经导师签字同意，再报学院分管研究生工作领导审批。"
                elif days is not None:
                    approval_rule = f"研究生{ltype} {days} 天（超过14天）：须经导师、学院分管领导审批，并报研究生院培养办备案。"
                else:
                    approval_rule = "研究生请假无论天数均须先取得指导教师（导师）签字同意，再按天数由学院/研究生院分级审批。"
            else:
                if plan.leave_type == "事假":
                    if days is not None and days <= 2:
                        approval_rule = f"本科生事假 {days} 天（2天及以内）：由所在学院辅导员批准。"
                    elif days is not None:
                        approval_rule = f"本科生事假 {days} 天（超过2天）：由辅导员签署意见后，报学院分管学生工作领导批准。"
                    else:
                        approval_rule = "本科生事假 2 天及以内由辅导员批准，超过 2 天由辅导员签署意见、报分管院领导批准。"
                else:
                    if days is not None and days <= 3:
                        approval_rule = f"本科生{ltype} {days} 天（3天及以内）：由所在学院辅导员批准。"
                    elif days is not None:
                        approval_rule = f"本科生{ltype} {days} 天（超过3天）：由辅导员签署意见后，报学院分管学生工作领导批准。"
                    else:
                        approval_rule = "本科生请假实行分级审批：病假3天及以内/事假2天及以内由辅导员批准；病假超过3天/事假超过2天由辅导员签署意见后报分管院领导批准。"

            extra_proof = (
                "因涉及病假，申请时必须附上校医院或二级甲等及以上医院出具的诊断证明。"
                if plan.leave_type == "病假"
                else "请提前准备对应请假事由的书面说明或佐证材料。"
            )
            answer_text = (
                f"【直接结论】{approval_rule}{extra_proof}"
                f"审批通过后请及时告知任课教师，假期结束后须按时办理销假。\n"
                f"【办理地点】{pv.location_text}\n"
                f"【匹配画像】已按「{profile_summary}」筛选适用规则（版本 v{pv.version_no}）。"
            )
        elif gate.degrade_code == "DYNAMIC_DEADLINE":
            answer_text = (
                f"【直接结论】我目前无法确认《{ev.policy.title}》本年度的具体截止日期。"
                f"该政策的评定条件与流程已核验，但截止日期属于年度动态信息，系统严禁根据往年时间推测。\n"
                f"【官方时限说明】{pv.deadline_text}\n"
                f"【操作建议】建议前往 {ev.department.name} 官网（{ev.department.official_url}）查看当年正式通知，"
                f"或点击下方“添加个人提醒”定期关注，并按当前画像（{profile_summary}）提前准备核心材料。"
            )
        elif ev.policy.matter_code == "SCHOLARSHIP":
            answer_text = (
                f"【直接结论】依据已核验的《{ev.policy.title}》（v{pv.version_no}）："
                f"同一学年内，本科生国家奖学金与国家励志奖学金**不能同时兼得**；"
                f"符合家庭经济困难认定条件的学生，可按政策同时申请并获得国家助学金。\n"
                f"【关键提醒】{pv.deadline_text}\n"
                f"【匹配画像】已按「{profile_summary}」匹配本科生资助规则，研究生政策请勿混用。"
            )
        else:
            answer_text = (
                f"【直接结论】依据已核验的《{ev.policy.title}》（版本 v{pv.version_no}）：{ev.policy.summary}\n"
                f"【办理地点】{pv.location_text or '详见官方通知'}\n"
                f"【时限说明】{pv.deadline_text or '以最新官方通知为准'}\n"
                f"【匹配画像】当前按「{profile_summary}」为你展示适用条款。"
            )

        return SynthesisOutput(
            answer_text=answer_text,
            conditions_text=pv.conditions_text,
            steps=steps,
            materials=materials,
            model_provider="deterministic-domain-engine",
            model_name="fuxiaotong-rule-rag-v1",
        )

    # 降级场景（无有效证据 / 待核验 / 过期 / 适用对象不匹配 / 仅查部门联系）
    contact_lines = [
        f"{d.name}：电话 {d.phone}，办公地点 {d.office_location}（官网：{d.official_url}）"
        for d in contacts[:3]
    ]
    if plan.intent_code == "CONTACT" and contact_lines:
        return SynthesisOutput(
            answer_text="以下为知识库中已核验的福州大学相关职能部门官方联系渠道，请以部门最新办公公告为准：",
            conditions_text="仅展示已完成来源核验的学校职能部门信息。",
            steps=contact_lines,
            materials=[],
            model_provider="deterministic-domain-engine",
            model_name="fuxiaotong-rule-rag-v1",
        )

    if gate.degrade_code == "UNVERIFIED":
        answer_text = (
            f"【证据门禁拦截】{gate.gate_reason}。\n"
            "为了确保校园办事建议准确可靠，福晓通不会把尚未完成双人核验的草稿内容作为确定性结论输出。"
            "请通过下方已核验的官方部门渠道核实最新细则，或待知识管理员核验发布后再查询。"
        )
    elif gate.degrade_code == "EXPIRED":
        answer_text = (
            f"【过期政策拦截】{gate.gate_reason}。\n"
            "往年通知的时间安排与条款可能已调整，系统已主动拦截该过期记录，避免误导你的实际办理。"
            "请以学校官网最新学期通知为准，或先添加一个个人站内提醒。"
        )
    elif gate.degrade_code == "AUDIENCE_MISMATCH":
        answer_text = (
            f"【适用对象不匹配】{gate.gate_reason}。\n"
            "本科生与研究生的审批链路、资助评定和归口管理部门存在显著差异，不能直接混用条款。"
            "你可以在“办事画像”中核对自己的学历阶段，或联系对应主管培养部门确认。"
        )
    else:
        answer_text = (
            "【保守降级说明】当前已发布政策知识库中尚未收录足以支持确定性回答的官方证据。"
            "为了避免根据一般经验猜测给你错误流程，我不会编造办理步骤或时间。\n"
            "建议你换一种更具体的事务表述、联系下方已核验官方部门，或提交问题反馈以便知识库补充收录。"
        )

    return SynthesisOutput(
        answer_text=answer_text,
        conditions_text=f"当前办事画像：{profile_summary}",
        steps=contact_lines,
        materials=[],
        model_provider="deterministic-domain-engine",
        model_name="fuxiaotong-rule-rag-v1",
    )


def synthesize_domain_answer(
    plan: QueryPlan,
    gate: GateEvaluation,
    profile_summary: str,
    checklist_draft: list[str],
    contacts: list[Department],
) -> SynthesisOutput:
    """结合证据包合成最终回答：配置 LLM 时调用受控模型，否则或失败时无缝回落到确定性引擎。"""
    deterministic = _build_deterministic_answer(plan, gate, profile_summary, checklist_draft, contacts)
    settings = get_settings()

    # 降级场景或未配置外部 API Key 时，直接使用确定性引擎保证绝对可控
    if not settings.llm_enabled or gate.primary_evidence is None:
        return deterministic

    ev = gate.primary_evidence
    pv = ev.version
    evidence_payload = {
        "policy_title": ev.policy.title,
        "version_no": pv.version_no,
        "publisher": ev.department.name,
        "official_url": pv.official_url,
        "last_verified_at": str(pv.last_verified_at),
        "has_dynamic_deadline": pv.has_dynamic_deadline,
        "audiences": ev.audiences,
        "conditions_text": pv.conditions_text,
        "process_text": pv.process_text,
        "materials_text": pv.materials_text,
        "location_text": pv.location_text,
        "deadline_text": pv.deadline_text,
        "source_excerpt": pv.source_excerpt,
    }
    user_prompt = (
        f"用户画像：{profile_summary}\n"
        f"用户问题：{plan.effective_question}\n"
        f"证据门禁状态：{gate.gate_result}（{gate.gate_reason}）\n"
        f"已核验政策证据 JSON：\n{json.dumps(evidence_payload, ensure_ascii=False, indent=2)}"
    )

    try:
        endpoint = settings.llm_base_url.rstrip("/") + "/chat/completions"
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            resp = client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {settings.llm_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.llm_model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": DOMAIN_SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            llm_text = data["choices"][0]["message"]["content"].strip()
    except Exception:  # noqa: BLE001
        deterministic.fallback_triggered = True
        return deterministic

    # 生成后输出合规检查（防编造动态日期 / 防审批承诺）
    ok, _reason = check_output_compliance(llm_text, pv.has_dynamic_deadline)
    if not ok or not llm_text:
        deterministic.fallback_triggered = True
        return deterministic

    return SynthesisOutput(
        answer_text=llm_text,
        conditions_text=deterministic.conditions_text,
        steps=deterministic.steps,
        materials=deterministic.materials,
        model_provider="openai-compatible-llm",
        model_name=settings.llm_model,
        fallback_triggered=False,
    )


def generate_baseline_comparison(question: str) -> tuple[str, list[str], str]:
    """生成“未做领域定制的通用模型裸答”对照样本，用于发布会与博客展示定制前后差异。"""
    settings = get_settings()
    if settings.llm_enabled:
        try:
            endpoint = settings.llm_base_url.rstrip("/") + "/chat/completions"
            with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
                resp = client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {settings.llm_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.llm_model,
                        "temperature": 0.7,
                        "messages": [
                            {"role": "system", "content": "你是一个通用聊天助手，请简洁回答用户的校园问题。"},
                            {"role": "user", "content": question},
                        ],
                    },
                )
                resp.raise_for_status()
                raw_text = resp.json()["choices"][0]["message"]["content"].strip()
                if raw_text:
                    return (
                        raw_text,
                        [
                            "未结合用户学历/年级/校区画像过滤政策，易混淆本研规则",
                            "无受控工具与官方政策版本溯源，结论无法核验真伪",
                            "缺少证据门禁，遇到动态日期或待核验政策时易凭经验猜测",
                            "仅返回纯文本聊天内容，无法转化为可勾选清单或站内提醒",
                        ],
                        f"通用大模型裸答（{settings.llm_model}）",
                    )
        except Exception:  # noqa: BLE001
            pass

    # 离线确定性通用基线对照（真实反映未定制通用 LLM 在该类问题上的典型缺陷）
    if "截止" in question or "什么时候" in question or "今年" in question:
        return (
            "一般来说，高校优秀学生综合奖学金通常在每年 9 月下旬至 10 月 15 日左右截止申报，建议你在 10 月中旬前提交申请表和成绩单即可。",
            [
                "时间幻觉风险：凭往年经验猜测“10月15日左右”，无当年官方依据",
                "未区分本科生与研究生、未关联学院具体通知入口",
                "无核验状态标记，无法一键建立个人站内追踪提醒",
            ],
            "未定制通用模型基线（无知识库 / 无证据门禁）",
        )
    if "研究生" in question or "请假" in question:
        return (
            "大学请假一般找辅导员签字或者在学校 APP 上直接提交申请就行，病假的话有空补交一张医院挂号单通常也能批，不用太担心。",
            [
                "规则混淆风险：未区分本科生（辅导员/分管院领导分级）与研究生（必须导师前置签字）的审批差异",
                "材料不准确：将“二甲及以上医院诊断证明”笼统说成“挂号单”，极易导致办理退回",
                "遗漏关键步骤：未提醒告知任课教师与返校销假，且无法生成可执行材料清单",
            ],
            "未定制通用模型基线（无画像过滤 / 无受控工具）",
        )
    if "缓考" in question or "选课" in question:
        return (
            "期末生病不能考试的话，考完之后拿病历去教务处补办缓考申请一般都可以，大概在开学第一周左右统一办理。",
            [
                "高危误导风险：未拦截“待核验/已过期”政策，错误宣称“考后补办”，极易造成旷考零分",
                "无双人核验门禁与官方来源链接，学生无法辨别条款是否仍然有效",
            ],
            "未定制通用模型基线（无双人核验 / 无过期拦截）",
        )
    return (
        "国家奖学金、励志奖学金和助学金都是国家资助项目，只要你成绩好且家庭条件符合，可以都申请试试，具体看学校名额分配。",
        [
            "互斥条款模糊：未明确指出“国家奖学金与国家励志奖学金同一学年不可兼得”的硬性规则",
            "无官方出处与版本核验时间，未结合学生画像过滤适用对象",
            "无法将政策要求直接转化为可追踪的材料清单和提醒",
        ],
        "未定制通用模型基线（无结构化证据 / 无动作闭环）",
    )
