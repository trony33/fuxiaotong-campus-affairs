"""幂等种子数据初始化：预置角色、演示账号、已核验部门与福州大学校园政策知识库。"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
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


def _migrate_known_official_urls(db: Session) -> None:
    """幂等修正历史失效的部门/政策官方链接（例如学工部旧域名 xsc -> stuic）。"""
    changed = False
    for dept in db.execute(select(Department).where(Department.official_url == "https://xsc.fzu.edu.cn/")).scalars().all():
        dept.official_url = "https://stuic.fzu.edu.cn/"
        changed = True
    for pv in db.execute(select(PolicyVersion).where(PolicyVersion.official_url == "https://xsc.fzu.edu.cn/")).scalars().all():
        pv.official_url = "https://stuic.fzu.edu.cn/"
        changed = True
    for pv in db.execute(
        select(PolicyVersion).where(PolicyVersion.official_url == "https://jwch.fzu.edu.cn/info/1201/14309.htm")
    ).scalars().all():
        pv.official_url = "https://jwch.fzu.edu.cn/"
        changed = True
    if changed:
        db.commit()


def seed_database(db: Session) -> None:
    """若数据库为空则写入初始种子数据（幂等可重入）。"""
    existing_roles = db.execute(select(Role)).scalars().all()
    if existing_roles:
        _migrate_known_official_urls(db)
        return

    # 1. RBAC 角色
    roles = {
        "STUDENT": Role(role_code="STUDENT", role_name="在校学生"),
        "EDITOR": Role(role_code="EDITOR", role_name="政策录入员"),
        "VERIFIER": Role(role_code="VERIFIER", role_name="政策核验员"),
        "ADMIN": Role(role_code="ADMIN", role_name="系统管理员"),
    }
    db.add_all(roles.values())
    db.flush()

    # 2. 演示用户（方便发布会现场切换本科生、研究生、录入员与核验员）
    demo_pw = hash_password("fzu2026")
    u_undergrad = User(account="student_lin", display_name="林同学", password_hash=demo_pw)
    u_grad = User(account="student_chen", display_name="陈同学（研一）", password_hash=demo_pw)
    u_editor = User(account="editor_wang", display_name="王老师（政策录入员）", password_hash=demo_pw)
    u_verifier = User(account="verifier_zhang", display_name="张老师（政策核验员）", password_hash=demo_pw)
    u_admin = User(account="admin_fzu", display_name="福晓通管理员", password_hash=demo_pw)
    db.add_all([u_undergrad, u_grad, u_editor, u_verifier, u_admin])
    db.flush()

    # 画像（最小化收集）
    db.add_all([
        UserProfile(
            user_id=u_undergrad.user_id,
            education_level="本科",
            grade="大三",
            major="计算机科学与技术",
            campus="旗山校区",
            consent_version="v1.0",
        ),
        UserProfile(
            user_id=u_grad.user_id,
            education_level="硕士研究生",
            grade="研一",
            major="软件工程",
            campus="旗山校区",
            consent_version="v1.0",
        ),
        UserProfile(
            user_id=u_editor.user_id,
            education_level="本科",
            grade="大三",
            major="行政办公",
            campus="旗山校区",
            consent_version="v1.0",
        ),
        UserProfile(
            user_id=u_verifier.user_id,
            education_level="本科",
            grade="大三",
            major="政策复核",
            campus="旗山校区",
            consent_version="v1.0",
        ),
        UserProfile(
            user_id=u_admin.user_id,
            education_level="本科",
            grade="大三",
            major="系统运维",
            campus="旗山校区",
            consent_version="v1.0",
        ),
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

    # 3. 已核验学校部门与官方联系渠道
    dept_jwch = Department(
        name="福州大学教务处",
        phone="0591-22866858",
        office_location="旗山校区行政北楼西 101-118 室",
        official_url="https://jwch.fzu.edu.cn/",
        service_hours="工作日 08:20-11:40, 14:00-17:20",
        verified_at=date(2026, 10, 17),
        status="VERIFIED",
    )
    dept_xsc = Department(
        name="福州大学学生工作部（处）",
        phone="0591-22866660",
        office_location="旗山校区学生活动中心（素拓中心）一楼办事大厅",
        official_url="https://stuic.fzu.edu.cn/",
        service_hours="工作日 08:20-11:40, 14:00-17:20",
        verified_at=date(2026, 10, 17),
        status="VERIFIED",
    )
    dept_yjsy = Department(
        name="福州大学研究生院",
        phone="0591-22865505",
        office_location="旗山校区行政北楼东 201 室",
        official_url="https://yjsy.fzu.edu.cn/",
        service_hours="工作日 08:20-11:40, 14:00-17:20",
        verified_at=date(2026, 10, 18),
        status="VERIFIED",
    )
    db.add_all([dept_jwch, dept_xsc, dept_yjsy])
    db.flush()

    now_utc = datetime(2026, 10, 18, 8, 0, 0, tzinfo=timezone.utc)

    # 4. 结构化政策知识库（含已发布、动态日期、待核验、已过期对照，完整支持证据门禁演示）
    p_leave = Policy(
        matter_code="LEAVE",
        matter_name="请假与销假",
        title="福州大学本科生请假与销假管理办法（学生管理规定节选）",
        summary="规范全日制本科生病假、事假的申请条件、分级审批权限、任课教师告知及期满销假流程。",
        publisher_department_id=dept_jwch.department_id,
        authority_level=1,
        status="PUBLISHED",
    )
    db.add(p_leave)
    db.flush()
    db.add_all([
        PolicyAudience(policy_id=p_leave.policy_id, audience_type="EDUCATION_LEVEL", audience_value="本科"),
        PolicyAudience(policy_id=p_leave.policy_id, audience_type="CAMPUS", audience_value="全校区"),
    ])
    db.add(
        PolicyVersion(
            policy_id=p_leave.policy_id,
            version_no="2025.1",
            publish_date=date(2025, 9, 1),
            expiry_status="VALID",
            last_verified_at=date(2026, 10, 17),
            conditions_text=(
                "适用于全日制普通本科生。因病或因事不能参加正常教学活动须提前书面请假；"
                "病假须附校医院或二级甲等及以上医院诊断证明；事假原则上从严控制，须说明充分事由。"
                "分级审批规则：3天及以内由辅导员审批；超过3天至7天（含）由辅导员签署意见后报学院分管学生工作领导审批；"
                "超过7天或跨省离校须报学院审批并向学生工作部（处）/教务处备案。"
            ),
            process_text=(
                "1. 填写《福州大学学生请假申请表》（或学院指定线上请假单）并附证明材料\n"
                "2. 按请假天数提交分级审批（3天及以内辅导员审批；4-7天辅导员初审+分管院领导审批；7天以上学院审批并备案）\n"
                "3. 审批通过后将请假条复印件或电子凭证告知学院教学干事及对应任课教师\n"
                "4. 假期结束返校后2个工作日内，携带审批凭证前往辅导员处办理销假登记"
            ),
            materials_text=(
                "书面《学生请假申请表》\n"
                "校医院或二级甲等及以上医院诊断证明/病历本（病假必需）\n"
                "事假相关佐证材料（如竞赛通知、家庭情况说明等，事假适用）\n"
                "辅导员及学院分管领导审批意见记录\n"
                "返校销假登记回执"
            ),
            location_text="所在学院学生工作办公室（辅导员处）及学院教务办",
            deadline_text="须在离校或停课前办理；突发急病可先向辅导员报备，并于返校后3个工作日内补办手续并销假。",
            has_dynamic_deadline=False,
            official_url="https://jwch.fzu.edu.cn/",
            source_excerpt=(
                "《福州大学学生管理规定》：学生因病、因事请假须办理书面手续。病假须附校医院或二级甲等以上医院证明；"
                "3天及以内由辅导员批准，超过3天报分管院领导批准；审批后须告知任课教师，期满后及时办理销假。"
            ),
            keywords="请假,销假,病假,事假,医院证明,辅导员,审批,几天,请假条,本科生",
            status="PUBLISHED",
            created_by=u_editor.user_id,
            verified_by=u_verifier.user_id,
            verified_at=now_utc,
            verify_comment="已对照教务处官网《福州大学学生管理规定》核验通过。",
        )
    )

    # 政策 2：国家奖学金与励志/助学金兼得规则（已发布，动态截止日期）
    p_nat_sch = Policy(
        matter_code="SCHOLARSHIP",
        matter_name="奖助学金",
        title="本科生国家奖学金、国家励志奖学金与国家助学金资助及兼得规则",
        summary="明确本科生国家级奖助学金的申请对象、核心互斥（兼得）规则及评审基本程序；年度申报时间以当年正式通知为准。",
        publisher_department_id=dept_xsc.department_id,
        authority_level=1,
        status="PUBLISHED",
    )
    db.add(p_nat_sch)
    db.flush()
    db.add_all([
        PolicyAudience(policy_id=p_nat_sch.policy_id, audience_type="EDUCATION_LEVEL", audience_value="本科"),
    ])
    db.add(
        PolicyVersion(
            policy_id=p_nat_sch.policy_id,
            version_no="2025.2",
            publish_date=date(2025, 9, 15),
            expiry_status="VALID",
            last_verified_at=date(2026, 10, 17),
            conditions_text=(
                "适用于全日制普通本科二年级及以上在校生（国家助学金覆盖各年级家庭经济困难本科生）。"
                "【兼得规则】同一学年内，获得国家奖学金的家庭经济困难学生可以同时申请并获得国家助学金，"
                "但不能同时获得国家励志奖学金；国家励志奖学金与国家助学金在满足各自认定条件时可同时申请并兼得。"
                "研究生国家奖学金遵循《研究生国家奖学金评审办法》，不适用本科生规则。"
            ),
            process_text=(
                "1. 关注学生工作部（处）及所在学院发布的当学年评审通知，核对本人家庭经济困难认定与成绩排名要求\n"
                "2. 在学工系统或指定入口提交申请表，并按要求准备成绩单及获奖佐证\n"
                "3. 学院评审工作小组初评并在院内公示（通常不少于5个工作日）\n"
                "4. 学校学生资助管理中心复核并全校公示，无异议后上报评审结果"
            ),
            materials_text=(
                "《国家奖学金/励志奖学金申请审批表》（按当年模板双面打印）\n"
                "教务处盖章的上一学年完整成绩单及专业排名证明\n"
                "家庭经济困难认定结果证明（申请国家励志奖学金或国家助学金必需）\n"
                "省级及以上学科竞赛/科研论文/荣誉证书复印件（申请国家奖学金加分佐证）"
            ),
            location_text="所在学院学生工作办公室 → 旗山校区学生资助管理中心（学生活动中心一楼）",
            deadline_text="【动态日期未锁定】具体申报起止与学院材料截止日期以学生工作部（处）及所在学院当年正式评审通知为准，系统不根据往年时间推测。",
            has_dynamic_deadline=True,
            official_url="https://stuic.fzu.edu.cn/",
            source_excerpt=(
                "依据国家及福州大学本科生资助管理细则：同一学年内，国家奖学金与国家励志奖学金不可兼得；"
                "符合家庭经济困难认定条件者，国家奖学金或国家励志奖学金均可与国家助学金同时获得。"
            ),
            keywords="国家奖学金,国家励志奖学金,国家助学金,奖学金,助学金,兼得,同时拿,互斥,资助,本科生",
            status="PUBLISHED",
            created_by=u_editor.user_id,
            verified_by=u_verifier.user_id,
            verified_at=now_utc,
            verify_comment="已核对资助互斥规则；年度截止日期标记为动态日期，防止模型推测。",
        )
    )

    # 政策 3：优秀学生综合奖学金（已发布，动态日期）
    p_comp_sch = Policy(
        matter_code="SCHOLARSHIP",
        matter_name="奖助学金",
        title="福州大学本科生优秀学生综合奖学金评定办法",
        summary="说明本科生优秀学生综合奖学金的一、二、三等奖评定条件、综测计算、公示与发放流程。",
        publisher_department_id=dept_xsc.department_id,
        authority_level=1,
        status="PUBLISHED",
    )
    db.add(p_comp_sch)
    db.flush()
    db.add(PolicyAudience(policy_id=p_comp_sch.policy_id, audience_type="EDUCATION_LEVEL", audience_value="本科"))
    db.add(
        PolicyVersion(
            policy_id=p_comp_sch.policy_id,
            version_no="2025.1",
            publish_date=date(2025, 9, 10),
            expiry_status="VALID",
            last_verified_at=date(2026, 10, 16),
            conditions_text=(
                "适用于全日制普通本科在校生。参评学期/学年内无违纪处分、所有必修课程考核合格（无挂科记录），"
                "且综合素质测评成绩及学业成绩排名达到所在年级专业规定比例，体质健康测试达标。"
            ),
            process_text=(
                "1. 核对本人当学期/学年教务成绩及班级综合素质测评公示结果\n"
                "2. 在学院规定时间内于学工系统确认综测加分项并提交综合奖学金申请\n"
                "3. 班级评议小组与学院奖学金评审委员会审核并公示拟获奖名单\n"
                "4. 学校复核并公示无异议后，由财务处统一发放到学生本人绑定银行卡"
            ),
            materials_text=(
                "综合素质测评个人加分佐证材料（竞赛获奖、社会实践、志愿服务证明等）\n"
                "学工系统导出的综合奖学金评定确认表\n"
                "校园卡/本人名下学校登记的一类银行卡信息核对"
            ),
            location_text="所在学院学工办及学工系统线上办理",
            deadline_text="【动态日期未锁定】本年度优秀学生综合奖学金具体评定及截止时间须以学工部（处）和所在学院最新通知为准。",
            has_dynamic_deadline=True,
            official_url="https://stuic.fzu.edu.cn/",
            source_excerpt=(
                "《福州大学优秀学生综合奖学金评定办法》：参评学生须无不及格必修课程且无纪律处分，"
                "按学业成绩与综合素质测评综合排名评定等级，具体评定日程以当年通知为准。"
            ),
            keywords="优秀学生综合奖学金,综合奖学金,综测,奖学金,挂科,评定,截止时间,一等奖,二等奖,三等奖",
            status="PUBLISHED",
            created_by=u_editor.user_id,
            verified_by=u_verifier.user_id,
            verified_at=now_utc,
            verify_comment="规则核验完成，年度时间明确为动态字段。",
        )
    )

    # 政策 4：研究生请假与离校规定（专门区分“硕士研究生/博士研究生”画像）
    p_grad_leave = Policy(
        matter_code="LEAVE",
        matter_name="请假与销假",
        title="福州大学研究生请假、离校与销假管理细则",
        summary="面向全日制硕士/博士研究生，强调导师意见前置审批与培养单位/研究生院分级备案要求。",
        publisher_department_id=dept_yjsy.department_id,
        authority_level=1,
        status="PUBLISHED",
    )
    db.add(p_grad_leave)
    db.flush()
    db.add_all([
        PolicyAudience(policy_id=p_grad_leave.policy_id, audience_type="EDUCATION_LEVEL", audience_value="硕士研究生"),
        PolicyAudience(policy_id=p_grad_leave.policy_id, audience_type="EDUCATION_LEVEL", audience_value="博士研究生"),
    ])
    db.add(
        PolicyVersion(
            policy_id=p_grad_leave.policy_id,
            version_no="2025.1",
            publish_date=date(2025, 9, 5),
            expiry_status="VALID",
            last_verified_at=date(2026, 10, 18),
            conditions_text=(
                "适用于全日制硕士研究生与博士研究生。与本科生不同，研究生请假无论天数长短均须先经指导教师（导师）同意；"
                "3天及以内由导师审批并报学院研究生辅导员备案；超过3天至14天由导师和学院分管研究生工作领导审批；"
                "超过14天须报研究生院培养办审批备案。"
            ),
            process_text=(
                "1. 填写《福州大学研究生请假审批表》，说明科研/课程安排并附医院证明或出差/事假说明\n"
                "2. 首先提交指导教师（导师）签字同意\n"
                "3. 按天数提交学院研究生辅导员、分管副院长审批（超14天报研究生院备案）\n"
                "4. 若涉及研究生课程，提前向任课教师请假；返校后及时向导师与学院办销假"
            ),
            materials_text=(
                "《福州大学研究生请假审批表》（含导师签字栏）\n"
                "二级甲等以上医院证明（病假必需）或学术会议/科研调研证明（公假适用）\n"
                "学院研究生管理部门审批与销假登记记录"
            ),
            location_text="导师处 → 所在学院研究生工作办公室 → 旗山校区行政北楼东 201 研究生院（超14天）",
            deadline_text="须提前办理并获导师签字同意；返校后2个工作日内完成销假。",
            has_dynamic_deadline=False,
            official_url="https://yjsy.fzu.edu.cn/",
            source_excerpt=(
                "《福州大学研究生学籍与请假管理细则》：研究生请假须先取得指导教师同意，再按请假天数履行学院及研究生院分级审批与返校销假手续。"
            ),
            keywords="研究生,硕士,博士,请假,销假,导师签字,离校,病假,事假",
            status="PUBLISHED",
            created_by=u_editor.user_id,
            verified_by=u_verifier.user_id,
            verified_at=now_utc,
            verify_comment="已核对研究生院规定，重点突出导师前置审批差异。",
        )
    )

    # 政策 5：考试缓考与补考办理指南（PENDING_VERIFY 待核验 —— 用于现场演示证据门禁拦截 + 管理端双人核验发布后立即生效！）
    p_exam_pending = Policy(
        matter_code="ACADEMIC",
        matter_name="考试与选课",
        title="本科生期末考试缓考申请与成绩认定流程（2026秋季待核验）",
        summary="说明因病或突发不可抗力无法参加期末考试时的缓考申请时限、医院证明与教务系统提交步骤。",
        publisher_department_id=dept_jwch.department_id,
        authority_level=1,
        status="PENDING_VERIFY",
    )
    db.add(p_exam_pending)
    db.flush()
    db.add(PolicyAudience(policy_id=p_exam_pending.policy_id, audience_type="EDUCATION_LEVEL", audience_value="本科"))
    db.add(
        PolicyVersion(
            policy_id=p_exam_pending.policy_id,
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
            location_text="教务系统线上申请 + 所在学院教学办 + 行政北楼教务处考试中心",
            deadline_text="须在对应科目开考前提交；具体每学期缓考系统开放窗口以教务处当学期期末考试通知为准。",
            has_dynamic_deadline=True,
            official_url="https://jwch.fzu.edu.cn/",
            source_excerpt=(
                "（待核验草稿）本科生因病申请缓考须在考前提交医院证明并经学院及教务处审批，缓考成绩按正常考试评定。"
            ),
            keywords="缓考,期末考试,补考,缺考,生病考试,教务处,考试报名",
            status="PENDING_VERIFY",
            created_by=u_editor.user_id,
            verified_by=None,
            verified_at=None,
            verify_comment=None,
        )
    )

    # 政策 6：已过期的往年选课通知（用于演示证据门禁对 EXPIRED 版本的自动拦截）
    p_expired_course = Policy(
        matter_code="ACADEMIC",
        matter_name="考试与选课",
        title="2024-2025学年第一学期本科生选课与退补选通知（历史过期样例）",
        summary="往年选课安排归档记录，已标记为 EXPIRED，用于验证证据门禁不会将过期政策作为确定性依据。",
        publisher_department_id=dept_jwch.department_id,
        authority_level=2,
        status="PUBLISHED",
    )
    db.add(p_expired_course)
    db.flush()
    db.add(PolicyAudience(policy_id=p_expired_course.policy_id, audience_type="EDUCATION_LEVEL", audience_value="本科"))
    db.add(
        PolicyVersion(
            policy_id=p_expired_course.policy_id,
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
            status="PUBLISHED",
            created_by=u_editor.user_id,
            verified_by=u_verifier.user_id,
            verified_at=now_utc,
            verify_comment="已超过有效学期，标记为 EXPIRED 保留归档。",
        )
    )

    db.commit()
