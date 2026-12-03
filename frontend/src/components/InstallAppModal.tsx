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
      onToast('访问网址已复制到剪贴板');
    } catch {
      onToast('请手动复制上方网址');
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div>
            <div className="eyebrow">MOBILE PWA · 免商店安装到手机桌面</div>
            <h2 style={{ margin: 0 }}>手机安装与扫码体验</h2>
          </div>
          <button className="quiet-button" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="install-qr-box">
          {qrDataUrl && <img src={qrDataUrl} alt="福晓通访问二维码" className="install-qr-img" />}
          <div style={{ flex: 1, minWidth: 200 }}>
            <strong>扫一扫在手机打开「福晓通」</strong>
            <div className="install-url-row">
              <code>{shareUrl}</code>
              <button className="quiet-button" onClick={handleCopy}>
                复制链接
              </button>
            </div>
            {isLocalhost ? (
              <p className="install-tip warn">
                当前为本机回环地址（127.0.0.1），仅本机可访问。部署到 Render/Zeabur 获得公网 HTTPS 网址后，此处二维码会自动切换为全网可扫的公网二维码！
              </p>
            ) : (
              <p className="install-tip ok">
                ✓ 当前已为公网/局域网地址，手机微信或相机扫码后在浏览器中打开，即可直接安装到桌面！
              </p>
            )}
          </div>
        </div>

        {isStandalone ? (
          <div className="card" style={{ background: '#e7f4ee', borderColor: '#b7dcc9', marginTop: 14 }}>
            <strong style={{ color: '#0a523e' }}>✓ 你当前正在以独立手机应用（PWA）模式运行福晓通！</strong>
          </div>
        ) : (
          <div className="install-steps-grid">
            <div className={`install-platform-card ${isIOS ? 'highlight' : ''}`}>
              <div className="answer-head" style={{ marginBottom: 6 }}>
                <strong>🍎 iPhone / iPad（iOS Safari）</strong>
                <span className="badge pass">免 App Store 官方支持</span>
              </div>
              <ol className="install-ol">
                <li>用系统自带的 <strong>Safari 浏览器</strong>打开上方网址（微信内请点右上角「···」选择在默认浏览器打开）。</li>
                <li>点击底部工具栏中间的 <strong>分享按钮（方框加向上箭头 ⬆）</strong>。</li>
                <li>下滑点击 <strong>「添加到主屏幕」</strong> → 点右上角「添加」，iPhone 桌面即出现独立「福晓通」App 图标！</li>
              </ol>
            </div>

            <div className={`install-platform-card ${!isIOS ? 'highlight' : ''}`}>
              <div className="answer-head" style={{ marginBottom: 6 }}>
                <strong>🤖 Android 手机（Chrome / Edge / 系统浏览器）</strong>
                <span className="badge clarify">一键安装</span>
              </div>
              {canDirectInstall ? (
                <div>
                  <p style={{ fontSize: 12.5, marginBottom: 10 }}>当前浏览器已就绪，点击下方按钮即可直接安装到桌面：</p>
                  <button className="primary-button" onClick={onDirectInstall}>
                    ⬇ 立即安装「福晓通」应用
                  </button>
                </div>
              ) : (
                <ol className="install-ol">
                  <li>在 Chrome / Edge 浏览器打开网址后，点击右上角 <strong>菜单（⋮）</strong>。</li>
                  <li>选择 <strong>「安装应用」</strong> 或 <strong>「添加到主屏幕」</strong>。</li>
                  <li>确认后即可像普通原生 App 一样全屏启动，隐藏浏览器地址栏。</li>
                </ol>
              )}
            </div>
          </div>
        )}

        <div className="modal-foot">
          <button className="primary-button" onClick={onClose}>
            我知道了
          </button>
        </div>
      </div>
    </div>
  );
};
