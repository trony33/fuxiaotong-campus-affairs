import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';

interface Props {
  open: boolean;
  canDirectInstall: boolean;
  isStandalone: boolean;
  onDirectInstall: () => Promise<void>;
  onClose: () => void;
  onToast: (msg: string) => void;
}

export const InstallAppModal: React.FC<Props> = ({
  open,
  canDirectInstall,
  isStandalone,
  onDirectInstall,
  onClose,
  onToast,
}) => {
  const [qrDataUrl, setQrDataUrl] = useState('');
  const [shareUrl, setShareUrl] = useState('');

  useEffect(() => {
    if (!open) return;
    const url = window.location.origin;
    setShareUrl(url);
    QRCode.toDataURL(url, {
      width: 220,
      margin: 2,
      color: { dark: '#0a523e', light: '#ffffff' },
    })
      .then(setQrDataUrl)
      .catch(() => setQrDataUrl(''));
  }, [open]);

  if (!open) return null;

  const isLocalhost = /^https?:\/\/(localhost|127\.0\.0\.1)/i.test(shareUrl);
  const isIOS = /iPhone|iPad|iPod/i.test(navigator.userAgent);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      onToast('链接已复制');
    } catch {
      onToast('请手动复制上方网址');
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" style={{ maxWidth: 520 }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div>
            <h2 style={{ margin: 0 }}>手机访问与添加到桌面</h2>
          </div>
          <button className="quiet-button" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="install-qr-box">
          {qrDataUrl && <img src={qrDataUrl} alt="福晓通访问二维码" className="install-qr-img" />}
          <div style={{ flex: 1, minWidth: 200 }}>
            <strong>手机扫码打开福晓通</strong>
            <div className="install-url-row">
              <code>{shareUrl}</code>
              <button className="quiet-button" onClick={handleCopy}>
                复制链接
              </button>
            </div>
            {isLocalhost ? (
              <p className="install-tip warn">
                当前为本机地址，部署上线后这里会自动生成公网二维码。
              </p>
            ) : (
              <p className="install-tip ok">
                用手机浏览器打开后，可添加到桌面随时使用。
              </p>
            )}
          </div>
        </div>

        {isStandalone ? (
          <div className="card" style={{ background: '#e7f4ee', borderColor: '#b7dcc9', marginTop: 14 }}>
            <strong style={{ color: '#0a523e' }}>已作为桌面应用打开</strong>
          </div>
        ) : (
          <div className="install-steps-grid">
            <div className={`install-platform-card ${isIOS ? 'highlight' : ''}`}>
              <div className="answer-head" style={{ marginBottom: 6 }}>
                <strong>iPhone / iPad（Safari）</strong>
              </div>
              <ol className="install-ol">
                <li>用系统自带 <strong>Safari</strong> 打开上方网址（微信扫码请点右上角「···」选择在默认浏览器打开）。</li>
                <li>点击右下角 <strong>「···」</strong> 菜单再点 <strong>「共享」</strong>（旧版系统为底部中间的共享图标）。</li>
                <li>下滑选择 <strong>「添加到主屏幕」</strong>（若未显示可点「更多」），再点右上角 <strong>「添加」</strong>。</li>
              </ol>
            </div>

            <div className={`install-platform-card ${!isIOS ? 'highlight' : ''}`}>
              <div className="answer-head" style={{ marginBottom: 6 }}>
                <strong>Android 手机</strong>
              </div>
              {canDirectInstall ? (
                <div>
                  <button className="primary-button" onClick={onDirectInstall}>
                    添加到手机桌面
                  </button>
                </div>
              ) : (
                <ol className="install-ol">
                  <li>在浏览器中打开网址后，点击右上角菜单。</li>
                  <li>选择 <strong>「安装应用」</strong> 或 <strong>「添加到主屏幕」</strong>。</li>
                </ol>
              )}
            </div>
          </div>
        )}

        <div className="modal-foot">
          <button className="primary-button" onClick={onClose}>
            关闭
          </button>
        </div>
      </div>
    </div>
  );
};
