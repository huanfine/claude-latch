import Foundation
import WebKit

/// 内置 WebView 的 WebRTC 出口探测：加载本地页面，用 RTCPeerConnection + 公共 STUN 收集 srflx 候选 IP。
/// WebKit 会把 host 候选 mDNS 化，但 srflx 候选仍会暴露（WebKit bug 201640），不需要摄像头/麦克风权限。
@MainActor
final class WebRTCProbe: NSObject, WKScriptMessageHandler {
    private var webView: WKWebView?
    private var continuation: CheckedContinuation<String, Never>?
    private var finished = false

    func run(timeout: TimeInterval = 8) async -> String {
        await withCheckedContinuation { (cont: CheckedContinuation<String, Never>) in
            continuation = cont
            let controller = WKUserContentController()
            controller.add(self, name: "stun")
            let config = WKWebViewConfiguration()
            config.userContentController = controller
            let view = WKWebView(frame: CGRect(x: 0, y: 0, width: 1, height: 1), configuration: config)
            webView = view
            view.loadHTMLString(Self.html, baseURL: nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + timeout) { [weak self] in
                Task { @MainActor in self?.finish("") }
            }
        }
    }

    private func finish(_ ip: String) {
        guard !finished else { return }
        finished = true
        webView?.stopLoading()
        webView = nil
        let c = continuation
        continuation = nil
        c?.resume(returning: ip)
    }

    nonisolated func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let ip = (message.body as? String) ?? ""
        Task { @MainActor [weak self] in
            self?.finish(ip)
        }
    }

    private static let html = """
    <!doctype html>
    <html><body><script>
    (function () {
      var done = false;
      function send(ip) {
        if (done) { return; }
        done = true;
        try { window.webkit.messageHandlers.stun.postMessage(ip || ""); } catch (e) {}
      }
      try {
        var pc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] });
        pc.createDataChannel("probe");
        pc.onicecandidate = function (e) {
          if (!e.candidate || !e.candidate.candidate) { return; }
          var parts = e.candidate.candidate.split(" ");
          if (parts.length >= 8 && parts[7] === "srflx" && parts[4]) {
            send(parts[4]);
          }
        };
        pc.createOffer().then(function (offer) { return pc.setLocalDescription(offer); }).catch(function () { send(""); });
        setTimeout(function () { send(""); }, 6000);
      } catch (e) {
        send("");
      }
    })();
    </script></body></html>
    """
}
