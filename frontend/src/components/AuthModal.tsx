import React, { useState } from 'react';
import { api } from '../api';
import type { DemoAccount, UserSummary } from '../types';

interface Props {
  open: boolean;
  currentUser: UserSummary;
  isDemoUser: boolean;
  demoAccounts: DemoAccount[];
  onAuthSuccess: (token: string, user: UserSummary, message: string) => Promise<void>;
  onSwitchDemo: (account: string) => Promise<void>;
  onClose: () => void;
}

export const AuthModal: React.FC<Props> = ({
  open,
  currentUser,
  isDemoUser,
  demoAccounts,
  onAuthSuccess,
  onSwitchDemo,
  onClose,
}) => {
  const [mode, setMode] = useState<'login' | 'register'>('register');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  // 登录表单
  const [loginAccount, setLoginAccount] = useState('');
  const [loginPassword, setLoginPassword] = useState('');

  // 注册表单
  const [regAccount, setRegAccount] = useState('');
  const [regName, setRegName] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regLevel, setRegLevel] = useState('本科');
  const [regGrade, setRegGrade] = useState('大三');
  const [regMajor, setRegMajor] = useState('');
  const [regCampus, setRegCampus] = useState('旗山校区');

  if (!open) return null;

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await api.login(loginAccount.trim(), loginPassword);
      await onAuthSuccess(res.access_token, res.user, `欢迎回来，${res.user.display_name}！`);
      onClose();
    } catch (err: any) {
      setError(err?.message || '登录失败，请检查账号和密码');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await api.register({
        account: regAccount.trim(),
        display_name: regName.trim(),
        password: regPassword,
        education_level: regLevel,
        grade: regGrade,
        major: regMajor.trim() || undefined,
        campus: regCampus,
      });
      await onAuthSuccess(
        res.access_token,
        res.user,
        `账号 ${res.user.account} 注册成功，已进入你的专属办事空间！`
      );
      onClose();
    } catch (err: any) {
      setError(err?.message || '注册失败，请检查填写内容');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" style={{ maxWidth: 480 }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div>
            <div className="eyebrow">PERSONAL ACCOUNT · 数据按账号严格隔离</div>
            <h2 style={{ margin: 0 }}>账号登录与注册</h2>
          </div>
          <button className="quiet-button" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="card" style={{ padding: '10px 12px', marginBottom: 14, background: '#f7faf8' }}>
          <div style={{ fontSize: 12.5, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <span>
              当前身份：<strong>{currentUser.display_name}</strong>（{currentUser.account}）
            </span>
            <span className={`badge ${isDemoUser ? 'warn' : 'pass'}`}>
              {isDemoUser ? '公共演示账号' : '个人专属账号'}
            </span>
          </div>
        </div>

        <div className="tab-group" style={{ marginBottom: 14 }}>
          <button
            type="button"
            className={`tab-btn ${mode === 'register' ? 'active' : ''}`}
            onClick={() => {
              setMode('register');
              setError('');
            }}
          >
            新同学注册
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === 'login' ? 'active' : ''}`}
            onClick={() => {
              setMode('login');
              setError('');
            }}
          >
            已有账号登录
          </button>
        </div>

        {error && (
          <div className="risk-box" style={{ marginBottom: 12, background: '#fdecec', borderColor: '#f3c3bf', color: '#9c2c24' }}>
            {error}
          </div>
        )}

        {mode === 'login' ? (
          <form className="form-grid" onSubmit={handleLogin}>
            <label className="form-field">
              学号 / 登录账号
              <input
                className="input-box"
                required
                placeholder="例如：102401416 或你的用户名"
                value={loginAccount}
                onChange={(e) => setLoginAccount(e.target.value)}
              />
            </label>
            <label className="form-field">
              密码
              <input
                className="input-box"
                type="password"
                required
                placeholder="请输入登录密码"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
              />
            </label>
            <button className="primary-button" type="submit" disabled={submitting}>
              {submitting ? '正在登录…' : '立即登录'}
            </button>
          </form>
        ) : (
          <form className="form-grid" onSubmit={handleRegister}>
            <div className="form-row-2">
              <label className="form-field">
                学号 / 登录账号 *
                <input
                  className="input-box"
                  required
                  minLength={3}
                  pattern="[A-Za-z0-9_.\-]+"
                  title="仅支持字母、数字、下划线、点或短横线，至少3位"
                  placeholder="如：102401416"
                  value={regAccount}
                  onChange={(e) => setRegAccount(e.target.value)}
                />
              </label>
              <label className="form-field">
                姓名 / 昵称 *
                <input
                  className="input-box"
                  required
                  placeholder="如：张同学"
                  value={regName}
                  onChange={(e) => setRegName(e.target.value)}
                />
              </label>
            </div>
            <label className="form-field">
              设置密码（至少 6 位，采用加盐哈希存储）*
              <input
                className="input-box"
                type="password"
                required
                minLength={6}
                placeholder="至少 6 位密码"
                value={regPassword}
                onChange={(e) => setRegPassword(e.target.value)}
              />
            </label>
            <div className="form-row-2">
              <label className="form-field">
                学历阶段（用于政策筛选）
                <select className="select-box" value={regLevel} onChange={(e) => setRegLevel(e.target.value)}>
                  <option value="本科">本科</option>
                  <option value="专科">专科</option>
                  <option value="硕士研究生">硕士研究生</option>
                  <option value="博士研究生">博士研究生</option>
                </select>
              </label>
              <label className="form-field">
                年级
                <select className="select-box" value={regGrade} onChange={(e) => setRegGrade(e.target.value)}>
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
            <div className="form-row-2">
              <label className="form-field">
                专业（选填）
                <input
                  className="input-box"
                  placeholder="如：软件工程"
                  value={regMajor}
                  onChange={(e) => setRegMajor(e.target.value)}
                />
              </label>
              <label className="form-field">
                校区
                <select className="select-box" value={regCampus} onChange={(e) => setRegCampus(e.target.value)}>
                  <option value="旗山校区">旗山校区</option>
                  <option value="怡山校区">怡山校区</option>
                  <option value="铜盘校区">铜盘校区</option>
                  <option value="晋江校区">晋江校区</option>
                </select>
              </label>
            </div>
            <button className="primary-button" type="submit" disabled={submitting}>
              {submitting ? '正在创建专属空间…' : '创建个人账号并登录'}
            </button>
          </form>
        )}

        <div style={{ marginTop: 16, paddingTop: 12, borderTop: '1px solid #e7eee9' }}>
          <div style={{ fontSize: 11.5, color: '#6f8077', marginBottom: 8 }}>
            发布会/体验快捷通道（切换内置演示角色，默认密码 <code>fzu2026</code>）：
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {demoAccounts.map((acc) => (
              <button
                key={acc.account}
                type="button"
                className="quiet-button"
                style={{ fontSize: 11.5, minHeight: 28, padding: '0 9px' }}
                onClick={async () => {
                  await onSwitchDemo(acc.account);
                  onClose();
                }}
              >
                {acc.display_name}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
