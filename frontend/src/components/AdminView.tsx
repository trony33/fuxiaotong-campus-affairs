import React, { useEffect, useState } from 'react';
import { api } from '../api';
import type { AdminStats, AuditLog, Department, Feedback, PolicyDetail, ToolTrace, UserSummary } from '../types';

interface Props {
  user: UserSummary;
  departments: Department[];
  onSwitchAccount: (account: string) => Promise<void>;
  onToast: (msg: string) => void;
  onDataChanged: () => void;
}

export const AdminView: React.FC<Props> = ({
  user,
  departments,
  onSwitchAccount,
  onToast,
  onDataChanged,
}) => {
  const hasAdminAccess = user.roles.some((r) => ['EDITOR', 'VERIFIER', 'ADMIN'].includes(r));
  const isEditor = user.roles.some((r) => ['EDITOR', 'ADMIN'].includes(r));
  const isVerifier = user.roles.some((r) => ['VERIFIER', 'ADMIN'].includes(r));

  const [tab, setTab] = useState<'policies' | 'feedbacks' | 'audits' | 'tools'>('policies');
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [policies, setPolicies] = useState<PolicyDetail[]>([]);
  const [feedbacks, setFeedbacks] = useState<Feedback[]>([]);
  const [audits, setAudits] = useState<AuditLog[]>([]);
  const [toolLogs, setToolLogs] = useState<ToolTrace[]>([]);
  const [showDraftModal, setShowDraftModal] = useState(false);

  const [draft, setDraft] = useState({
    matter_code: 'ACADEMIC',
    matter_name: '考试与选课',
    title: '',
    summary: '',
    publisher_department_id: departments[0]?.department_id || 1,
    version_no: '2026.2',
    conditions_text: '',
    process_text: '',
    materials_text: '',
    location_text: '所在学院教学办 / 教务处',
    deadline_text: '具体截止时间以教务处当年通知为准',
    has_dynamic_deadline: true,
    official_url: 'https://jwch.fzu.edu.cn/',
    source_excerpt: '',
    keywords: '',
    education_level: '本科',
  });

  const loadAdminData = async () => {
    if (!hasAdminAccess) return;
    try {
      const [s, p, f, a, t] = await Promise.all([
        api.adminStats(),
        api.adminPolicies(),
        api.adminFeedbacks(),
        api.adminAuditLogs(),
        api.adminToolLogs(),
      ]);
      setStats(s);
      setPolicies(p);
      setFeedbacks(f);
      setAudits(a);
      setToolLogs(t);
    } catch (err: any) {
      onToast(err?.message || '管理端数据加载失败');
    }
  };

  useEffect(() => {
    loadAdminData();
  }, [user.user_id, hasAdminAccess]);

  if (!hasAdminAccess) {
    return (
      <div className="page-wrap">
        <div className="card" style={{ maxWidth: 680 }}>
          <div className="eyebrow">RBAC 权限边界保护</div>
          <h2>当前账号（{user.display_name}）为普通学生角色</h2>
          <p>
            依据系统设计书的 RBAC 最小权限原则，政策录入、双人核验与发布仅对「政策录入员」「政策核验员」或「管理员」开放。
            你可以一键切换至演示管理账号，现场体验“录入 → 禁止自审拦截 → 切换核验员通过发布 → 学生问答立即可查”完整闭环：
          </p>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 14 }}>
            <button className="primary-button" onClick={() => onSwitchAccount('editor_wang')}>
              切换为：王老师（政策录入员）
            </button>
            <button className="outline-button" onClick={() => onSwitchAccount('verifier_zhang')}>
              切换为：张老师（政策核验员）
            </button>
          </div>
        </div>
      </div>
    );
  }

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.adminCreateDraft({
        matter_code: draft.matter_code,
        matter_name: draft.matter_name,
        title: draft.title,
        summary: draft.summary,
        publisher_department_id: Number(draft.publisher_department_id),
        version_no: draft.version_no,
        conditions_text: draft.conditions_text,
        process_text: draft.process_text,
        materials_text: draft.materials_text,
        location_text: draft.location_text,
        deadline_text: draft.deadline_text,
        has_dynamic_deadline: draft.has_dynamic_deadline,
        official_url: draft.official_url,
        source_excerpt: draft.source_excerpt,
        keywords: draft.keywords,
        education_levels: [draft.education_level],
      });
      setShowDraftModal(false);
      onToast('政策草稿已提交至待核验队列（需由另一名核验员双人复核）');
      await loadAdminData();
      onDataChanged();
    } catch (err: any) {
      onToast(err?.message || '草稿提交失败');
    }
  };

  const handleVerify = async (policyId: number, versionId: number, approved: boolean) => {
    const comment = approved ? '已对照学校官方原文核验通过，同意进入发布状态。' : '来源条款定位不充分，退回补充。';
    try {
      await api.adminVerify(policyId, versionId, approved, comment);
      onToast(approved ? '双人核验通过，现可点击发布！' : '已退回该草稿版本');
      await loadAdminData();
      onDataChanged();
    } catch (err: any) {
      onToast(err?.message || '核验操作被拒绝');
    }
  };

  const handlePublish = async (policyId: number, versionId: number) => {
    try {
      await api.adminPublish(policyId, versionId);
      onToast('政策版本已正式发布！学生端智能问答现可立即命中该证据。');
      await loadAdminData();
      onDataChanged();
    } catch (err: any) {
      onToast(err?.message || '发布失败');
    }
  };

  const handleResolveFeedback = async (feedbackId: number) => {
    try {
      await api.adminHandleFeedback(feedbackId, 'RESOLVED', '知识库核验员已复核并更新处理结论。');
      onToast('反馈已标记为已解决并写入审计日志');
      await loadAdminData();
    } catch (err: any) {
      onToast(err?.message || '反馈处理失败');
    }
  };

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <h1>政策知识管理</h1>
          <p>
            当前身份：<strong>{user.display_name}</strong>（角色：{user.roles.join(' / ')}），录入与核验分人审核。
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {isEditor && (
            <button className="primary-button" onClick={() => setShowDraftModal(true)}>
              ＋ 新建政策草稿
            </button>
          )}
          <button className="quiet-button" onClick={() => onSwitchAccount('student_lin')}>
            回到学生视图体验问答 ↗
          </button>
        </div>
      </div>

      {stats && (
        <div className="stats-grid">
          <div className="stat-card">
            <small>政策主记录</small>
            <strong>{stats.total_policies}</strong>
          </div>
          <div className="stat-card green">
            <small>已发布可用</small>
            <strong>{stats.published_policies}</strong>
          </div>
          <div className="stat-card amber">
            <small>待双人核验</small>
            <strong>{stats.pending_verify_policies}</strong>
          </div>
          <div className="stat-card">
            <small>待处理反馈</small>
            <strong>{stats.pending_feedbacks}</strong>
          </div>
          <div className="stat-card green">
            <small>Agent 工具审计次数</small>
            <strong>{stats.total_tool_calls}</strong>
          </div>
        </div>
      )}

      <div className="toolbar">
        <div className="tab-group">
          <button className={`tab-btn ${tab === 'policies' ? 'active' : ''}`} onClick={() => setTab('policies')}>
            政策版本管理 ({policies.length})
          </button>
          <button className={`tab-btn ${tab === 'feedbacks' ? 'active' : ''}`} onClick={() => setTab('feedbacks')}>
            用户反馈队列 ({feedbacks.length})
          </button>
          <button className={`tab-btn ${tab === 'tools' ? 'active' : ''}`} onClick={() => setTab('tools')}>
            Agent 工具调用日志 ({toolLogs.length})
          </button>
          <button className={`tab-btn ${tab === 'audits' ? 'active' : ''}`} onClick={() => setTab('audits')}>
            管理操作审计 ({audits.length})
          </button>
        </div>
      </div>

      {tab === 'policies' && (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>政策名称 / 适用对象</th>
                <th>发布部门</th>
                <th>最新版本与状态</th>
                <th>时效与核验日期</th>
                <th>双人核验操作</th>
              </tr>
            </thead>
            <tbody>
              {policies.map((p) => {
                const v = p.latest_version;
                return (
                  <tr key={p.policy_id}>
                    <td>
                      <strong>{p.title}</strong>
                      <div style={{ fontSize: 11.5, color: '#6f8077', marginTop: 3 }}>
                        分类：{p.matter_name} · 对象：
                        {p.audiences.map((a) => a.audience_value).join('、') || '全员'} · 历史版本数：{p.versions.length}
                      </div>
                    </td>
                    <td>{p.department_name}</td>
                    <td>
                      {v ? (
                        <div>
                          <span
                            className={`badge ${
                              v.status === 'PUBLISHED'
                                ? 'pass'
                                : v.status === 'VERIFIED'
                                  ? 'clarify'
                                  : 'warn'
                            }`}
                          >
                            v{v.version_no} · {v.status}
                          </span>
                        </div>
                      ) : (
                        '-'
                      )}
                    </td>
                    <td>
                      <div>时效：{v?.expiry_status || '-'}</div>
                      <small style={{ color: '#6f8077' }}>核验：{v?.last_verified_at || '待复核'}</small>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {v && v.status === 'PENDING_VERIFY' && (
                          <>
                            <button
                              className="outline-button"
                              disabled={!isVerifier}
                              onClick={() => handleVerify(p.policy_id, v.policy_version_id, true)}
                            >
                              ✓ 核验通过
                            </button>
                            <button
                              className="danger-button"
                              disabled={!isVerifier}
                              onClick={() => handleVerify(p.policy_id, v.policy_version_id, false)}
                            >
                              退回
                            </button>
                          </>
                        )}
                        {v && v.status === 'VERIFIED' && isVerifier && (
                          <button
                            className="primary-button"
                            onClick={() => handlePublish(p.policy_id, v.policy_version_id)}
                          >
                            🚀 正式发布
                          </button>
                        )}
                        {p.status === 'PUBLISHED' && isVerifier && (
                          <button
                            className="quiet-button"
                            onClick={async () => {
                              await api.adminOffline(p.policy_id);
                              onToast('已下线该政策');
                              await loadAdminData();
                              onDataChanged();
                            }}
                          >
                            下线
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'feedbacks' && (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>反馈人</th>
                <th>问题类型</th>
                <th>反馈描述</th>
                <th>状态</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {feedbacks.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: '#6f8077', padding: 24 }}>
                    暂无用户反馈记录
                  </td>
                </tr>
              ) : (
                feedbacks.map((fb) => (
                  <tr key={fb.feedback_id}>
                    <td>{fb.user_name}</td>
                    <td>
                      <span className="badge neutral">{fb.reason_code}</span>
                    </td>
                    <td>
                      {fb.description}
                      {fb.handled_note && (
                        <div style={{ color: '#126b52', fontSize: 11.5, marginTop: 4 }}>
                          处理结论：{fb.handled_note}
                        </div>
                      )}
                    </td>
                    <td>
                      <span className={`badge ${fb.status === 'RESOLVED' ? 'pass' : 'warn'}`}>{fb.status}</span>
                    </td>
                    <td>
                      {fb.status !== 'RESOLVED' && isVerifier && (
                        <button className="outline-button" onClick={() => handleResolveFeedback(fb.feedback_id)}>
                          标记已解决
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'tools' && (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>受控工具</th>
                <th>返回码</th>
                <th>执行摘要</th>
                <th>命中版本 ID</th>
                <th>耗时</th>
              </tr>
            </thead>
            <tbody>
              {toolLogs.map((log, idx) => (
                <tr key={idx}>
                  <td>
                    <code>{log.tool_name}</code>
                  </td>
                  <td>
                    <span className={`badge ${log.result_code === 'OK' ? 'pass' : 'warn'}`}>{log.result_code}</span>
                  </td>
                  <td>{log.result_summary}</td>
                  <td>{log.policy_version_id ?? '-'}</td>
                  <td>{log.latency_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'audits' && (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>操作人</th>
                <th>动作</th>
                <th>对象</th>
                <th>详情</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              {audits.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: '#6f8077', padding: 24 }}>
                    暂无管理审计记录
                  </td>
                </tr>
              ) : (
                audits.map((a) => (
                  <tr key={a.audit_id}>
                    <td>{a.actor_name}</td>
                    <td>
                      <code>{a.action}</code>
                    </td>
                    <td>
                      {a.object_type} #{a.object_id}
                    </td>
                    <td style={{ maxWidth: 320, wordBreak: 'break-all' }}>{a.detail_json}</td>
                    <td>{new Date(a.created_at).toLocaleString()}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {showDraftModal && (
        <div className="modal-backdrop" onClick={() => setShowDraftModal(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <div className="eyebrow">NEW POLICY DRAFT</div>
                <h2 style={{ margin: 0 }}>录入新政策草稿（进入双人核验流程）</h2>
              </div>
              <button className="quiet-button" onClick={() => setShowDraftModal(false)}>
                ✕
              </button>
            </div>
            <form className="form-grid" onSubmit={handleCreateDraft}>
              <div className="form-row-2">
                <label className="form-field">
                  事务大类
                  <select
                    className="select-box"
                    value={draft.matter_code}
                    onChange={(e) => {
                      const map: Record<string, string> = {
                        LEAVE: '请假与销假',
                        SCHOLARSHIP: '奖助学金',
                        ACADEMIC: '学籍与教务',
                        CAREER: '就业与离校',
                        CAMPUS_LIFE: '校园生活',
                        OTHER: '其他事务',
                      };
                      setDraft({ ...draft, matter_code: e.target.value, matter_name: map[e.target.value] });
                    }}
                  >
                    <option value="LEAVE">请假与销假</option>
                    <option value="SCHOLARSHIP">奖助学金</option>
                    <option value="ACADEMIC">学籍与教务</option>
                    <option value="CAREER">就业与离校</option>
                    <option value="CAMPUS_LIFE">校园生活</option>
                  </select>
                </label>
                <label className="form-field">
                  适用学历
                  <select
                    className="select-box"
                    value={draft.education_level}
                    onChange={(e) => setDraft({ ...draft, education_level: e.target.value })}
                  >
                    <option value="本科">本科</option>
                    <option value="硕士研究生">硕士研究生</option>
                    <option value="博士研究生">博士研究生</option>
                  </select>
                </label>
              </div>
              <div className="form-row-2">
                <label className="form-field">
                  发布部门
                  <select
                    className="select-box"
                    value={draft.publisher_department_id}
                    onChange={(e) => setDraft({ ...draft, publisher_department_id: Number(e.target.value) })}
                  >
                    {departments.map((d) => (
                      <option key={d.department_id} value={d.department_id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-field">
                  版本号
                  <input
                    className="input-box"
                    required
                    value={draft.version_no}
                    onChange={(e) => setDraft({ ...draft, version_no: e.target.value })}
                  />
                </label>
              </div>
              <label className="form-field">
                政策标题
                <input
                  className="input-box"
                  required
                  placeholder="例如：福州大学本科生转专业实施细则"
                  value={draft.title}
                  onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                />
              </label>
              <label className="form-field">
                简介摘要
                <input
                  className="input-box"
                  required
                  value={draft.summary}
                  onChange={(e) => setDraft({ ...draft, summary: e.target.value })}
                />
              </label>
              <label className="form-field">
                办理条件
                <textarea
                  className="textarea-box"
                  rows={2}
                  required
                  value={draft.conditions_text}
                  onChange={(e) => setDraft({ ...draft, conditions_text: e.target.value })}
                />
              </label>
              <label className="form-field">
                办理流程（每行一步）
                <textarea
                  className="textarea-box"
                  rows={3}
                  required
                  value={draft.process_text}
                  onChange={(e) => setDraft({ ...draft, process_text: e.target.value })}
                />
              </label>
              <label className="form-field">
                所需材料（每行一项）
                <textarea
                  className="textarea-box"
                  rows={2}
                  required
                  value={draft.materials_text}
                  onChange={(e) => setDraft({ ...draft, materials_text: e.target.value })}
                />
              </label>
              <div className="form-row-2">
                <label className="form-field">
                  官方来源 URL
                  <input
                    className="input-box"
                    required
                    value={draft.official_url}
                    onChange={(e) => setDraft({ ...draft, official_url: e.target.value })}
                  />
                </label>
                <label className="form-field">
                  检索关键词（逗号分隔）
                  <input
                    className="input-box"
                    placeholder="转专业,学籍,教务处"
                    value={draft.keywords}
                    onChange={(e) => setDraft({ ...draft, keywords: e.target.value })}
                  />
                </label>
              </div>
              <label className="form-field">
                原文证据片段
                <textarea
                  className="textarea-box"
                  rows={2}
                  required
                  value={draft.source_excerpt}
                  onChange={(e) => setDraft({ ...draft, source_excerpt: e.target.value })}
                />
              </label>
              <div className="modal-foot">
                <button type="button" className="quiet-button" onClick={() => setShowDraftModal(false)}>
                  取消
                </button>
                <button type="submit" className="primary-button">
                  提交至待核验队列
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
