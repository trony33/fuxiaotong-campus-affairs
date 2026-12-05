import React, { useEffect, useRef, useState } from 'react';
import type { ChatMessage, Citation, StructuredAnswer, UserSummary } from '../types';

interface Props {
  user: UserSummary;
  messages: ChatMessage[];
  sending: boolean;
  onSend: (question: string) => Promise<void>;
  onNewChat: () => void;
  onAction: (action: string, ans: StructuredAnswer, messageId?: number) => void;
  onOpenCitation: (citation: Citation) => void;
  onNavigate: (view: string) => void;
}

const QUICK_PROMPTS = [
  {
    tag: '请',
    color: 'green',
    title: '请假怎么办理',
    sub: '审批流程、证明材料与销假说明',
    question: '我想请假，怎么办理，谁审批？',
  },
  {
    tag: '病',
    color: 'green',
    title: '本科生病假 5 天',
    sub: '所需材料清单与对应审批人',
    question: '本科生病假5天，需要什么材料，谁审批？',
  },
  {
    tag: '奖',
    color: 'amber',
    title: '奖助学金兼得规则',
    sub: '国家奖学金、励志奖学金与助学金',
    question: '国家奖学金和国家励志奖学金能同时拿吗？国家助学金呢？',
  },
  {
    tag: '考',
    color: 'blue',
    title: '期末考试缓考',
    sub: '因病申请缓考的条件与手续',
    question: '期末生病怎么申请缓考？需要什么材料？',
  },
];

function gateBadgeClass(gateResult?: string): string {
  if (gateResult === 'PASS') return 'pass';
  if (gateResult === 'WARN') return 'warn';
  if (gateResult === 'CLARIFY') return 'clarify';
  if (gateResult === 'DEGRADED' || gateResult === 'BLOCKED') return 'degraded';
  return 'neutral';
}

