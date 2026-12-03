import React, { useEffect, useState } from 'react';
import { api, getSavedToken, setSavedToken } from './api';
import { AdminView } from './components/AdminView';
import { AssistantView } from './components/AssistantView';
import { AuthModal } from './components/AuthModal';
import { CompareLabView } from './components/CompareLabView';
import { InstallAppModal } from './components/InstallAppModal';
import type {
  ChatMessage,
  Checklist,
  Citation,
  ConversationSummary,
  DemoAccount,
  Department,
  Favorite,
  HealthInfo,
  PolicyDetail,
  PolicySummary,
  Reminder,
  StructuredAnswer,
  UserSummary,
} from './types';

type ViewId = 'assistant' | 'compare' | 'policies' | 'checklist' | 'reminders' | 'history' | 'profile' | 'admin';

const VIEW_TITLES: Record<ViewId, string> = {
  assistant: '智能问答',
  compare: '定制效果对比',
  policies: '办事指南',
  checklist: '材料清单',
  reminders: '提醒中心',
  history: '历史与收藏',
  profile: '办事画像',
  admin: '知识管理',
};

export const App: React.FC = () => {
  const [view, setView] = useState<ViewId>('assistant');
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);
  const [user, setUser] = useState<UserSummary | null>(null);
  const [loadingInit, setLoadingInit] = useState(true);

  // 业务状态
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sending, setSending] = useState(false);

  const [policies, setPolicies] = useState<PolicySummary[]>([]);
  const [policyFilter, setPolicyFilter] = useState('all');
  const [policySearch, setPolicySearch] = useState('');
  const [onlyProfileMatch, setOnlyProfileMatch] = useState(false);

  const [checklists, setChecklists] = useState<Checklist[]>([]);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [favorites, setFavorites] = useState<Favorite[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [historyTab, setHistoryTab] = useState<'recent' | 'favorites'>('recent');

  // 个人画像编辑表单
  const [profileForm, setProfileForm] = useState({
    education_level: '本科',
    grade: '大三',
    major: '',
    campus: '旗山校区',
  });

  // 弹窗状态
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(null);
  const [selectedPolicy, setSelectedPolicy] = useState<PolicyDetail | null>(null);
  const [showContactsModal, setShowContactsModal] = useState(false);
  const [reminderModal, setReminderModal] = useState<{ open: boolean; title: string; policyId?: number | null }>({
    open: false,
    title: '核对校园事务官方截止通知',
  });
  const [reminderDate, setReminderDate] = useState(() => {
    const d = new Date(Date.now() + 3 * 86400 * 1000);
    return d.toISOString().slice(0, 10);
  });
  const [reminderTime, setReminderTime] = useState('09:00');

  const [feedbackModal, setFeedbackModal] = useState<{ open: boolean; messageId?: number | null }>({ open: false });
  const [feedbackReason, setFeedbackReason] = useState('NOT_SOLVED');
  const [feedbackDesc, setFeedbackDesc] = useState('');

  // PWA 安装提示、账号认证与移动端更多菜单
  const [installPromptEvent, setInstallPromptEvent] = useState<any>(null);
  const [showInstallModal, setShowInstallModal] = useState(false);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [showMobileMore, setShowMobileMore] = useState(false);
  const [isStandalone, setIsStandalone] = useState(false);

  const [toast, setToast] = useState('');

  useEffect(() => {
    const standalone =
      window.matchMedia('(display-mode: standalone)').matches || (window.navigator as any).standalone === true;
    setIsStandalone(standalone);
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallPromptEvent(e);
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    return () => window.removeEventListener('beforeinstallprompt', onBeforeInstall);
  }, []);

  const handleDirectPwaInstall = async () => {
    if (!installPromptEvent) return;
    installPromptEvent.prompt();
    const res = await installPromptEvent.userChoice.catch(() => null);
    if (res?.outcome === 'accepted') {
      showToast('福晓通已开始安装到桌面！');
      setShowInstallModal(false);
    }
    setInstallPromptEvent(null);
  };

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => {
      setToast((prev) => (prev === msg ? '' : prev));
    }, 3200);
  };

  const syncUserWorkspace = async (currentUser: UserSummary) => {
    setUser(currentUser);
    setProfileForm({
      education_level: currentUser.profile?.education_level || '',
      grade: currentUser.profile?.grade || '',
      major: currentUser.profile?.major || '',
      campus: currentUser.profile?.campus || '',
    });
    const [pols, cls, rems, convs, favs, depts] = await Promise.all([
      api.listPolicies(),
      api.listChecklists(),
      api.listReminders(),
      api.listConversations(),
      api.listFavorites(),
      api.listDepartments(),
    ]);
    setPolicies(pols);
    setChecklists(cls);
    setReminders(rems);
    setConversations(convs);
    setFavorites(favs);
    setDepartments(depts);
  };

  useEffect(() => {
    (async () => {
      try {
        const [h, demos] = await Promise.all([api.health(), api.listDemoAccounts()]);
        setHealth(h);
        setDemoAccounts(demos);

        let currentUser: UserSummary;
        if (getSavedToken()) {
          try {
            currentUser = await api.me();
          } catch {
            const switched = await api.demoSwitch('student_lin');
            setSavedToken(switched.access_token);
            currentUser = switched.user;
          }
        } else {
          const switched = await api.demoSwitch('student_lin');
          setSavedToken(switched.access_token);
          currentUser = switched.user;
        }
        await syncUserWorkspace(currentUser);
      } catch (err: any) {
        showToast(err?.message || '无法连接后端服务，请确认 FastAPI 服务已启动');
      } finally {
        setLoadingInit(false);
      }
    })();
  }, []);

  const refreshPolicies = async (matter = policyFilter, q = policySearch, matchOnly = onlyProfileMatch) => {
    try {
      const data = await api.listPolicies({ matter, q, onlyProfileMatch: matchOnly });
      setPolicies(data);
    } catch (err: any) {
      showToast(err?.message || '政策列表加载失败');
    }
  };

  const handleSwitchAccount = async (account: string) => {
    try {
      const res = await api.demoSwitch(account);
      setSavedToken(res.access_token);
      setConversationId(null);
      setMessages([]);
      await syncUserWorkspace(res.user);
      showToast(`已切换身份：${res.user.display_name}`);
    } catch (err: any) {
      showToast(err?.message || '身份切换失败');
    }
  };

  const handleAuthSuccess = async (token: string, authedUser: UserSummary, message: string) => {
    setSavedToken(token);
    setConversationId(null);
    setMessages([]);
    await syncUserWorkspace(authedUser);
    showToast(message);
  };

  const handleLogoutToDemo = async () => {
    const res = await api.demoSwitch('student_lin');
    setSavedToken(res.access_token);
    setConversationId(null);
    setMessages([]);
    await syncUserWorkspace(res.user);
    showToast('已退出个人账号，返回默认演示体验');
  };

  const handleSendQuestion = async (question: string) => {
    setSending(true);
    try {
      let cid = conversationId;
      if (cid === null) {
        const created = await api.createConversation(question.slice(0, 36));
        cid = created.conversation_id;
        setConversationId(cid);
      }
      let res;
      try {
        res = await api.sendMessage(cid, question);
      } catch (err: any) {
        // 若云端免费容器重启/重部署导致旧会话 ID 失效，自动新建会话并无感重发
        if (err?.code === 'CONVERSATION_NOT_FOUND' || err?.status === 404) {
          const recreated = await api.createConversation(question.slice(0, 36));
          cid = recreated.conversation_id;
          setConversationId(cid);
          res = await api.sendMessage(cid, question);
        } else {
          throw err;
        }
      }
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      const convs = await api.listConversations();
      setConversations(convs);
    } catch (err: any) {
      showToast(err?.message || '发送失败');
    } finally {
      setSending(false);
    }
  };

  const handleNewChat = () => {
    setConversationId(null);
    setMessages([]);
  };

  const handleOpenHistoryConversation = async (cid: number) => {
    try {
      const detail = await api.getConversation(cid);
      setConversationId(detail.conversation_id);
      setMessages(detail.messages);
      setView('assistant');
    } catch (err: any) {
      showToast(err?.message || '会话加载失败');
    }
  };

  const handleAnswerAction = async (action: string, ans: StructuredAnswer, messageId?: number) => {
    if (action.includes('材料清单')) {
      try {
        const title = ans.citations[0]
          ? `${ans.citations[0].policy_name.slice(0, 26)} · 材料清单`
          : '校园事务材料准备清单';
        await api.createChecklist({
          title,
          policy_id: ans.primary_policy_id,
          source_note: ans.citations[0]
            ? `来自政策 v${ans.citations[0].version_no} · 用户确认后生成`
            : '来自智能问答 · 用户确认后生成',
          items: ans.materials,
        });
        setChecklists(await api.listChecklists());
        setView('checklist');
        showToast('已生成材料清单');
      } catch (err: any) {
        showToast(err?.message || '创建材料清单失败');
      }
      return;
    }
    if (action.includes('提醒')) {
      setReminderModal({
        open: true,
        title: ans.citations[0] ? `关注《${ans.citations[0].policy_name.slice(0, 24)}》当年通知` : '核对校园事务截止日期',
        policyId: ans.primary_policy_id,
      });
      return;
    }
    if (action.includes('来源') && ans.citations[0]) {
      setSelectedCitation(ans.citations[0]);
      return;
    }
    if (action.includes('部门')) {
      setShowContactsModal(true);
      return;
    }
    if (action.includes('办事指南') || action.includes('政策')) {
      setView('policies');
      return;
    }
    if (action.includes('反馈')) {
      setFeedbackModal({ open: true, messageId });
    }
  };

  const handleCreateReminderSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const iso = new Date(`${reminderDate}T${reminderTime}:00+08:00`).toISOString();
      await api.createReminder({
        title: reminderModal.title,
        remind_at: iso,
        policy_id: reminderModal.policyId ?? null,
        note: '用户确认创建的个人计划（不代表官方截止日期）',
      });
      setReminders(await api.listReminders());
      setReminderModal({ open: false, title: '核对校园事务官方截止通知' });
      setView('reminders');
      showToast('提醒已添加');
    } catch (err: any) {
      showToast(err?.message || '创建提醒失败');
    }
  };

  const handleSubmitFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.submitFeedback({
        reason_code: feedbackReason,
        description: feedbackDesc,
        message_id: feedbackModal.messageId ?? null,
      });
      setFeedbackDesc('');
      setFeedbackModal({ open: false });
      showToast('反馈已提交至知识管理端，等待核验员处理');
    } catch (err: any) {
      showToast(err?.message || '反馈提交失败');
    }
  };

  const handleExportChecklist = async (cl: Checklist) => {
    try {
      const md = await api.exportChecklistMarkdown(cl.checklist_id);
      const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${cl.title}.md`;
      a.click();
      URL.revokeObjectURL(url);
      showToast('已导出 Markdown 办事核对单');
    } catch (err: any) {
      showToast(err?.message || '导出失败');
    }
  };

  const pendingChecklistItems = checklists.reduce(
    (sum, cl) => sum + cl.items.filter((it) => !it.completed).length,
    0
  );

  if (loadingInit || !user) {
    return (
      <div style={{ display: 'grid', placeItems: 'center', minHeight: '100vh', color: '#466053' }}>
        正在连接福晓通后端服务并初始化领域知识库…
      </div>
    );
  }

  const isDemoUser = demoAccounts.some((acc) => acc.account === user.account);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          className="brand"
          href="#assistant"
          onClick={(e) => {
            e.preventDefault();
            setView('assistant');
          }}
        >
          <span className="brand-mark">校</span>
          <span>
            <strong>福晓通</strong>
            <small>校园事务办事助手</small>
          </span>
        </a>

        <div className="nav-label">办事</div>
        <nav className="main-nav">
          <button
            className={`nav-item ${view === 'assistant' ? 'is-active' : ''}`}
            onClick={() => setView('assistant')}
          >
            <span className="nav-icon">✳</span>
            <span>智能问答</span>
          </button>
          <button
            className={`nav-item ${view === 'compare' ? 'is-active' : ''}`}
            onClick={() => setView('compare')}
          >
            <span className="nav-icon">⚡</span>
            <span>定制效果对比</span>
            <span className="nav-badge highlight">A/B</span>
          </button>
          <button
            className={`nav-item ${view === 'policies' ? 'is-active' : ''}`}
            onClick={() => {
              setView('policies');
              refreshPolicies();
            }}
          >
            <span className="nav-icon">▤</span>
            <span>办事指南</span>
          </button>
          <button
            className={`nav-item ${view === 'checklist' ? 'is-active' : ''}`}
            onClick={() => setView('checklist')}
          >
            <span className="nav-icon">☑</span>
            <span>材料清单</span>
            <span className="nav-badge">{pendingChecklistItems}</span>
          </button>
          <button
            className={`nav-item ${view === 'reminders' ? 'is-active' : ''}`}
            onClick={() => setView('reminders')}
          >
            <span className="nav-icon">◷</span>
            <span>提醒中心</span>
            <span className="nav-badge">{reminders.filter((r) => r.status === 'ACTIVE').length}</span>
          </button>
          <button
            className={`nav-item ${view === 'history' ? 'is-active' : ''}`}
            onClick={() => setView('history')}
          >
            <span className="nav-icon">↺</span>
            <span>历史与收藏</span>
          </button>
        </nav>

        <div className="nav-label" style={{ marginTop: 16 }}>
          治理与配置
        </div>
        <nav className="main-nav">
          <button
            className={`nav-item ${view === 'profile' ? 'is-active' : ''}`}
            onClick={() => setView('profile')}
          >
            <span className="nav-icon">◎</span>
            <span>办事画像</span>
          </button>
          <button
            className={`nav-item ${view === 'admin' ? 'is-active' : ''}`}
            onClick={() => setView('admin')}
          >
            <span className="nav-icon">⛨</span>
            <span>知识管理端</span>
          </button>
        </nav>

        <div className="sidebar-spacer" />

        <div className="sidebar-note">
          <span className="live-dot" />
          <div>
            <strong>知识库在线</strong>
            <small>政策结论附官方来源</small>
          </div>
        </div>

        <button className="profile-chip" onClick={() => setView('profile')}>
          <span className="avatar">{user.display_name.slice(0, 1)}</span>
          <span>
            <strong>{user.display_name}</strong>
            <small>
              {user.profile?.education_level || '未设学历'} · {user.profile?.grade || '未设年级'}
            </small>
          </span>
        </button>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="mobile-brand" onClick={() => setView('assistant')}>
            <span className="brand-mark">校</span>
            <span>福晓通</span>
          </div>
          <div className="breadcrumb">
            <span>福晓通工作台</span>
            <span>/</span>
            <strong>{VIEW_TITLES[view]}</strong>
          </div>
          <div className="top-actions">
            {isDemoUser ? (
              <>
                <label className="role-switcher" title="发布会快速切换学生/研究生/录入员/核验员身份">
                  <span>演示：</span>
                  <select value={user.account} onChange={(e) => handleSwitchAccount(e.target.value)}>
                    {demoAccounts.map((acc) => (
                      <option key={acc.account} value={acc.account}>
                        {acc.display_name}（{acc.role_label}）
                      </option>
                    ))}
                  </select>
                </label>
                <button className="primary-button" style={{ minHeight: 32 }} onClick={() => setShowAuthModal(true)}>
                  登录 / 注册
                </button>
              </>
            ) : (
              <>
                <button className="outline-button" onClick={() => setShowAuthModal(true)}>
                  👤 {user.display_name}（切换）
                </button>
                <button className="quiet-button" onClick={handleLogoutToDemo}>
                  退出
                </button>
              </>
            )}
            <button
              className="outline-button"
              onClick={() => setShowInstallModal(true)}
              title="手机扫码或添加到桌面"
            >
              📱 手机版
            </button>
            <button className="quiet-button" onClick={() => setShowContactsModal(true)}>
              ☎ 部门
            </button>
          </div>
        </header>

        {view === 'assistant' && (
          <AssistantView
            user={user}
            messages={messages}
            sending={sending}
            onSend={handleSendQuestion}
            onNewChat={handleNewChat}
            onAction={handleAnswerAction}
            onOpenCitation={(c) => setSelectedCitation(c)}
            onNavigate={(v) => setView(v as ViewId)}
          />
        )}

        {view === 'compare' && <CompareLabView onToast={showToast} />}

        {view === 'policies' && (
          <div className="page-wrap">
            <div className="page-header">
              <div>
                <h1>办事指南</h1>
                <p>按事务分类查找校园政策、办理流程与所需材料。</p>
              </div>
              <input
                className="input-box"
                style={{ width: 260 }}
                placeholder="搜索政策标题、条件或关键词…"
                value={policySearch}
                onChange={(e) => {
                  setPolicySearch(e.target.value);
                  refreshPolicies(policyFilter, e.target.value, onlyProfileMatch);
                }}
              />
            </div>

            <div className="toolbar">
              <div className="tab-group">
                {[
                  ['all', '全部事务'],
                  ['LEAVE', '请假与销假'],
                  ['SCHOLARSHIP', '奖助学金'],
                  ['ACADEMIC', '学籍与教务'],
                  ['CAREER', '就业与离校'],
                  ['CAMPUS_LIFE', '校园生活'],
                ].map(([code, label]) => (
                  <button
                    key={code}
                    className={`tab-btn ${policyFilter === code ? 'active' : ''}`}
                    onClick={() => {
                      setPolicyFilter(code);
                      refreshPolicies(code, policySearch, onlyProfileMatch);
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.5 }}>
                <input
                  type="checkbox"
                  checked={onlyProfileMatch}
                  onChange={(e) => {
                    setOnlyProfileMatch(e.target.checked);
                    refreshPolicies(policyFilter, policySearch, e.target.checked);
                  }}
                />
                仅显示匹配我画像（{user.profile?.education_level || '全部'}）的政策
              </label>
            </div>

            <div className="card-grid">
              {policies.map((pol) => {
                const v = pol.latest_version;
                const isExpired = v?.expiry_status === 'EXPIRED';
                const statusBadge =
                  pol.status !== 'PUBLISHED'
                    ? { cls: 'warn', text: '待核验（门禁拦截）' }
                    : isExpired
                      ? { cls: 'degraded', text: '已过期归档' }
                      : { cls: 'pass', text: `已发布 v${v?.version_no}` };
                return (
                  <article key={pol.policy_id} className="card">
                    <div className="card-top">
                      <div>
                        <span className="eyebrow" style={{ marginBottom: 2 }}>
                          {pol.matter_name}
                        </span>
                        <h3>{pol.title}</h3>
                      </div>
                      <span className={`badge ${statusBadge.cls}`}>{statusBadge.text}</span>
                    </div>
                    <p>{pol.summary}</p>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 12 }}>
                      <span className="badge neutral">{pol.department_name}</span>
                      <span className={`badge ${pol.matches_profile ? 'pass' : 'warn'}`}>
                        {pol.matches_profile ? '✓ 匹配当前画像' : '适用对象不同'}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                      <button
                        className="outline-button"
                        onClick={async () => {
                          setSelectedPolicy(await api.getPolicyDetail(pol.policy_id));
                        }}
                      >
                        查看完整结构化详情
                      </button>
                      <button
                        className="quiet-button"
                        onClick={async () => {
                          if (pol.is_favorited) await api.removeFavorite(pol.policy_id);
                          else await api.addFavorite(pol.policy_id);
                          await refreshPolicies();
                          setFavorites(await api.listFavorites());
                          showToast(pol.is_favorited ? '已取消收藏' : '已收藏该政策');
                        }}
                      >
                        {pol.is_favorited ? '★ 已收藏' : '☆ 收藏'}
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        )}

        {view === 'checklist' && (
          <div className="page-wrap">
            <div className="page-header">
              <div>
                <h1>材料清单</h1>
                <p>勾选记录准备进度，支持导出核对单。</p>
              </div>
              <button className="outline-button" onClick={() => setView('policies')}>
                从办事指南新建清单
              </button>
            </div>

            {checklists.length === 0 ? (
              <div className="card" style={{ textAlign: 'center', padding: 36 }}>
                <h3>还没有材料准备清单</h3>
                <p>在智能问答中询问“本科生病假5天需要什么材料”，点击“生成材料清单”即可开始跟踪进度。</p>
                <button className="primary-button" onClick={() => setView('assistant')}>
                  前往智能问答
                </button>
              </div>
            ) : (
              <div className="card-grid">
                {checklists.map((cl) => {
                  const done = cl.items.filter((i) => i.completed).length;
                  return (
                    <section key={cl.checklist_id} className="card">
                      <div className="card-top">
                        <div>
                          <h3 style={{ margin: 0 }}>{cl.title}</h3>
                          <small style={{ color: '#6f8077' }}>{cl.source_note}</small>
                        </div>
                        <span className="badge pass">
                          {done}/{cl.items.length} 完成
                        </span>
                      </div>
                      <div>
                        {cl.items.map((item) => (
                          <label
                            key={item.item_id}
                            className={`checklist-item-row ${item.completed ? 'done' : ''}`}
                          >
                            <input
                              type="checkbox"
                              checked={item.completed}
                              onChange={async (e) => {
                                const updated = await api.toggleChecklistItem(
                                  cl.checklist_id,
                                  item.item_id,
                                  e.target.checked
                                );
                                setChecklists((prev) =>
                                  prev.map((row) => (row.checklist_id === cl.checklist_id ? updated : row))
                                );
                              }}
                            />
                            <span>{item.content}</span>
                          </label>
                        ))}
                      </div>
                      <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
                        <button className="outline-button" onClick={() => handleExportChecklist(cl)}>
                          ⬇ 导出 Markdown
                        </button>
                        <button
                          className="danger-button"
                          onClick={async () => {
                            await api.deleteChecklist(cl.checklist_id);
                            setChecklists((prev) => prev.filter((x) => x.checklist_id !== cl.checklist_id));
                            showToast('材料清单已删除');
                          }}
                        >
                          删除
                        </button>
                      </div>
                    </section>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {view === 'reminders' && (
          <div className="page-wrap">
            <div className="page-header">
              <div>
                <h1>提醒中心</h1>
                <p>记录个人需要跟进的截止日期和待办节点。</p>
              </div>
              <button
                className="primary-button"
                onClick={() => setReminderModal({ open: true, title: '核对本年度奖助学金申报通知' })}
              >
                ＋ 新建个人提醒
              </button>
            </div>

            {reminders.length === 0 ? (
              <div className="card" style={{ textAlign: 'center', padding: 34 }}>
                <h3>暂无站内提醒</h3>
                <p>遇到年度动态截止时间时，可在这里设定核对提醒，避免错过申报窗口。</p>
              </div>
            ) : (
              <div className="card-grid">
                {reminders.map((rem) => (
                  <article key={rem.reminder_id} className="card">
                    <div className="card-top">
                      <h3 style={{ margin: 0 }}>{rem.title}</h3>
                      <span className={`badge ${rem.status === 'ACTIVE' ? 'pass' : 'neutral'}`}>{rem.status}</span>
                    </div>
                    <p style={{ margin: '6px 0' }}>
                      ◷ 提醒时间：<strong>{new Date(rem.remind_at).toLocaleString()}</strong>
                    </p>
                    <p style={{ fontSize: 12, color: '#6f8077' }}>{rem.note || '站内提醒计划'}</p>
                    <div style={{ display: 'flex', gap: 8 }}>
                      <button
                        className="outline-button"
                        onClick={async () => {
                          const nextStatus = rem.status === 'DONE' ? 'ACTIVE' : 'DONE';
                          const updated = await api.updateReminder(rem.reminder_id, { status: nextStatus });
                          setReminders((prev) => prev.map((x) => (x.reminder_id === rem.reminder_id ? updated : x)));
                        }}
                      >
                        {rem.status === 'DONE' ? '重新启用' : '标记完成'}
                      </button>
                      <button
                        className="danger-button"
                        onClick={async () => {
                          await api.deleteReminder(rem.reminder_id);
                          setReminders((prev) => prev.filter((x) => x.reminder_id !== rem.reminder_id));
                          showToast('提醒已删除');
                        }}
                      >
                        删除
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}

        {view === 'history' && (
          <div className="page-wrap">
            <div className="page-header">
              <div>
                <h1>历史与收藏</h1>
                <p>查看过往咨询记录和收藏的政策。</p>
              </div>
            </div>
            <div className="toolbar">
              <div className="tab-group">
                <button
                  className={`tab-btn ${historyTab === 'recent' ? 'active' : ''}`}
                  onClick={() => setHistoryTab('recent')}
                >
                  最近会话 ({conversations.length})
                </button>
                <button
                  className={`tab-btn ${historyTab === 'favorites' ? 'active' : ''}`}
                  onClick={() => setHistoryTab('favorites')}
                >
                  收藏政策 ({favorites.length})
                </button>
              </div>
            </div>

            {historyTab === 'recent' ? (
              <div className="card-grid">
                {conversations.length === 0 ? (
                  <div className="card">暂无会话记录，去智能问答提第一个问题吧。</div>
                ) : (
                  conversations.map((c) => (
                    <article key={c.conversation_id} className="card">
                      <div className="card-top">
                        <h3 style={{ margin: 0 }}>{c.title}</h3>
                        {c.last_badge && <span className="badge neutral">{c.last_badge}</span>}
                      </div>
                      <p style={{ fontSize: 12, color: '#6f8077' }}>
                        共 {c.message_count} 条消息 · 更新于 {new Date(c.updated_at).toLocaleString()}
                      </p>
                      <div style={{ display: 'flex', gap: 8 }}>
                        <button
                          className="outline-button"
                          onClick={() => handleOpenHistoryConversation(c.conversation_id)}
                        >
                          恢复对话 ↗
                        </button>
                        <button
                          className="danger-button"
                          onClick={async () => {
                            await api.deleteConversation(c.conversation_id);
                            setConversations((prev) => prev.filter((x) => x.conversation_id !== c.conversation_id));
                            if (conversationId === c.conversation_id) handleNewChat();
                            showToast('历史会话已删除');
                          }}
                        >
                          删除
                        </button>
                      </div>
                    </article>
                  ))
                )}
              </div>
            ) : (
              <div className="card-grid">
                {favorites.length === 0 ? (
                  <div className="card">暂无收藏政策。</div>
                ) : (
                  favorites.map((f) => (
                    <article key={f.favorite_id} className="card">
                      <span className="eyebrow">{f.matter_name}</span>
                      <h3>{f.policy_title}</h3>
                      <div style={{ display: 'flex', gap: 8 }}>
                        <button
                          className="outline-button"
                          onClick={async () => setSelectedPolicy(await api.getPolicyDetail(f.target_id))}
                        >
                          查看详情
                        </button>
                        <button
                          className="danger-button"
                          onClick={async () => {
                            await api.removeFavorite(f.target_id);
                            setFavorites((prev) => prev.filter((x) => x.target_id !== f.target_id));
                            showToast('已取消收藏');
                          }}
                        >
                          取消收藏
                        </button>
                      </div>
                    </article>
                  ))
                )}
              </div>
            )}
          </div>
        )}

        {view === 'profile' && (
          <div className="page-wrap">
            <div className="page-header">
              <div>
                <h1>办事画像</h1>
                <p>用于匹配适用你的政策范围，可随时修改或清除。</p>
              </div>
            </div>
            <form
              className="card form-grid"
              style={{ maxWidth: 560 }}
              onSubmit={async (e) => {
                e.preventDefault();
                const updated = await api.updateProfile(profileForm);
                setUser({ ...user, profile: updated });
                await refreshPolicies();
                showToast('办事画像已保存，后续问答将按新画像自动筛选政策');
              }}
            >
              <div className="form-row-2">
                <label className="form-field">
                  学历阶段
                  <select
                    className="select-box"
                    value={profileForm.education_level}
                    onChange={(e) => setProfileForm({ ...profileForm, education_level: e.target.value })}
                  >
                    <option value="">暂不指定</option>
                    <option value="本科">本科</option>
                    <option value="专科">专科</option>
                    <option value="硕士研究生">硕士研究生</option>
                    <option value="博士研究生">博士研究生</option>
                  </select>
                </label>
                <label className="form-field">
                  年级
                  <select
                    className="select-box"
                    value={profileForm.grade}
                    onChange={(e) => setProfileForm({ ...profileForm, grade: e.target.value })}
                  >
                    <option value="">暂不指定</option>
                    <option value="大一">大一</option>
                    <option value="大二">大二</option>
                    <option value="大三">大三</option>
                    <option value="大四">大四</option>
                    <option value="研一">研一</option>
                    <option value="研二">研二</option>
                    <option value="研三">研三</option>
                  </select>
                </label>
              </div>
              <label className="form-field">
                专业
                <input
                  className="input-box"
                  value={profileForm.major}
                  onChange={(e) => setProfileForm({ ...profileForm, major: e.target.value })}
                />
              </label>
              <label className="form-field">
                校区
                <select
                  className="select-box"
                  value={profileForm.campus}
                  onChange={(e) => setProfileForm({ ...profileForm, campus: e.target.value })}
                >
                  <option value="">暂不指定</option>
                  <option value="旗山校区">旗山校区</option>
                  <option value="怡山校区">怡山校区</option>
                  <option value="铜盘校区">铜盘校区</option>
                  <option value="晋江校区">晋江校区</option>
                </select>
              </label>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 8 }}>
                <button
                  type="button"
                  className="quiet-button"
                  onClick={async () => {
                    const cleared = await api.clearProfile();
                    setUser({ ...user, profile: cleared });
                    setProfileForm({ education_level: '', grade: '', major: '', campus: '' });
                    showToast('个人画像已清除');
                  }}
                >
                  清除画像
                </button>
                <button type="submit" className="primary-button">
                  保存画像
                </button>
              </div>
            </form>
          </div>
        )}

        {view === 'admin' && (
          <AdminView
            user={user}
            departments={departments}
            onSwitchAccount={handleSwitchAccount}
            onToast={showToast}
            onDataChanged={() => refreshPolicies()}
          />
        )}
      </main>

      {/* 原文引用溯源弹窗 */}
      {selectedCitation && (
        <div className="modal-backdrop" onClick={() => setSelectedCitation(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2 style={{ margin: 0 }}>{selectedCitation.policy_name}</h2>
              </div>
              <button className="quiet-button" onClick={() => setSelectedCitation(null)}>
                ✕
              </button>
            </div>
            <p>
              <strong>版本：</strong>v{selectedCitation.version_no}
              <br />
              <strong>发布部门：</strong>
              {selectedCitation.publisher}
              <br />
              <strong>核验日期：</strong>
              {selectedCitation.last_verified_at || '待确认'}
              <br />
              <strong>官方地址：</strong>
              <span style={{ wordBreak: 'break-all', fontSize: 12, color: '#475b51' }}>{selectedCitation.official_url}</span>
            </p>
            <div className="card" style={{ background: '#f7faf8' }}>
              <div className="answer-block-title">政策原文摘录</div>
              <p style={{ margin: 0 }}>{selectedCitation.excerpt}</p>
            </div>
            <div className="modal-foot">
              <button className="quiet-button" onClick={() => setSelectedCitation(null)}>
                关闭
              </button>
              {(() => {
                const dept = departments.find((d) => d.name === selectedCitation.publisher);
                return dept && dept.official_url !== selectedCitation.official_url ? (
                  <a className="outline-button" href={dept.official_url} target="_blank" rel="noreferrer">
                    部门官网 ↗
                  </a>
                ) : null;
              })()}
              <a
                className="primary-button"
                href={selectedCitation.official_url}
                target="_blank"
                rel="noreferrer"
              >
                打开官方原文 ↗
              </a>
            </div>
          </div>
        </div>
      )}

      {/* 完整政策详情弹窗 */}
      {selectedPolicy && (
        <div className="modal-backdrop" onClick={() => setSelectedPolicy(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <div className="eyebrow">{selectedPolicy.matter_name}</div>
                <h2 style={{ margin: 0 }}>{selectedPolicy.title}</h2>
              </div>
              <button className="quiet-button" onClick={() => setSelectedPolicy(null)}>
                ✕
              </button>
            </div>
            {selectedPolicy.latest_version && (
              <div style={{ display: 'grid', gap: 10, fontSize: 13 }}>
                <div>
                  <strong>发布部门：</strong>
                  {selectedPolicy.department.name}（{selectedPolicy.department.phone}）
                </div>
                <div>
                  <strong>办理条件：</strong>
                  <div style={{ whiteSpace: 'pre-line', marginTop: 4 }}>
                    {selectedPolicy.latest_version.conditions_text}
                  </div>
                </div>
                <div>
                  <strong>办理流程：</strong>
                  <div style={{ whiteSpace: 'pre-line', marginTop: 4 }}>
                    {selectedPolicy.latest_version.process_text}
                  </div>
                </div>
                <div>
                  <strong>所需材料：</strong>
                  <div style={{ whiteSpace: 'pre-line', marginTop: 4 }}>
                    {selectedPolicy.latest_version.materials_text}
                  </div>
                </div>
                <div>
                  <strong>办理地点：</strong>
                  {selectedPolicy.latest_version.location_text}
                </div>
                <div>
                  <strong>时间说明：</strong>
                  {selectedPolicy.latest_version.deadline_text}
                </div>
              </div>
            )}
            <div className="modal-foot">
              <button className="quiet-button" onClick={() => setSelectedPolicy(null)}>
                关闭
              </button>
              {selectedPolicy.status === 'PUBLISHED' && selectedPolicy.latest_version?.expiry_status !== 'EXPIRED' && (
                <button
                  className="outline-button"
                  onClick={async () => {
                    await api.createChecklist({
                      title: `${selectedPolicy.title.slice(0, 26)} · 材料清单`,
                      policy_id: selectedPolicy.policy_id,
                      source_note: `源自政策详情 v${selectedPolicy.latest_version?.version_no}`,
                      items: [],
                    });
                    setChecklists(await api.listChecklists());
                    setSelectedPolicy(null);
                    setView('checklist');
                    showToast('已根据该政策生成材料清单');
                  }}
                >
                  ☑ 一键生成材料清单
                </button>
              )}
              <a
                className="primary-button"
                href={selectedPolicy.latest_version?.official_url || selectedPolicy.department.official_url}
                target="_blank"
                rel="noreferrer"
              >
                官方原文 ↗
              </a>
            </div>
          </div>
        </div>
      )}

      {/* 官方部门联系弹窗 */}
      {showContactsModal && (
        <div className="modal-backdrop" onClick={() => setShowContactsModal(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2 style={{ margin: 0 }}>学校职能部门联系方式</h2>
              </div>
              <button className="quiet-button" onClick={() => setShowContactsModal(false)}>
                ✕
              </button>
            </div>
            <div style={{ display: 'grid', gap: 10 }}>
              {departments.map((d) => (
                <div key={d.department_id} className="card" style={{ padding: 13 }}>
                  <strong>{d.name}</strong>
                  <div style={{ fontSize: 12.5, marginTop: 6, color: '#3c4f47', lineHeight: 1.7 }}>
                    电话：{d.phone}
                    <br />
                    地点：{d.office_location}
                    <br />
                    办公时间：{d.service_hours}
                    <br />
                    官网：
                    <a href={d.official_url} target="_blank" rel="noreferrer">
                      {d.official_url}
                    </a>
                  </div>
                </div>
              ))}
              <div className="card" style={{ padding: 13, background: '#f7faf8' }}>
                <strong>常用在线办事系统</strong>
                <div style={{ fontSize: 12.5, marginTop: 6, color: '#3c4f47', lineHeight: 1.8 }}>
                  • 福州大学信息公开网：<a href="https://xwgk.fzu.edu.cn/" target="_blank" rel="noreferrer">https://xwgk.fzu.edu.cn/</a>
                  <br />• 全国四六级考试报名系统：<a href="https://cet-bm.neea.edu.cn" target="_blank" rel="noreferrer">https://cet-bm.neea.edu.cn</a>
                  <br />• 全国高校毕业生网签系统：<a href="https://wq.ncss.cn" target="_blank" rel="noreferrer">https://wq.ncss.cn</a>
                  <br />• 校园网自助服务平台（校内网访问）：<a href="http://self.fzu.edu.cn:8080/selfservice" target="_blank" rel="noreferrer">http://self.fzu.edu.cn:8080/selfservice</a>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 添加提醒弹窗 */}
      {reminderModal.open && (
        <div className="modal-backdrop" onClick={() => setReminderModal({ open: false, title: '' })}>
          <div className="modal-card" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2 style={{ margin: 0 }}>添加提醒</h2>
              </div>
              <button className="quiet-button" onClick={() => setReminderModal({ open: false, title: '' })}>
                ✕
              </button>
            </div>
            <form className="form-grid" onSubmit={handleCreateReminderSubmit}>
              <label className="form-field">
                提醒事项
                <input
                  className="input-box"
                  required
                  value={reminderModal.title}
                  onChange={(e) => setReminderModal({ ...reminderModal, title: e.target.value })}
                />
              </label>
              <div className="form-row-2">
                <label className="form-field">
                  日期
                  <input
                    className="input-box"
                    type="date"
                    required
                    value={reminderDate}
                    onChange={(e) => setReminderDate(e.target.value)}
                  />
                </label>
                <label className="form-field">
                  时间
                  <input
                    className="input-box"
                    type="time"
                    required
                    value={reminderTime}
                    onChange={(e) => setReminderTime(e.target.value)}
                  />
                </label>
              </div>
              <div className="risk-box">提醒仅保存为你的个人计划，不代表学校通知或官方最终截止日期。</div>
              <div className="modal-foot">
                <button
                  type="button"
                  className="quiet-button"
                  onClick={() => setReminderModal({ open: false, title: '' })}
                >
                  取消
                </button>
                <button type="submit" className="primary-button">
                  确认创建
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 反馈弹窗 */}
      {feedbackModal.open && (
        <div className="modal-backdrop" onClick={() => setFeedbackModal({ open: false })}>
          <div className="modal-card" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div>
                <h2 style={{ margin: 0 }}>问题反馈</h2>
              </div>
              <button className="quiet-button" onClick={() => setFeedbackModal({ open: false })}>
                ✕
              </button>
            </div>
            <form className="form-grid" onSubmit={handleSubmitFeedback}>
              <label className="form-field">
                问题原因
                <select
                  className="select-box"
                  value={feedbackReason}
                  onChange={(e) => setFeedbackReason(e.target.value)}
                >
                  <option value="NOT_SOLVED">未解决我的问题</option>
                  <option value="OUTDATED">政策内容可能已过期</option>
                  <option value="WRONG">回答内容有误</option>
                  <option value="MISSING_SOURCE">缺少官方原文来源</option>
                  <option value="OTHER">其他建议</option>
                </select>
              </label>
              <label className="form-field">
                详细说明
                <textarea
                  className="textarea-box"
                  rows={4}
                  required
                  minLength={2}
                  placeholder="请描述遇到的问题或需要补充的校园事务政策…"
                  value={feedbackDesc}
                  onChange={(e) => setFeedbackDesc(e.target.value)}
                />
              </label>
              <div className="modal-foot">
                <button
                  type="button"
                  className="quiet-button"
                  onClick={() => setFeedbackModal({ open: false })}
                >
                  取消
                </button>
                <button type="submit" className="primary-button">
                  提交反馈
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 移动端原生感底部 Tab Bar */}
      <nav className="mobile-tabbar" aria-label="移动端主导航">
        <button
          className={`mobile-tab-btn ${view === 'assistant' ? 'active' : ''}`}
          onClick={() => setView('assistant')}
        >
          <span className="tab-ic">✳</span>
          <span>问答</span>
        </button>
        <button
          className={`mobile-tab-btn ${view === 'compare' ? 'active' : ''}`}
          onClick={() => setView('compare')}
        >
          <span className="tab-ic">⚡</span>
          <span>对比</span>
        </button>
        <button
          className={`mobile-tab-btn ${view === 'policies' ? 'active' : ''}`}
          onClick={() => {
            setView('policies');
            refreshPolicies();
          }}
        >
          <span className="tab-ic">▤</span>
          <span>指南</span>
        </button>
        <button
          className={`mobile-tab-btn ${view === 'checklist' ? 'active' : ''}`}
          onClick={() => setView('checklist')}
        >
          <span className="tab-ic">☑</span>
          <span>清单</span>
          {pendingChecklistItems > 0 && <span className="mobile-tab-dot">{pendingChecklistItems}</span>}
        </button>
        <button
          className={`mobile-tab-btn ${['reminders', 'history', 'profile', 'admin'].includes(view) ? 'active' : ''}`}
          onClick={() => setShowMobileMore(true)}
        >
          <span className="tab-ic">⋯</span>
          <span>更多</span>
        </button>
      </nav>

      {/* 移动端“更多”功能抽屉 */}
      {showMobileMore && (
        <div className="mobile-sheet-backdrop" onClick={() => setShowMobileMore(false)}>
          <div className="mobile-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head" style={{ marginBottom: 4 }}>
              <div>
                <div className="eyebrow">MORE TOOLS</div>
                <strong style={{ fontSize: 16 }}>更多办事功能</strong>
              </div>
              <button className="quiet-button" onClick={() => setShowMobileMore(false)}>
                ✕
              </button>
            </div>
            <div className="mobile-sheet-grid">
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setView('reminders');
                  setShowMobileMore(false);
                }}
              >
                ◷ 提醒中心 ({reminders.filter((r) => r.status === 'ACTIVE').length})
              </button>
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setView('history');
                  setShowMobileMore(false);
                }}
              >
                ↺ 历史与收藏
              </button>
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setView('profile');
                  setShowMobileMore(false);
                }}
              >
                ◎ 办事画像
              </button>
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setView('admin');
                  setShowMobileMore(false);
                }}
              >
                ⛨ 知识管理端
              </button>
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setShowContactsModal(true);
                  setShowMobileMore(false);
                }}
              >
                ☎ 官方部门
              </button>
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setShowInstallModal(true);
                  setShowMobileMore(false);
                }}
              >
                📱 安装到手机
              </button>
              <button
                className="mobile-sheet-item"
                onClick={() => {
                  setShowAuthModal(true);
                  setShowMobileMore(false);
                }}
              >
                👤 {isDemoUser ? '登录 / 注册账号' : `账号：${user.display_name}`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 账号登录与注册弹窗 */}
      <AuthModal
        open={showAuthModal}
        currentUser={user}
        isDemoUser={isDemoUser}
        demoAccounts={demoAccounts}
        onAuthSuccess={handleAuthSuccess}
        onSwitchDemo={handleSwitchAccount}
        onClose={() => setShowAuthModal(false)}
      />

      {/* 手机安装与扫码弹窗 */}
      <InstallAppModal
        open={showInstallModal}
        canDirectInstall={Boolean(installPromptEvent)}
        isStandalone={isStandalone}
        onDirectInstall={handleDirectPwaInstall}
        onClose={() => setShowInstallModal(false)}
        onToast={showToast}
      />

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
};
