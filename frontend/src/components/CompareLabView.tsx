import React, { useState } from 'react';
import { api } from '../api';
import type { CompareAgentResponse } from '../types';

const DEMO_CASES = [
  {
    label: '案例 1：动态截止日期防幻觉',
    question: '今年优秀学生综合奖学金什么时候截止？',
  },
  {
    label: '案例 2：本研请假审批差异与材料精度',
    question: '研究生病假5天需要什么材料，谁审批？',
  },
  {
    label: '案例 3：奖助学金互斥（兼得）硬规则',
    question: '国家奖学金和国家励志奖学金能同时拿吗？国家助学金呢？',
  },
  {
    label: '案例 4：待核验高风险事务拦截（缓考）',
    question: '期末考试生病能考完后补办缓考吗？',
  },
];

interface Props {
  onToast: (msg: string) => void;
}

export const CompareLabView: React.FC<Props> = ({ onToast }) => {
  const [question, setQuestion] = useState(DEMO_CASES[0].question);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<CompareAgentResponse | null>(null);

  const runCompare = async (q: string) => {
    const clean = q.trim();
    if (!clean) return;
    setQuestion(clean);
    setLoading(true);
    try {
      const data = await api.compareAgent(clean);
      setResult(data);
    } catch (err: any) {
      onToast(err?.message || '对比运行失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page-wrap">
      <div className="page-header">
        <div>
          <div className="eyebrow">DOMAIN AGENT BENCHMARK · 杀手级演示</div>
          <h1>领域定制前后效果对比实验室</h1>
          <p>
            同一校园办事问题，同屏对比“未做领域定制的通用模型裸答”与“福晓通单事务领域 Agent（画像过滤 + 受控工具 + 证据门禁）”的表现差异。
          </p>
        </div>
      </div>

      <div className="card">
        <div className="toolbar" style={{ marginBottom: 12 }}>
          <div className="tab-group">
            {DEMO_CASES.map((c) => (
              <button
                key={c.label}
                className={`tab-btn ${question === c.question ? 'active' : ''}`}
                onClick={() => runCompare(c.question)}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runCompare(question);
          }}
          style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}
        >
          <input
            className="input-box"
            style={{ flex: 1, minWidth: 260 }}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="输入任意校园事务问题，现场对比领域定制前后效果…"
          />
          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? '正在对比分析…' : '⚡ 开始同屏对比'}
          </button>
        </form>
      </div>

      {result && (
        <>
          <div className="compare-grid">
            <section className="compare-panel baseline">
              <div className="answer-head">
                <div>
                  <span className="badge degraded">定制前 · 通用模型裸答</span>
                  <h3 style={{ margin: '8px 0 0' }}>{result.baseline.model_label}</h3>
                </div>
              </div>
              <div className="answer-body" style={{ marginTop: 10 }}>
                {result.baseline.answer}
              </div>
              <ul className="risk-list">
                {result.baseline.risks_exposed.map((risk, idx) => (
                  <li key={idx}>{risk}</li>
                ))}
              </ul>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 12 }}>
                <span className="badge degraded">✗ 无官方出处</span>
                <span className="badge degraded">✗ 无画像过滤</span>
                <span className="badge degraded">✗ 无证据门禁</span>
              </div>
            </section>

            <section className="compare-panel domain">
              <div className="answer-head">
                <div>
                  <span className="badge pass">定制后 · 福晓通领域 Agent</span>
                  <h3 style={{ margin: '8px 0 0' }}>
                    门禁结论：{result.domain_agent.badge}（{result.domain_agent.gate_result}）
                  </h3>
                </div>
              </div>
              <div className="answer-body" style={{ marginTop: 10 }}>
                {result.domain_agent.answer}
              </div>

              {result.domain_agent.citations.length > 0 && (
                <div className="citation-box" style={{ marginTop: 12 }}>
                  <div>
                    <strong>
                      ▤ {result.domain_agent.citations[0].policy_name}（v
                      {result.domain_agent.citations[0].version_no}）
                    </strong>
                    <small>
                      {result.domain_agent.citations[0].publisher} · 核验日期{' '}
                      {result.domain_agent.citations[0].last_verified_at}
                    </small>
                  </div>
                </div>
              )}

              <ul className="highlight-list">
                {result.highlights.map((hl, idx) => (
                  <li key={idx}>{hl}</li>
                ))}
              </ul>

              {result.domain_agent.tool_traces.length > 0 && (
                <div className="trace-details" style={{ marginTop: 12 }}>
                  <strong>受控工具调用轨迹：</strong>
                  <div className="trace-list">
                    {result.domain_agent.tool_traces.map((t, i) => (
                      <div key={i} className="trace-item">
                        <code>{t.tool_name}</code> [{t.result_code}]：{t.result_summary}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
};