export const AssistantView: React.FC<Props> = ({
  user,
  messages,
  sending,
  onSend,
  onNewChat,
  onAction,
  onOpenCitation,
  onNavigate,
}) => {
  const [input, setInput] = useState('');
  const [listening, setListening] = useState(false);
  const [voiceHint, setVoiceHint] = useState<string | null>(null);
  const recognitionRef = useRef<any>(null);
  const voiceBaseRef = useRef('');
  const streamEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    streamEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, sending]);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore cleanup error
      }
    };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setInput('');
    setVoiceHint(null);
    await onSend(text);
  };

  const handleVoiceInput = () => {
    if (listening && recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        setListening(false);
      }
      return;
    }

    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceHint('当前浏览器暂不支持网页语音识别，建议使用 Edge / Safari，或按 Win+H 调用系统语音输入。');
      return;
    }

    setVoiceHint(null);
    voiceBaseRef.current = input.trim();

    const rec = new SpeechRec();
    rec.lang = 'zh-CN';
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onstart = () => {
      setListening(true);
      setVoiceHint('正在聆听，请直接说话…（再次点击可结束）');
    };

    rec.onend = () => {
      setListening(false);
      recognitionRef.current = null;
      setVoiceHint((prev) => (prev && prev.startsWith('正在聆听') ? null : prev));
    };

    rec.onerror = (evt: any) => {
      setListening(false);
      recognitionRef.current = null;
      const errCode = evt?.error || 'unknown';
      const errorMap: Record<string, string> = {
        network:
          '浏览器内置语音识别服务连接失败（Chrome 依赖 Google 语音接口，国内直连会中断）。建议改用 Edge / iPhone Safari，或按 Win+H 使用系统语音输入。',
        'not-allowed': '未获得麦克风权限，请点击浏览器地址栏左侧图标允许使用麦克风。',
        'service-not-allowed': '当前浏览器禁止调用语音服务，请检查浏览器或系统麦克风隐私权限。',
        'audio-capture': '未检测到可用麦克风，请检查电脑或耳机录音设备是否已启用。',
        'no-speech': '没有检测到说话声音，请靠近麦克风再试一次。',
        aborted: '',
      };
      const msg = errCode in errorMap ? errorMap[errCode] : `语音识别失败（${errCode}），可先使用键盘或系统语音输入。`;
      setVoiceHint(msg || null);
    };

    rec.onresult = (evt: any) => {
      let transcript = '';
      for (let i = 0; i < evt.results.length; i += 1) {
        transcript += evt.results[i]?.[0]?.transcript || '';
      }
      const trimmed = transcript.trim();
      if (trimmed) {
        setInput(voiceBaseRef.current ? `${voiceBaseRef.current} ${trimmed}` : trimmed);
      }
    };

    recognitionRef.current = rec;
    try {
      rec.start();
    } catch {
      setListening(false);
      recognitionRef.current = null;
      setVoiceHint('无法启动麦克风，请刷新页面后重试。');
    }
  };

  const speakText = (text: string) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text.replace(/[【】*]/g, ''));
    utter.lang = 'zh-CN';
    utter.rate = 1.05;
    window.speechSynthesis.speak(utter);
  };

  const profile = user.profile;

  return (
    <div className="page-wrap">
      <div className="assistant-layout">
        <section className="conversation-column">
          <div className="page-header" style={{ marginBottom: 8 }}>
            <div>
              <div className="eyebrow">福州大学校园事务助手</div>
              <h1>你好，{user.display_name}</h1>
              <p>查政策、理流程、备材料，每条回答均附官方出处。</p>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="quiet-button" onClick={onNewChat}>
                ＋ 新对话
              </button>
            </div>
          </div>

          <div className="suggestion-row">
            {QUICK_PROMPTS.map((item) => (
              <button
                key={item.title}
                className="suggestion-card"
                disabled={sending}
                onClick={() => onSend(item.question)}
              >
                <span className={`suggestion-tag ${item.color}`}>{item.tag}</span>
                <span>
                  <strong>{item.title}</strong>
                  <small>{item.sub}</small>
                </span>
              </button>
            ))}
          </div>

          <div className="chat-stream" aria-live="polite">
            {messages.length === 0 ? (
              <div className="welcome-banner">
                有什么校园事务需要办理？可以直接提问，或点击上方常见事项开始。
              </div>
            ) : (
              messages.map((msg) => {
                if (msg.role === 'USER') {
                  return (
                    <div key={msg.message_id} className="chat-row user">
                      <span className="msg-avatar user">{user.display_name.slice(0, 1)}</span>
                      <div className="user-bubble">{msg.content}</div>
                    </div>
                  );
                }

                const s = msg.structured;
                return (
                  <div key={msg.message_id} className="chat-row assistant">
                    <span className="msg-avatar agent">校</span>
                    <div className="answer-card">
                      <div className="answer-head">
                        <div className="answer-head-left">
                          <strong>福晓通</strong>
                          <span className={`badge ${gateBadgeClass(s?.gate_result)}`}>
                            {s?.badge || '政策参考'}
                          </span>
                        </div>
                        <button
                          className="text-button"
                          title="语音播报"
                          onClick={() => speakText(s?.answer || msg.content)}
                        >
                          🔊 播报
                        </button>
                      </div>

                      <div className="answer-body">{s?.answer || msg.content}</div>

                      {s?.needs_clarification && s.clarification_options.length > 0 && (
                        <div className="clarify-chips">
                          {s.clarification_options.map((opt) => (
                            <button
                              key={opt}
                              className="clarify-chip"
                              disabled={sending}
                              onClick={() => onSend(opt)}
                            >
                              {opt}
                            </button>
                          ))}
                        </div>
                      )}

                      {s && s.steps.length > 0 && (
                        <div className="answer-block">
                          <div className="answer-block-title">
                            {s.gate_result === 'DEGRADED' ? '相关部门联系方式' : '办理步骤'}
                          </div>
                          <ol>
                            {s.steps.map((step, i) => (
                              <li key={i}>{step}</li>
                            ))}
                          </ol>
                        </div>
                      )}

                      {s && s.materials.length > 0 && (
                        <div className="answer-block">
                          <div className="answer-block-title">需要准备的材料</div>
                          <ul>
                            {s.materials.map((m, i) => (
                              <li key={i}>{m}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {s && s.risk_notes.length > 0 && (
                        <div className="risk-box">
                          <strong>注意事项：</strong>
                          {s.risk_notes.map((note, idx) => (
                            <div key={idx}>• {note}</div>
                          ))}
                        </div>
                      )}

                      {s && s.citations.length > 0 && (
                        <div>
                          {s.citations.map((cite) => (
                            <div key={cite.policy_version_id} className="citation-box">
                              <div>
                                <strong>
                                  ▤ {cite.policy_name}（v{cite.version_no}）
                                </strong>
                                <small>
                                  {cite.publisher} · 核验于 {cite.last_verified_at || '待确认'}
                                </small>
                              </div>
                              <button className="text-button" onClick={() => onOpenCitation(cite)}>
                                查看来源 ↗
                              </button>
                            </div>
                          ))}
                        </div>
                      )}

                      {s && s.tool_traces.length > 0 && (
                        <details className="trace-details">
                          <summary>
                            检索与核验记录（{s.tool_traces.length} 步 · {s.latency_ms}ms）
                          </summary>
                          <div className="trace-list">
                            <div className="trace-item">
                              <code>核验结果</code>：{s.gate_reason}
                            </div>
                            {s.tool_traces.map((tr, idx) => (
                              <div key={idx} className="trace-item">
                                <code>{tr.tool_name}</code>：{tr.result_summary}
                              </div>
                            ))}
                          </div>
                        </details>
                      )}

                      {s && s.suggested_actions.length > 0 && (
                        <div className="action-bar">
                          {s.suggested_actions.map((act) => (
                            <button
                              key={act}
                              className={`action-pill ${act.includes('材料清单') ? 'primary' : ''}`}
                              onClick={() => onAction(act, s, msg.message_id)}
                            >
                              {act}
                            </button>
                          ))}
                        </div>
                      )}

                      <div className="answer-foot">
                        <span>仅供参考，具体以学校最新官方文件为准</span>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
            {sending && (
              <div className="chat-row assistant">
                <span className="msg-avatar agent">校</span>
                <div className="answer-card">正在查询相关政策…</div>
              </div>
            )}
            <div ref={streamEndRef} />
          </div>

          <form className="composer" onSubmit={handleSubmit}>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSubmit(e);
                }
              }}
              placeholder="输入你想了解的校园事务，例如：优秀学生综合奖学金什么时候截止？"
              maxLength={500}
            />
            <div className="composer-bar">
              <span className="composer-hint">
                当前按「{profile?.education_level || '未设学历'} · {profile?.grade || '未设年级'}」匹配政策
              </span>
              <div className="composer-right">
                <button
                  type="button"
                  className="quiet-button"
                  onClick={handleVoiceInput}
                  title={listening ? '点击停止语音输入' : '语音输入'}
                >
                  {listening ? '⏹ 停止聆听' : '🎙 语音'}
                </button>
                <span className="composer-hint">{input.length}/500</span>
                <button className="primary-button" type="submit" disabled={sending || !input.trim()}>
                  发送 ↑
                </button>
              </div>
            </div>
            {voiceHint && (
              <div
                style={{
                  marginTop: 6,
                  fontSize: 12,
                  color: listening ? '#0a523e' : '#9a5b13',
                  background: listening ? '#edf7f2' : '#fff8eb',
                  border: `1px solid ${listening ? '#c5e2d3' : '#f1d6a7'}`,
                  borderRadius: 8,
                  padding: '6px 10px',
                }}
              >
                {voiceHint}
              </div>
            )}
          </form>
        </section>

        <aside className="context-rail">
          <div className="rail-card">
            <div className="rail-card-head">
              <h3>我的信息</h3>
              <button className="text-button" onClick={() => onNavigate('profile')}>
                修改
              </button>
            </div>
            <dl className="profile-kv">
              <div>
                <dt>学历</dt>
                <dd>{profile?.education_level || '未设置'}</dd>
              </div>
              <div>
                <dt>年级</dt>
                <dd>{profile?.grade || '未设置'}</dd>
              </div>
              <div>
                <dt>专业</dt>
                <dd>{profile?.major || '未设置'}</dd>
              </div>
              <div>
                <dt>校区</dt>
                <dd>{profile?.campus || '未设置'}</dd>
              </div>
            </dl>
          </div>

          <div className="rail-card">
            <div className="rail-card-head">
              <h3>大家常问</h3>
            </div>
            <div style={{ display: 'grid', gap: 7 }}>
              <button
                className="quiet-button"
                style={{ justifyContent: 'flex-start' }}
                onClick={() => onSend('本科生转专业有什么条件，怎么办理学分认定？')}
              >
                转专业条件与学分认定
              </button>
              <button
                className="quiet-button"
                style={{ justifyContent: 'flex-start' }}
                onClick={() => onSend('四六级考试怎么报名？六级有什么分数要求？')}
              >
                四六级报名与报考要求
              </button>
              <button
                className="quiet-button"
                style={{ justifyContent: 'flex-start' }}
                onClick={() => onSend('校园网连不上或无法弹出认证页怎么办？')}
              >
                校园网认证与故障报修
              </button>
              <button
                className="quiet-button"
                style={{ justifyContent: 'flex-start' }}
                onClick={() => onSend('毕业就业协议（三方协议）怎么网签和盖章？')}
              >
                就业协议网签与盖章
              </button>
              <button
                className="quiet-button"
                style={{ justifyContent: 'flex-start' }}
                onClick={() => onSend('今年优秀学生综合奖学金什么时候截止？')}
              >
                综合奖学金截止时间
              </button>
            </div>
          </div>

          <div className="rail-card" style={{ background: '#f6fbf8', borderColor: '#cde4d8' }}>
            <h3 style={{ margin: '0 0 6px', fontSize: 13, color: '#0a523e' }}>来源可查</h3>
            <p style={{ margin: 0, fontSize: 12, color: '#395548', lineHeight: 1.65 }}>
              回答基于已核验的校级规定整理；未核验或过期通知会自动提示，方便核对官方原文。
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
};
