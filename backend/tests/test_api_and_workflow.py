"""后端 REST API 契约、权限隔离、双人核验与端到端垂直闭环集成测试。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import auth_headers


def test_health_and_auth_endpoints(client):
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # 错误密码拒绝登录
    bad = client.post("/api/v1/auth/login", json={"account": "student_lin", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["code"] == "INVALID_CREDENTIALS"

    # 正确密码登录并校验 /me
    good = client.post("/api/v1/auth/login", json={"account": "student_lin", "password": "fzu2026"})
    assert good.status_code == 200
    token = good.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["account"] == "student_lin"
    assert me.json()["profile"]["education_level"] == "本科"


def test_end_to_end_clarification_agent_checklist_reminder_feedback_flow(client):
    headers = auth_headers(client, "student_lin")

    # 1. 新建会话并发送缺条件问题，验证主动追问
    conv_resp = client.post("/api/v1/conversations", json={"title": "病假咨询测试"}, headers=headers)
    assert conv_resp.status_code == 201
    cid = conv_resp.json()["conversation_id"]

    turn1 = client.post(f"/api/v1/conversations/{cid}/messages", json={"question": "我想请假，怎么办理，谁审批？"}, headers=headers)
    assert turn1.status_code == 200
    s1 = turn1.json()["assistant_message"]["structured"]
    assert s1["needs_clarification"] is True
    assert s1["gate_result"] == "CLARIFY"

    # 2. 第二轮补充“病假5天”，验证上下文合并、受控工具追踪与不可变版本引用
    turn2 = client.post(f"/api/v1/conversations/{cid}/messages", json={"question": "病假5天"}, headers=headers)
    assert turn2.status_code == 200
    s2 = turn2.json()["assistant_message"]["structured"]
    assert s2["needs_clarification"] is False
    assert s2["gate_result"] == "PASS"
    assert "分管学生工作领导" in s2["answer"]
    assert len(s2["citations"]) >= 1
    assert len(s2["tool_traces"]) >= 2
    assert any(t["tool_name"] == "PolicySearchTool" for t in s2["tool_traces"])
    assert any(t["tool_name"] == "ChecklistTool" for t in s2["tool_traces"])

    # 3. 用户确认后创建材料清单、勾选条目并导出 Markdown
    cl_resp = client.post(
        "/api/v1/checklists",
        json={
            "title": "病假5天材料准备",
            "policy_id": s2["primary_policy_id"],
            "items": s2["materials"],
        },
        headers=headers,
    )
    assert cl_resp.status_code == 201
    cl = cl_resp.json()
    first_item_id = cl["items"][0]["item_id"]

    patch_resp = client.patch(
        f"/api/v1/checklists/{cl['checklist_id']}/items/{first_item_id}",
        json={"completed": True, "note": "已打印"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["items"][0]["completed"] is True

    export_resp = client.get(f"/api/v1/checklists/{cl['checklist_id']}/export", headers=headers)
    assert export_resp.status_code == 200
    assert "- [x] " in export_resp.text

    # 4. 确认创建提醒：测试过去时间被拦截 + 幂等键防重
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    bad_rem = client.post(
        "/api/v1/reminders",
        json={"title": "过期提醒测试", "remind_at": past_iso},
        headers=headers,
    )
    assert bad_rem.status_code == 400
    assert bad_rem.json()["code"] == "INVALID_REMIND_TIME"

    future_iso = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    rem1 = client.post(
        "/api/v1/reminders",
        json={"title": "返校销假提醒", "remind_at": future_iso, "idempotency_key": "idem-leave-001"},
        headers=headers,
    )
    assert rem1.status_code == 201
    rem2 = client.post(
        "/api/v1/reminders",
        json={"title": "返校销假提醒", "remind_at": future_iso, "idempotency_key": "idem-leave-001"},
        headers=headers,
    )
    assert rem2.status_code == 200
    assert rem1.json()["reminder_id"] == rem2.json()["reminder_id"]

    # 5. 提交问题反馈
    fb = client.post(
        "/api/v1/feedback",
        json={
            "message_id": turn2.json()["assistant_message"]["message_id"],
            "reason_code": "OTHER",
            "description": "建议补充校医院开具诊断证明的挂号窗口信息",
        },
        headers=headers,
    )
    assert fb.status_code == 201
    assert fb.json()["status"] == "PENDING"


def test_user_data_isolation_for_conversations_and_checklists(client):
    h_lin = auth_headers(client, "student_lin")
    h_chen = auth_headers(client, "student_chen")

    cid = client.post("/api/v1/conversations", json={"title": "林同学私密会话"}, headers=h_lin).json()["conversation_id"]
    cl_id = client.post(
        "/api/v1/checklists",
        json={"title": "林同学清单", "items": ["申请表"]},
        headers=h_lin,
    ).json()["checklist_id"]

    # 陈同学越权访问林同学会话与清单必须返回 403
    assert client.get(f"/api/v1/conversations/{cid}", headers=h_chen).status_code == 403
    assert client.delete(f"/api/v1/checklists/{cl_id}", headers=h_chen).status_code == 403


def test_profile_differentiation_and_ab_compare_endpoint(client):
    h_chen = auth_headers(client, "student_chen")
    cid = client.post("/api/v1/conversations", json={}, headers=h_chen).json()["conversation_id"]
    res = client.post(
        f"/api/v1/conversations/{cid}/messages",
        json={"question": "请假5天怎么审批？"},
        headers=h_chen,
    )
    assert res.status_code == 200
    ans = res.json()["assistant_message"]["structured"]
    assert ans["gate_result"] == "PASS"
    assert "导师" in ans["answer"]

    # A/B 领域定制对比接口
    cmp_resp = client.post(
        "/api/v1/agent/compare",
        json={"question": "今年优秀学生综合奖学金什么时候截止？"},
        headers=auth_headers(client, "student_lin"),
    )
    assert cmp_resp.status_code == 200
    body = cmp_resp.json()
    assert body["baseline"]["has_citations"] is False
    assert len(body["baseline"]["risks_exposed"]) >= 2
    assert body["domain_agent"]["gate_result"] == "WARN"
    assert len(body["domain_agent"]["citations"]) >= 1


def test_admin_rbac_dual_verification_and_immutable_citation_invariant(client):
    h_student = auth_headers(client, "student_lin")
    h_editor = auth_headers(client, "editor_wang")
    h_verifier = auth_headers(client, "verifier_zhang")

    # 1. 普通学生禁止访问管理端
    assert client.get("/api/v1/admin/stats", headers=h_student).status_code == 403

    # 2. 找到预置的“待核验”缓考政策（由 editor_wang 录入）
    admin_policies = client.get("/api/v1/admin/policies", headers=h_editor).json()
    pending_exam = next(p for p in admin_policies if "缓考" in p["title"])
    pending_vid = pending_exam["latest_version"]["policy_version_id"]

    # 3. 录入员无核验角色 / 禁止自审
    self_verify = client.post(
        f"/api/v1/admin/policies/{pending_exam['policy_id']}/verify",
        json={"policy_version_id": pending_vid, "approved": True, "comment": "尝试自审"},
        headers=h_editor,
    )
    assert self_verify.status_code == 403

    # 4. 即使使用同时拥有 EDITOR+VERIFIER 角色的管理员新建草稿，也不能核验自己新建的草稿（双人核验硬约束）
    h_admin = auth_headers(client, "fuxiaotong")
    depts = client.get("/api/v1/departments", headers=h_admin).json()
    created_draft = client.post(
        "/api/v1/admin/policies/drafts",
        json={
            "matter_code": "ACADEMIC",
            "matter_name": "考试与选课",
            "title": "本科生辅修与双学位报名指引",
            "summary": "说明本科生申请修读辅修专业的基本条件与报名流程。",
            "publisher_department_id": depts[0]["department_id"],
            "version_no": "2026.1",
            "conditions_text": "主修专业成绩合格且学有余力的全日制本科生。",
            "process_text": "1. 教务系统提交报名\n2. 学院审核确认",
            "materials_text": "辅修报名表\n主修成绩单",
            "official_url": "https://jwch.fzu.edu.cn/",
            "source_excerpt": "辅修报名须经教务处统一组织审核。",
            "keywords": "辅修,双学位",
            "education_levels": ["本科"],
        },
        headers=h_admin,
    )
    assert created_draft.status_code == 201
    draft_pol_id = created_draft.json()["policy_id"]
    draft_ver_id = created_draft.json()["latest_version"]["policy_version_id"]

    admin_self_verify = client.post(
        f"/api/v1/admin/policies/{draft_pol_id}/verify",
        json={"policy_version_id": draft_ver_id, "approved": True, "comment": "自己审自己"},
        headers=h_admin,
    )
    assert admin_self_verify.status_code == 403
    assert admin_self_verify.json()["code"] == "SEPARATION_OF_DUTIES_VIOLATION"

    # 5. 由另一位核验员（verifier_zhang）对缓考政策核验通过并发布
    v_ok = client.post(
        f"/api/v1/admin/policies/{pending_exam['policy_id']}/verify",
        json={"policy_version_id": pending_vid, "approved": True, "comment": "已对照教务处正式文件核验"},
        headers=h_verifier,
    )
    assert v_ok.status_code == 200
    pub_ok = client.post(
        f"/api/v1/admin/policies/{pending_exam['policy_id']}/publish",
        json={"policy_version_id": pending_vid},
        headers=h_verifier,
    )
    assert pub_ok.status_code == 200
    assert pub_ok.json()["status"] == "PUBLISHED"

    # 6. 发布后学生端提问“期末生病怎么申请缓考”，立即从被拦截转为命中已核验版本
    cid = client.post("/api/v1/conversations", json={}, headers=h_student).json()["conversation_id"]
    ans_after = client.post(
        f"/api/v1/conversations/{cid}/messages",
        json={"question": "期末生病怎么申请缓考？需要什么材料？"},
        headers=h_student,
    ).json()["assistant_message"]["structured"]
    assert ans_after["gate_result"] == "PASS"
    cited_old_vid = ans_after["citations"][0]["policy_version_id"]
    assert cited_old_vid == pending_vid

    # 7. 不变量验证：为该政策新增 v2026.2 草稿并由核验员发布，历史会话的引用仍指向旧版本不被静默覆盖
    new_ver = client.post(
        "/api/v1/admin/policies/drafts",
        json={
            "policy_id": pending_exam["policy_id"],
            "matter_code": "ACADEMIC",
            "matter_name": "考试与选课",
            "title": pending_exam["title"],
            "summary": pending_exam["summary"],
            "publisher_department_id": pending_exam["department"]["department_id"],
            "version_no": "2026.2",
            "conditions_text": "2026.2 修订版缓考条件。",
            "process_text": "1. 考前在线申请\n2. 学院与教务处审批",
            "materials_text": "缓考申请表\n医院证明",
            "official_url": "https://jwch.fzu.edu.cn/",
            "source_excerpt": "2026.2 修订版缓考原文片段。",
            "keywords": "缓考,期末考试",
            "education_levels": ["本科"],
        },
        headers=h_editor,
    )
    assert new_ver.status_code == 201
    new_vid = new_ver.json()["latest_version"]["policy_version_id"]
    assert client.post(
        f"/api/v1/admin/policies/{pending_exam['policy_id']}/verify",
        json={"policy_version_id": new_vid, "approved": True, "comment": "复核修订版通过"},
        headers=h_verifier,
    ).status_code == 200
    assert client.post(
        f"/api/v1/admin/policies/{pending_exam['policy_id']}/publish",
        json={"policy_version_id": new_vid},
        headers=h_verifier,
    ).status_code == 200

    # 回查历史会话消息，引用版本号仍为旧版本 2026.1-draft，确保审计不可篡改
    hist = client.get(f"/api/v1/conversations/{cid}", headers=h_student).json()
    old_assistant_msg = [m for m in hist["messages"] if m["role"] == "ASSISTANT"][0]
    assert old_assistant_msg["structured"]["citations"][0]["policy_version_id"] == pending_vid
    assert old_assistant_msg["structured"]["citations"][0]["version_no"] == "2026.1-draft"


def test_profile_policies_favorites_and_admin_feedback_audit_flow(client):
    h_student = auth_headers(client, "student_lin")
    h_verifier = auth_headers(client, "verifier_zhang")

    # 1. 画像读取、更新与清除
    p0 = client.get("/api/v1/me/profile", headers=h_student)
    assert p0.status_code == 200
    assert p0.json()["education_level"] == "本科"

    p1 = client.patch(
        "/api/v1/me/profile",
        json={"education_level": "硕士研究生", "grade": "研一", "campus": "旗山校区"},
        headers=h_student,
    )
    assert p1.status_code == 200
    assert p1.json()["education_level"] == "硕士研究生"

    # 2. 按画像筛选政策目录与详情查看
    pols_match = client.get("/api/v1/policies?only_profile_match=true", headers=h_student).json()
    assert len(pols_match) >= 1
    assert all(p["matches_profile"] is True for p in pols_match)

    target_pid = pols_match[0]["policy_id"]
    detail = client.get(f"/api/v1/policies/{target_pid}", headers=h_student)
    assert detail.status_code == 200
    assert detail.json()["department"]["status"] == "VERIFIED"

    # 3. 收藏与取消收藏
    fav_add = client.post("/api/v1/favorites", json={"target_type": "POLICY", "target_id": target_pid}, headers=h_student)
    assert fav_add.status_code == 201
    favs = client.get("/api/v1/favorites", headers=h_student).json()
    assert any(f["target_id"] == target_pid for f in favs)
    assert client.delete(f"/api/v1/favorites/{target_pid}", headers=h_student).status_code == 204

    # 4. 清除画像
    cleared = client.delete("/api/v1/me/profile", headers=h_student)
    assert cleared.status_code == 200
    assert cleared.json()["education_level"] is None

    # 5. 提交反馈并由核验员处理 + 检查统计、审计日志与工具调用日志
    fb = client.post(
        "/api/v1/feedback",
        json={"reason_code": "MISSING_SOURCE", "description": "希望能附上研究生院请假表下载入口"},
        headers=h_student,
    ).json()
    assert len(client.get("/api/v1/feedback", headers=h_student).json()) >= 1

    handled = client.patch(
        f"/api/v1/admin/feedbacks/{fb['feedback_id']}",
        json={"status": "RESOLVED", "handled_note": "已确认官网入口并排入下版更新"},
        headers=h_verifier,
    )
    assert handled.status_code == 200
    assert handled.json()["status"] == "RESOLVED"

    stats = client.get("/api/v1/admin/stats", headers=h_verifier)
    assert stats.status_code == 200
    assert stats.json()["total_policies"] >= 6

    audits = client.get("/api/v1/admin/audit-logs", headers=h_verifier).json()
    assert any(a["action"] == "HANDLE_FEEDBACK" for a in audits)
    tool_logs = client.get("/api/v1/admin/tool-logs", headers=h_verifier).json()
    assert any(t["tool_name"] == "FeedbackTool" for t in tool_logs)


def test_student_self_registration_login_and_isolation(client):
    # 1. 新同学注册专属账号
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "account": "102409999",
            "display_name": "测试新同学",
            "password": "mySecretPassword123",
            "education_level": "本科",
            "grade": "大二",
            "major": "人工智能",
            "campus": "旗山校区",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    assert reg.json()["user"]["roles"] == ["STUDENT"]
    assert reg.json()["user"]["profile"]["major"] == "人工智能"

    # 2. 重复学号注册必须返回 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"account": "102409999", "display_name": "重名", "password": "anotherPassword"},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "ACCOUNT_ALREADY_EXISTS"

    # 3. 使用刚才注册的密码登录
    login = client.post("/api/v1/auth/login", json={"account": "102409999", "password": "mySecretPassword123"})
    assert login.status_code == 200
    h_new = {"Authorization": f"Bearer {token}"}

    # 4. 新注册同学不能访问管理端，且仅能看到自己创建的清单
    assert client.get("/api/v1/admin/stats", headers=h_new).status_code == 403
    cl_new = client.post("/api/v1/checklists", json={"title": "我的专属清单", "items": ["成绩单"]}, headers=h_new)
    assert cl_new.status_code == 201
    h_lin = auth_headers(client, "student_lin")
    lin_lists = client.get("/api/v1/checklists", headers=h_lin).json()
    assert all(c["title"] != "我的专属清单" for c in lin_lists)


def test_demo_switch_blocks_privileged_admin_accounts(client):
    """生产安全红线：任何人禁止通过 demo-switch 免密切换管理员/录入员/核验员。"""
    demo_list = client.get("/api/v1/auth/demo-accounts").json()
    demo_names = {item["account"] for item in demo_list}
    assert "fuxiaotong" not in demo_names
    assert "editor_wang" not in demo_names
    assert "verifier_zhang" not in demo_names

    for privileged in ("fuxiaotong", "admin_fzu", "editor_wang", "verifier_zhang"):
        resp = client.post("/api/v1/auth/demo-switch", json={"account": privileged})
        assert resp.status_code == 403
        assert resp.json()["code"] == "FORBIDDEN_PRIVILEGED_SWITCH"

    # 普通访客学生账号仍可免密试用
    ok = client.post("/api/v1/auth/demo-switch", json={"account": "student_lin"})
    assert ok.status_code == 200
    assert ok.json()["user"]["roles"] == ["STUDENT"]


def test_feishu_v4_policies_and_official_urls(client):
    h_lin = auth_headers(client, "student_lin")
    cid = client.post("/api/v1/conversations", json={"title": "v4政策验证"}, headers=h_lin).json()["conversation_id"]

    cases = [
        ("本科生转专业有什么条件？", "PASS", "14307.htm"),
        ("校园网连不上或无法弹出认证页怎么办？", "PASS", "1931.htm"),
        ("四六级考试怎么报名？六级有什么分数要求？", "WARN", "2601.htm"),
        ("毕业就业协议怎么网签和盖章？", "WARN", "7209.htm"),
        ("本科生怎么申请休学和复学？", "PASS", "14309.htm"),
    ]
    for question, expected_gate, expected_url_part in cases:
        res = client.post(f"/api/v1/conversations/{cid}/messages", json={"question": question}, headers=h_lin)
        assert res.status_code == 200
        ans = res.json()["assistant_message"]["structured"]
        assert ans["gate_result"] == expected_gate, (question, ans)
        assert len(ans["citations"]) >= 1
        assert expected_url_part in ans["citations"][0]["official_url"]



