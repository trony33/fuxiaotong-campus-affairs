"""幂等种子数据与飞书 v4 领域知识库同步模块。

权威数据对齐团队飞书《03_领域资料》：
- 1019_03_领域知识_官方渠道与政策目录_v4
- 1019_03_领域知识_校园政策知识库_v4（核验日期：2026-10-19）
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import hash_password
from app.config import get_settings
from app.models import (
    Department,
    Policy,
    PolicyAudience,
    PolicyVersion,
    Role,
    User,
    UserProfile,
    UserRole,
)


def _get_or_create_department(
    db: Session,
    *,
    name: str,
    phone: str,
    office_location: str,
    official_url: str,
    service_hours: str = "工作日 08:20-11:40, 14:00-17:20",
    verified_at: date = date(2026, 10, 19),
) -> Department:
    dept = db.execute(select(Department).where(Department.name == name)).scalar_one_or_none()
    if dept is None:
        dept = Department(
            name=name,
            phone=phone,
            office_location=office_location,
            official_url=official_url,
            service_hours=service_hours,
            verified_at=verified_at,
            status="VERIFIED",
        )
        db.add(dept)
        db.flush()
    else:
        dept.phone = phone
        dept.office_location = office_location
        dept.official_url = official_url
        dept.verified_at = verified_at
    return dept


def _upsert_seed_policy(
    db: Session,
    *,
    title: str,
    matter_code: str,
    matter_name: str,
    summary: str,
    department: Department,
    authority_level: int,
    policy_status: str,
    audiences: list[tuple[str, str]],
    version_no: str,
    publish_date: date | None,
    expiry_status: str,
    last_verified_at: date | None,
    conditions_text: str,
    process_text: str,
    materials_text: str,
    location_text: str,
    deadline_text: str,
    has_dynamic_deadline: bool,
    official_url: str,
    source_excerpt: str,
    keywords: str,
    version_status: str,
    editor_id: int | None,
    verifier_id: int | None,
    verify_comment: str | None,
    update_existing_url_and_text: bool = True,
) -> Policy:
    """幂等写入或同步种子政策（不破坏已有用户创建的版本或历史引用）。"""
    policy = (
        db.execute(
            select(Policy)
            .options(joinedload(Policy.versions), joinedload(Policy.audiences))
            .where(Policy.title == title, Policy.deleted_at.is_(None))
        )
        .unique()
        .scalar_one_or_none()
    )
    now_utc = datetime(2026, 10, 19, 9, 0, 0, tzinfo=timezone.utc)

    if policy is None:
        policy = Policy(
            matter_code=matter_code,
            matter_name=matter_name,
            title=title,
            summary=summary,
            publisher_department_id=department.department_id,
            authority_level=authority_level,
            status=policy_status,
        )
        db.add(policy)
        db.flush()
        for a_type, a_val in audiences:
            db.add(PolicyAudience(policy_id=policy.policy_id, audience_type=a_type, audience_value=a_val))
        db.add(
            PolicyVersion(
                policy_id=policy.policy_id,
                version_no=version_no,
                publish_date=publish_date,
                expiry_status=expiry_status,
                last_verified_at=last_verified_at,
                conditions_text=conditions_text,
                process_text=process_text,
                materials_text=materials_text,
                location_text=location_text,
                deadline_text=deadline_text,
                has_dynamic_deadline=has_dynamic_deadline,
                official_url=official_url,
                source_excerpt=source_excerpt,
                keywords=keywords,
                status=version_status,
                created_by=editor_id,
                verified_by=verifier_id,
                verified_at=now_utc if verifier_id else None,
                verify_comment=verify_comment,
            )
        )
        db.flush()
        return policy

    if update_existing_url_and_text and policy.versions:
        policy.summary = summary
        policy.publisher_department_id = department.department_id
        # 仅同步对应种子版本号，避免影响管理员后续新增的版本
        target_v = next((v for v in policy.versions if v.version_no == version_no), policy.versions[-1])
        target_v.official_url = official_url
        target_v.conditions_text = conditions_text
        target_v.process_text = process_text
        target_v.materials_text = materials_text
        target_v.location_text = location_text
        target_v.deadline_text = deadline_text
        target_v.source_excerpt = source_excerpt
        target_v.keywords = keywords
        if last_verified_at is not None:
            target_v.last_verified_at = last_verified_at
    return policy


def _sync_v4_knowledge_base(db: Session, editor_id: int | None, verifier_id: int | None) -> None:
    """将飞书 v4 领域知识库的 6 大官方部门与真实政策/原文链接幂等同步入库。"""
    # 1. 官方职能部门（全部来自飞书 v4《官方渠道与政策目录》与《校园政策知识库》）
    dept_jwch = _get_or_create_department(
        db,
        name="福州大学教务处",
        phone="学籍科 0591-22866867 / 教学运行科 0591-22866861",
        office_location="旗山校区行政北楼西 101-118 室",
        official_url="https://jwch.fzu.edu.cn/",
    )
    dept_stuic = _get_or_create_department(
        db,
        name="福州大学学生工作部（处）",
        phone="学生资助管理中心 0591-22866617",
        office_location="旗山校区学生活动中心一楼办事大厅",
        official_url="https://stuic.fzu.edu.cn/",
    )
    dept_yjsy = _get_or_create_department(
        db,
        name="福州大学研究生院",
        phone="0591-22865505",
        office_location="旗山校区行政北楼东 201 室",
        official_url="https://yjsy.fzu.edu.cn/",
    )
    dept_zsks = _get_or_create_department(
        db,
        name="福州大学招生考试中心",
        phone="0591-22866857 / 0591-22867800",
        office_location="旗山校区晋江楼南 315",
        official_url="https://zsks.fzu.edu.cn/",
    )
    dept_wxb = _get_or_create_department(
        db,
        name="网络安全与信息化办公室（网信办）",
        phone="旗山校区 0591-22866175、0591-38267811 / 铜盘校区 0591-38255436",
        office_location="旗山校区智慧校园服务中心",
        official_url="https://wxb.fzu.edu.cn/",
    )
    dept_career = _get_or_create_department(
        db,
        name="福州大学学生就业创业指导中心",
        phone="就业手续办理 0591-22866661",
        office_location="旗山校区学生活动中心 202 室",
        official_url="https://fjrclh.fzu.edu.cn/",
    )

    # 2. 对齐 v4 核验政策与精确原文链接
    # 政策 1：本科生请假与销假（《福州大学学生管理规定（2025年版）》第十九条）
    _upsert_seed_policy(
        db,
        title="福州大学本科生请假与销假管理办法（学生管理规定节选）",
        matter_code="LEAVE",
        matter_name="请假与销假",
        summary="依据《福州大学学生管理规定（2025年版）》第十九条，明确本科生病假、事假审批层级、医院证明与返校销假要求。",
        department=dept_jwch,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科"), ("CAMPUS", "全校区")],
        version_no="2025.1",
        publish_date=date(2025, 9, 30),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "适用于全日制普通本科生。学生应按时参加教学活动，不能按时参加应事先书面请假；"
            "病假须附二级甲等以上医院证明（校医院通常仅开具短期病假）；事假须有特殊原因。"
            "审批权限：病假 3 天及以内由辅导员批准，超过 3 天由辅导员签署意见、报分管院领导批准；"
            "事假 2 天及以内由辅导员批准，超过 2 天由辅导员签署意见、报分管院领导批准。"
            "一学期内病假累计超过学习周数 1/2 或事假累计超过 1 个月按休学处理；未请假或请假未准擅自离校按旷课处理"
            "（旷课累计 10 学时警告、20 学时严重警告、30 学时记过、40 学时以上留校察看；迟到/早退三次折算旷课 1 学时）。"
        ),
        process_text=(
            "1. 事先提交书面请假申请（或按学院要求在教务/学工系统提交），病假附二级甲等以上医院诊断证明\n"
            "2. 按请假类型与天数审批：病假3天内/事假2天内由辅导员批准；病假超3天/事假超2天由辅导员签署意见后报分管院领导批准\n"
            "3. 获批后交学院教学干事备案，并由教学干事或本人通知任课教师\n"
            "4. 请假期满返校后，按时向辅导员办理销假"
        ),
        materials_text=(
            "书面请假申请表\n"
            "二级甲等以上医院诊断证明（病假必需）\n"
            "事假特殊原因说明及相关证明材料（事假适用）\n"
            "辅导员及分管院领导审批记录\n"
            "返校销假登记回执"
        ),
        location_text="各学院辅导员办公室 / 学院教学办",
        deadline_text="须事先办理；突发急病等特殊情况应先向辅导员报备，事后及时补办手续并按时销假。",
        has_dynamic_deadline=False,
        official_url="https://jwch.fzu.edu.cn/info/1201/14309.htm",
        source_excerpt=(
            "《福州大学学生管理规定（2025年版）》第十九条：病假3天及以内由辅导员批准，3天以上由辅导员签署意见、分管院领导批准；"
            "事假2天及以内由辅导员批准，2天以上由分管院领导批准；获批后交学院教学干事通知任课老师，期满按时向辅导员销假。"
        ),
        keywords="请假,销假,病假,事假,医院证明,辅导员,审批,几天,请假条,本科生,旷课",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已对照《福州大学学生管理规定（2025年版）》及 v4 知识库核验通过。",
    )

    # 政策 2：本科生国家奖学金（含兼得规则）
    _upsert_seed_policy(
        db,
        title="本科生国家奖学金、国家励志奖学金与国家助学金资助及兼得规则",
        matter_code="SCHOLARSHIP",
        matter_name="奖助学金",
        summary="依据《福州大学本科生国家奖学金评审办法》，明确国家奖学金申请条件（前10%、每年10000元）及与励志奖学金/助学金的兼得规则。",
        department=dept_jwch,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2025.2",
        publish_date=date(2025, 9, 30),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "适用于全日制普通本科二年级及以上在校生。国家奖学金奖励标准为每人每年 10000 元："
            "要求学习成绩排名与综合测评成绩排名均位于前 10%（含），参评学年无不及格科目且至少一学期获一等奖学金，"
            "并在参评学年获得“三好学生”“优秀学生干部”等校级及以上综合类荣誉称号至少 1 次"
            "（若排名未进前 10% 但达前 30%，须符合其他方面表现非常突出条件）。"
            "【兼得规则】同一学年内，获得国家奖学金的家庭经济困难学生可以同时申请并获得国家助学金，"
            "但不能同时获得国家励志奖学金（标准每年 6000 元）；研究生资助政策另行执行，不与本科生混用。"
        ),
        process_text=(
            "1. 个人申请：填写《本科生国家奖学金申请审批表》，向所在学院评审委员会提出申请\n"
            "2. 学院评审：学院评审委员会评审并确定拟推荐名单，在院内公示\n"
            "3. 学校审批：学校评审领导小组审定并全校公示，无异议后上报发放"
        ),
        materials_text=(
            "《本科生国家奖学金申请审批表》\n"
            "个人完整成绩单及综合测评排名证明\n"
            "校级及以上综合荣誉称号与学科竞赛/科研获奖证书复印件\n"
            "个人主要事迹材料（具体以当年学院通知为准）"
        ),
        location_text="各学院学生工作办公室（咨询：学生资助管理中心 0591-22866617）",
        deadline_text="具体申报时间与名额分配以当年学校及学院最新评审通知为准，系统不根据往年时间推测。",
        has_dynamic_deadline=True,
        official_url="https://jwch.fzu.edu.cn/info/1201/14296.htm",
        source_excerpt=(
            "《福州大学本科生国家奖学金评审办法》：奖励标准每人每年10000元；学习成绩与综测排名均位于前10%（含）且无不及格科目；"
            "同一学年内家庭经济困难学生可同时申请国家助学金，但不能同时获得国家励志奖学金。"
        ),
        keywords="国家奖学金,国家励志奖学金,国家助学金,奖学金,助学金,兼得,同时拿,互斥,资助,10000元,本科生",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已核对 v4 知识库及官方原文链接 https://jwch.fzu.edu.cn/info/1201/14296.htm。",
    )

    # 政策 2B：国家励志奖学金（单独成条，精确指向 14295.htm）
    _upsert_seed_policy(
        db,
        title="福州大学国家励志奖学金评审实施细则",
        matter_code="SCHOLARSHIP",
        matter_name="奖助学金",
        summary="面向二年级及以上家庭经济困难且品学兼优的全日制本科生，奖励标准每年 6000 元，排名原则上前 40%。",
        department=dept_stuic,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2025.1",
        publish_date=date(2025, 9, 30),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "二年级及以上全日制本科生；经学校认定为家庭经济困难学生；奖励标准每年 6000 元。"
            "学习成绩与综合测评排名原则上均位于本专业前 40%，参评学年无不及格科目"
            "（排名在 40%-60% 之间者，须在道德风尚、学术研究、学科竞赛等方面表现突出并提供支撑材料）。"
            "同一学年内不能与国家奖学金同时获得，可按条件同时申请国家助学金。"
        ),
        process_text=(
            "1. 学生本人向学院提出申请并填写《国家励志奖学金申请表》\n"
            "2. 学院学生资助工作领导小组进行资格审核并确定推荐人选，在学院公示\n"
            "3. 学校评审并全校公示，无异议后报送省教育厅审批"
        ),
        materials_text=(
            "《国家励志奖学金申请表》\n"
            "个人成绩单与综合测评排名证明\n"
            "学校家庭经济困难认定证明\n"
            "突出表现支撑材料（排名 40%-60% 适用）"
        ),
        location_text="各学院学生工作办公室（学生资助管理中心 0591-22866617）",
        deadline_text="以当年省教育厅下达指标及学校最新评审通知为准。",
        has_dynamic_deadline=True,
        official_url="https://jwch.fzu.edu.cn/info/1201/14295.htm",
        source_excerpt=(
            "《福州大学国家励志奖学金评审实施细则》：面向二年级及以上家庭经济困难全日制本科生，学习与综测排名原则上前40%且无不及格科目，"
            "标准每年6000元，同一学年不可与国家奖学金兼得。"
        ),
        keywords="国家励志奖学金,励志奖学金,家庭经济困难,6000元,前40%,助学金,奖学金",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已核对 v4 知识库及原文链接 14295.htm。",
    )

    # 政策 3：优秀学生综合奖学金
    _upsert_seed_policy(
        db,
        title="福州大学本科生优秀学生综合奖学金评定办法",
        matter_code="SCHOLARSHIP",
        matter_name="奖助学金",
        summary="依据《福州大学本科生奖学金评定管理办法》，明确评定条件、评审公示与发放流程。",
        department=dept_stuic,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2025.1",
        publish_date=date(2026, 5, 18),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "适用于全日制普通本科在校生。需热爱祖国、拥护党的领导、遵纪守法、道德品质良好且成绩优良；"
            "评定学期内无警告以上处分、非休学或保留学籍状态、所修课程（除任意选修课外）无不及格记录。"
        ),
        process_text=(
            "1. 学生本人按当年评审通知提交申请并核对成绩与综合测评排名\n"
            "2. 学院评审工作小组评定拟获奖等级与名单\n"
            "3. 学院及学校按规定公示无异议\n"
            "4. 学校审批并统一发放至本人绑定银行卡"
        ),
        materials_text=(
            "奖学金申请表\n"
            "成绩单与综合测评排名证明\n"
            "相关荣誉与加分佐证证书复印件（具体以当年评审通知为准）"
        ),
        location_text="各学院学生工作办公室（学生资助管理中心 0591-22866617）",
        deadline_text="本年度优秀学生综合奖学金具体评定及截止时间以学生工作部（处）和所在学院当年最新通知为准。",
        has_dynamic_deadline=True,
        official_url="https://stuic.fzu.edu.cn/info/1032/6937.htm",
        source_excerpt=(
            "《福州大学本科生奖学金评定管理办法》：评定学期内无警告以上处分、非休学/保留学籍状态、"
            "所修课程（除任意选修课外）无不及格者方可参评优秀学生综合奖学金，具体时间以当年通知为准。"
        ),
        keywords="优秀学生综合奖学金,综合奖学金,综测,奖学金,挂科,评定,截止时间,一等奖,二等奖,三等奖",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已核对 v4 知识库及学工部官方原文链接 https://stuic.fzu.edu.cn/info/1032/6937.htm。",
    )

    # 政策 4：研究生请假与离校规定
    _upsert_seed_policy(
        db,
        title="福州大学研究生请假、离校与销假管理细则",
        matter_code="LEAVE",
        matter_name="请假与销假",
        summary="依据《福州大学学生管理规定（2025年版）》第五十四条及研究生院细则，强调导师前置审批与学院/研究生院分级备案。",
        department=dept_yjsy,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "硕士研究生"), ("EDUCATION_LEVEL", "博士研究生")],
        version_no="2025.1",
        publish_date=date(2025, 9, 30),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "适用于全日制硕士研究生与博士研究生。研究生请假无论天数长短均须先经指导教师（导师）同意；"
            "3天及以内由导师审批并报学院研究生辅导员备案；超过3天至14天由导师和学院分管研究生工作领导审批；"
            "超过14天须报研究生院培养办审批备案。病假须附二级甲等以上医院证明。"
        ),
        process_text=(
            "1. 填写《福州大学研究生请假审批表》，附医院证明或出差/事假说明\n"
            "2. 首先提交指导教师（导师）签字同意\n"
            "3. 按天数提交学院研究生辅导员、分管副院长审批（超14天报研究生院备案）\n"
            "4. 若涉及课程请提前通知任课教师；返校后及时向导师与学院办销假"
        ),
        materials_text=(
            "《福州大学研究生请假审批表》（含导师签字栏）\n"
            "二级甲等以上医院证明（病假必需）或科研出差证明（公假适用）\n"
            "学院研究生管理部门审批与销假登记记录"
        ),
        location_text="导师处 → 所在学院研究生工作办公室 → 旗山校区行政北楼东 201 研究生院",
        deadline_text="须提前办理并获导师签字同意；返校后及时办理销假。",
        has_dynamic_deadline=False,
        official_url="https://yjsy.fzu.edu.cn/",
        source_excerpt=(
            "《福州大学学生管理规定（2025年版）》第五十四条及研究生院细则：研究生请假须先取得指导教师同意，"
            "再按天数履行学院及研究生院分级审批与返校销假手续。"
        ),
        keywords="研究生,硕士,博士,请假,销假,导师签字,离校,病假,事假",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已核对研究生院官网及规定条款。",
    )

    # 政策 5（新增 v4）：转专业申请及后续学分认定
    _upsert_seed_policy(
        db,
        title="福州大学本科生转专业申请及后续学分认定办法",
        matter_code="ACADEMIC",
        matter_name="学籍与教务",
        summary="依据《福州大学本科生转专业管理实施办法（2025版）》，仅限大一、大二学生申请，在校期间只能转一次专业。",
        department=dept_jwch,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2025.1",
        publish_date=date(2025, 9, 30),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "1. 仅限全日制本科大一、大二学生（大三及以上不得转专业）；"
            "2. 对其他专业有兴趣和专长，或因病/特殊困难无法在原专业学习；"
            "3. 定向生、高水平运动队、中外合作办学等特殊类型按规定不可转专业；"
            "4. 在校期间只能转一次专业。"
        ),
        process_text=(
            "1. 关注教务处公布的年度转专业计划，在教务系统在线报名并打印《转专业审批表》交学院\n"
            "2. 参加接收学院组织的笔试或面试考核\n"
            "3. 教务处初审并公示拟录取名单，报学校正式审批\n"
            "4. 转专业完成后，申请原专业已修课程学分认定，并按培养方案补修转入专业未修读课程"
        ),
        materials_text=(
            "《福州大学本科生转专业审批表》\n"
            "原专业完整成绩单\n"
            "证明兴趣特长的竞赛/科研证书（如有）\n"
            "《课程学分认定申请表》（转入后办理学分冲抵用）"
        ),
        location_text="教务系统线上报名 + 所在/接收学院教学办（教务处教学运行科 0591-22866861）",
        deadline_text="各学院考核办法、接收名额与报名窗口以当年教务处及学院最新通知为准。",
        has_dynamic_deadline=True,
        official_url="https://jwch.fzu.edu.cn/info/1201/14307.htm",
        source_excerpt=(
            "《福州大学本科生转专业管理实施办法（2025版）》：仅限大一、大二学生申请，在校期间只能转一次专业；"
            "转专业完成后需办理原专业课程学分认定并补修未修课程。"
        ),
        keywords="转专业,学分认定,冲抵学分,大一,大二,转院,教务处,教学运行科",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已对照 v4 知识库及原文链接 14307.htm 核验通过。",
    )

    # 政策 6（新增 v4）：休学申请、复学申请
    _upsert_seed_policy(
        db,
        title="福州大学本科生休学申请与复学申请办理指南",
        matter_code="ACADEMIC",
        matter_name="学籍与教务",
        summary="依据《福州大学学生管理规定（休学与复学章节）》，涵盖因病/创业/参军休学及期满复学体检复查流程。",
        department=dept_jwch,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2025.1",
        publish_date=date(2025, 9, 30),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "因疾病（需二级甲等以上医院证明）、创业、应征入伍等个人原因可申请休学；"
            "休学期满或提前康复可申请复学。休学期间保留学籍但不享受在校生待遇；"
            "应征参军入伍学生保留学籍至退役后两年。"
        ),
        process_text=(
            "1. 本人提交书面《休学申请表》及相关证明材料（因病附二级甲等以上医院诊断证明）\n"
            "2. 所在学院审核同意并签章\n"
            "3. 报学生工作部（处）、教务处学籍科审批，审批通过后办理离校手续\n"
            "4. 复学时提交《复学申请表》、康复证明及体检报告，经学校复查合格后恢复学籍"
        ),
        materials_text=(
            "《休学申请表》或《复学申请表》\n"
            "二级甲等以上医院疾病证明（因病休学必需）\n"
            "康复证明与医院体检报告（复学必需）\n"
            "入伍通知书/退役证明（参军休复学适用）"
        ),
        location_text="各学院学工办 / 教务处学籍科（0591-22866867）",
        deadline_text="具体手续办理窗口以教务处学籍管理通知为准，休学期满前应提前提交复学申请。",
        has_dynamic_deadline=True,
        official_url="https://jwch.fzu.edu.cn/info/1201/14309.htm",
        source_excerpt=(
            "《福州大学学生管理规定（休学与复学章节）》：本人申请、学院审核、报学生处与教务处审批；"
            "休学期间保留学籍但不享受在校生待遇，参军入伍保留学籍至退役后两年。"
        ),
        keywords="休学,复学,保留学籍,参军入伍,学籍异动,学籍科,体检报告",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已对照 v4 知识库及《学生管理规定》核验通过。",
    )

    # 政策 7（新增 v4）：四六级考试报名（v4 标明“是否可能过期：是”，故设为 MAY_EXPIRE + 动态日期提醒）
    _upsert_seed_policy(
        db,
        title="全国大学英语四、六级考试（CET）报名指南",
        matter_code="ACADEMIC",
        matter_name="学籍与教务",
        summary="说明四六级报考资格（四级425分报六级）、分阶段网报步骤及学籍照片修改地点；每次报名时间以当次通知为准。",
        department=dept_zsks,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[
            ("EDUCATION_LEVEL", "本科"),
            ("EDUCATION_LEVEL", "硕士研究生"),
            ("EDUCATION_LEVEL", "博士研究生"),
        ],
        version_no="2026.06",
        publish_date=date(2026, 3, 9),
        expiry_status="MAY_EXPIRE",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "全日制在校本科生、在籍研究生均可报考；报考英语六级须英语四级成绩达到 425 分以上（含 425 分）。"
            "考位有限且分阶段开放报名（通常第一阶段面向已报考上一考次考生、第二阶段面向除缺考外考生、第三阶段向含大一新生在内的所有考生开放）。"
        ),
        process_text=(
            "1. 核对学籍信息：在当次通知规定时间登录全国四六级报名系统（https://cet-bm.neea.edu.cn）核对学籍与照片\n"
            "2. 按本人所属阶段在系统开放时间抢报笔试/口试考位\n"
            "3. 及时完成线上缴费确认报名（逾期未缴费考位自动释放，过期不补报）\n"
            "4. 如需修改学籍信息或照片，工作日联系招生考试中心或前往晋江楼南 315 办理"
        ),
        materials_text=(
            "有效身份证件与学生证\n"
            "符合规格的电子证件照（学籍核对异常时补充）\n"
            "四级 425 分及以上成绩（报考六级由系统自动核验）"
        ),
        location_text="线上报名系统 https://cet-bm.neea.edu.cn ；学籍修改：旗山校区晋江楼南 315（0591-22866857 / 22867800）",
        deadline_text="【动态考次通知】参考 2026 年 6 月考次为 3 月中下旬分阶段网报；下一考次具体起止时间请以招生考试中心最新通知为准，过期不补。",
        has_dynamic_deadline=True,
        official_url="https://zsks.fzu.edu.cn/info/1019/2601.htm",
        source_excerpt=(
            "《关于全国大学英语四、六级考试报名的通知》：报考六级需四级成绩≥425分；登录 cet-bm.neea.edu.cn 分阶段抢报并缴费，"
            "学籍修改前往晋江楼南315；每次报名通知单独发布，过期不补。"
        ),
        keywords="四六级,英语四级,英语六级,CET,CET4,CET6,425分,报名,抢考位,晋江楼,招生考试中心",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已对照 v4 知识库；因属单次考次通知，标记 MAY_EXPIRE 提醒核对当次最新通知。",
    )

    # 政策 8（新增 v4）：就业协议签订、盖章审批（v4 标明暑期通知可能过期 -> MAY_EXPIRE）
    _upsert_seed_policy(
        db,
        title="毕业生就业协议签订与盖章审批办理指南",
        matter_code="CAREER",
        matter_name="就业与离校",
        summary="说明全国高校毕业生去向登记系统（wq.ncss.cn）线上网签及旗山校区学生活动中心 202 室盖章流程。",
        department=dept_career,
        authority_level=2,
        policy_status="PUBLISHED",
        audiences=[
            ("EDUCATION_LEVEL", "本科"),
            ("EDUCATION_LEVEL", "硕士研究生"),
            ("EDUCATION_LEVEL", "博士研究生"),
        ],
        version_no="2026.07",
        publish_date=date(2026, 7, 10),
        expiry_status="MAY_EXPIRE",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "适用于应届毕业生。就业协议书、就业推荐表等相关就业材料须先经所在学院审核并签字盖章。"
            "（注：当前依据含暑期服务通知，学期常规盖章时间请同步留意“福大就业创业”公众号及学工部最新通知。）"
        ),
        process_text=(
            "1. 登录全国高校毕业生去向登记系统（https://wq.ncss.cn）完成线上网签登记\n"
            "2. 将就业协议书、推荐表及录用函交所在学院审核签字盖章\n"
            "3. 携带学院已盖章材料前往旗山校区学生活动中心 202 室办理学校盖章审批（暑期集中办理为每周三，学期常规时段请致电确认）"
        ),
        materials_text=(
            "《全国普通高等学校毕业生就业协议书》（三方协议）\n"
            "毕业生就业推荐表\n"
            "用人单位录用函（Offer，具体以当年通知为准）"
        ),
        location_text="旗山校区学生活动中心 202 室（咨询：0591-22866661；网签：https://wq.ncss.cn）",
        deadline_text="毕业季常规手续及寒暑假集中盖章时段以当年学生工作部（处）与就业中心最新通知为准。",
        has_dynamic_deadline=True,
        official_url="https://stuic.fzu.edu.cn/info/1025/7209.htm",
        source_excerpt=(
            "《福州大学就业服务通知》：通过全国高校毕业生去向登记系统（wq.ncss.cn）线上签约，材料经学院审核盖章后前往旗山校区学生活动中心202室办理学校盖章审批。"
        ),
        keywords="就业,三方协议,就业协议,盖章,网签,就业推荐表,录用函,毕业生,离校,wq.ncss.cn",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已对照 v4 知识库；因含暑期通知时效，标记 MAY_EXPIRE 提示确认最新值班时段。",
    )

    # 政策 9（新增 v4）：校园网认证登录与故障报修
    _upsert_seed_policy(
        db,
        title="福州大学校园网认证登录与故障报修指南",
        matter_code="CAMPUS_LIFE",
        matter_name="校园生活",
        summary="依据《福州大学校园网络使用须知》，说明 FZU 无线网认证、自助下线排障及旗山/铜盘校区报修电话。",
        department=dept_wxb,
        authority_level=1,
        policy_status="PUBLISHED",
        audiences=[
            ("EDUCATION_LEVEL", "本科"),
            ("EDUCATION_LEVEL", "专科"),
            ("EDUCATION_LEVEL", "硕士研究生"),
            ("EDUCATION_LEVEL", "博士研究生"),
        ],
        version_no="2023.09",
        publish_date=date(2023, 9, 5),
        expiry_status="VALID",
        last_verified_at=date(2026, 10, 19),
        conditions_text=(
            "拥有正式学籍的福州大学在校生均可使用统一身份认证学工号登录校园网。"
            "注意：学校官方明令禁止私接路由器，违规使用可能导致断网或限流。"
        ),
        process_text=(
            "1. 搜索并连接校园官方无线网络（SSID：FZU）\n"
            "2. 浏览器打开校园网自助服务平台（http://self.fzu.edu.cn:8080/selfservice），使用统一身份认证学工号与密码登录\n"
            "3. 若遇无法弹出认证页或登录冲突，在自助平台取消“无感知认证”并将旧设备强制下线后重新认证\n"
            "4. 若线路或宽带异常，直接致电智慧校园服务中心或联系对应运营商核查账号状态"
        ),
        materials_text=(
            "本人学工号\n"
            "福州大学统一身份认证密码"
        ),
        location_text="线上自助平台 http://self.fzu.edu.cn:8080/selfservice ；报修：旗山 0591-22866175 / 38267811，铜盘 0591-38255436",
        deadline_text="全天候随时线上自助办理，故障报修按工作日服务时间受理。",
        has_dynamic_deadline=False,
        official_url="https://wxb.fzu.edu.cn/info/1020/1931.htm",
        source_excerpt=(
            "《福州大学校园网络使用须知》：连接官方无线 WIFI（SSID：FZU），通过 http://self.fzu.edu.cn:8080/selfservice 自助认证或下线设备；"
            "官方禁止使用路由器，故障联系旗山校区 0591-22866175 / 38267811 或铜盘校区 38255436。"
        ),
        keywords="校园网,wifi,FZU,断网,认证,无感知,报修,路由器,自助服务,网信办,上网",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已对照 v4 知识库及网信办原文链接 1931.htm 核验通过。",
    )

    # 政策 10（待核验对照）：期末考试缓考申请（PENDING_VERIFY，用于演示证据门禁拦截 + 双人核验发布闭环）
    _upsert_seed_policy(
        db,
        title="本科生期末考试缓考申请与成绩认定流程（2026秋季待核验）",
        matter_code="ACADEMIC",
        matter_name="学籍与教务",
        summary="说明因病或突发不可抗力无法参加期末考试时的缓考申请时限、医院证明与教务系统提交步骤。",
        department=dept_jwch,
        authority_level=1,
        policy_status="PENDING_VERIFY",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2026.1-draft",
        publish_date=date(2026, 11, 1),
        expiry_status="VALID",
        last_verified_at=None,
        conditions_text=(
            "适用于因突发急病住院、直系亲属重大变故或考试时间冲突无法参加期末考试的全日制本科生；"
            "须在课程考试开始前提出申请，考后原则上不予补办缓考。"
        ),
        process_text=(
            "1. 在考试开始前登录教务管理系统提交缓考申请并打印《缓考申请表》\n"
            "2. 附上校医院或二级甲等及以上医院出具的急诊/住院证明（需医生签字并盖章）\n"
            "3. 经辅导员核实情况后提交所在学院教学办审核，再报教务处考试中心审批\n"
            "4. 审批通过后参加下学期初随补考安排进行的缓考，成绩按正考记入"
        ),
        materials_text=(
            "《福州大学本科生缓考申请表》\n"
            "校医院或二级甲等及以上医院诊断/急诊证明原件\n"
            "学院教学办与教务处考试中心审批签章"
        ),
        location_text="教务系统线上申请 + 所在学院教学办 + 行政北楼教务处",
        deadline_text="须在对应科目开考前提交；具体每学期缓考系统开放窗口以教务处当学期期末考试通知为准。",
        has_dynamic_deadline=True,
        official_url="https://jwch.fzu.edu.cn/",
        source_excerpt="（待核验草稿）本科生因病申请缓考须在考前提交医院证明并经学院及教务处审批，缓考成绩按正常考试评定。",
        keywords="缓考,期末考试,补考,缺考,生病考试,教务处",
        version_status="PENDING_VERIFY",
        editor_id=editor_id,
        verifier_id=None,
        verify_comment=None,
        update_existing_url_and_text=False,
    )

    # 政策 11（过期对照）：已过期的往年选课通知（EXPIRED，用于验证证据门禁拦截）
    _upsert_seed_policy(
        db,
        title="2024-2025学年第一学期本科生选课与退补选通知（历史过期样例）",
        matter_code="ACADEMIC",
        matter_name="学籍与教务",
        summary="往年选课安排归档记录，已标记为 EXPIRED，用于验证证据门禁不会将过期政策作为确定性依据。",
        department=dept_jwch,
        authority_level=2,
        policy_status="PUBLISHED",
        audiences=[("EDUCATION_LEVEL", "本科")],
        version_no="2024.1",
        publish_date=date(2024, 8, 25),
        expiry_status="EXPIRED",
        last_verified_at=date(2024, 8, 26),
        conditions_text="仅适用于2024-2025学年第一学期选课阶段，当前学期已失效。",
        process_text="1. 登录教务处选课系统完成正选\n2. 开学第一周进行退补选",
        materials_text="教务系统统一身份认证账号",
        location_text="教务处选课系统",
        deadline_text="2024年9月12日（已过期历史日期）",
        has_dynamic_deadline=True,
        official_url="https://jwch.fzu.edu.cn/",
        source_excerpt="（历史归档）2024-2025学年第一学期选课退补选通知，已超过有效期。",
        keywords="选课,退选,补选,退补选,选课时间,教务系统",
        version_status="PUBLISHED",
        editor_id=editor_id,
        verifier_id=verifier_id,
        verify_comment="已超过有效学期，标记为 EXPIRED 保留归档。",
        update_existing_url_and_text=False,
    )

    db.commit()


def _sync_staff_accounts(db: Session, admin_account: str, admin_pw: str) -> None:
    """幂等确保管理员账号与环境变量配置一致，避免旧库账号名或密码未同步。"""
    target_account = admin_account.strip() or "fuxiaotong"
    admin_user = db.execute(select(User).where(User.account == target_account)).scalar_one_or_none()
    legacy_admin = (
        db.execute(select(User).where(User.account == "admin_fzu")).scalar_one_or_none()
        if target_account != "admin_fzu"
        else None
    )
    if admin_user is None and legacy_admin is not None:
        legacy_admin.account = target_account
        admin_user = legacy_admin
    if admin_user is not None:
        admin_user.password_hash = hash_password(admin_pw)

    for staff_acc in ("editor_wang", "verifier_zhang"):
        staff = db.execute(select(User).where(User.account == staff_acc)).scalar_one_or_none()
        if staff is not None:
            staff.password_hash = hash_password(admin_pw)
    db.flush()


def seed_database(db: Session) -> None:
    """若数据库为空则初始化角色与预置账号，并幂等同步最新 v4 领域知识库。"""
    settings = get_settings()
    admin_account = settings.admin_account.strip() or "fuxiaotong"
    admin_pw = settings.admin_initial_password.strip() or "fzu2026"
    existing_roles = db.execute(select(Role)).scalars().all()
    if not existing_roles:
        roles = {
            "STUDENT": Role(role_code="STUDENT", role_name="在校学生"),
            "EDITOR": Role(role_code="EDITOR", role_name="政策录入员"),
            "VERIFIER": Role(role_code="VERIFIER", role_name="政策核验员"),
            "ADMIN": Role(role_code="ADMIN", role_name="系统管理员"),
        }
        db.add_all(roles.values())
        db.flush()

        student_pw = hash_password("fzu2026")
        staff_pw = hash_password(admin_pw)
        u_undergrad = User(account="student_lin", display_name="林同学", password_hash=student_pw)
        u_grad = User(account="student_chen", display_name="陈同学（研一）", password_hash=student_pw)
        u_editor = User(account="editor_wang", display_name="王老师（政策录入员）", password_hash=staff_pw)
        u_verifier = User(account="verifier_zhang", display_name="张老师（政策核验员）", password_hash=staff_pw)
        u_admin = User(account=admin_account, display_name="福晓通管理员", password_hash=staff_pw)
        db.add_all([u_undergrad, u_grad, u_editor, u_verifier, u_admin])
        db.flush()

        db.add_all([
            UserProfile(user_id=u_undergrad.user_id, education_level="本科", grade="大三", major="计算机科学与技术", campus="旗山校区", consent_version="v1.0"),
            UserProfile(user_id=u_grad.user_id, education_level="硕士研究生", grade="研一", major="软件工程", campus="旗山校区", consent_version="v1.0"),
            UserProfile(user_id=u_editor.user_id, education_level="本科", grade="大三", major="行政办公", campus="旗山校区", consent_version="v1.0"),
            UserProfile(user_id=u_verifier.user_id, education_level="本科", grade="大三", major="政策复核", campus="旗山校区", consent_version="v1.0"),
            UserProfile(user_id=u_admin.user_id, education_level="本科", grade="大三", major="系统运维", campus="旗山校区", consent_version="v1.0"),
        ])

        db.add_all([
            UserRole(user_id=u_undergrad.user_id, role_id=roles["STUDENT"].role_id),
            UserRole(user_id=u_grad.user_id, role_id=roles["STUDENT"].role_id),
            UserRole(user_id=u_editor.user_id, role_id=roles["STUDENT"].role_id),
            UserRole(user_id=u_editor.user_id, role_id=roles["EDITOR"].role_id),
            UserRole(user_id=u_verifier.user_id, role_id=roles["STUDENT"].role_id),
            UserRole(user_id=u_verifier.user_id, role_id=roles["VERIFIER"].role_id),
            UserRole(user_id=u_admin.user_id, role_id=roles["STUDENT"].role_id),
            UserRole(user_id=u_admin.user_id, role_id=roles["EDITOR"].role_id),
            UserRole(user_id=u_admin.user_id, role_id=roles["VERIFIER"].role_id),
            UserRole(user_id=u_admin.user_id, role_id=roles["ADMIN"].role_id),
        ])
        db.flush()
    else:
        _sync_staff_accounts(db, admin_account, admin_pw)

    editor = db.execute(select(User).where(User.account == "editor_wang")).scalar_one_or_none()
    verifier = db.execute(select(User).where(User.account == "verifier_zhang")).scalar_one_or_none()
    _sync_v4_knowledge_base(
        db,
        editor_id=editor.user_id if editor else None,
        verifier_id=verifier.user_id if verifier else None,
    )
