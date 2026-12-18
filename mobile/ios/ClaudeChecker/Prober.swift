import Foundation

struct HTTPOutcome {
    let status: Int
    let body: String
    let elapsedMs: Int
}

/// 极简 HTTP 探测：只发 GET，不跟随额外状态，不缓存。
/// 状态码 0 表示连接失败/超时（对齐桌面 curl 的 000）。
enum Prober {
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.requestCachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        config.urlCache = nil
        config.timeoutIntervalForRequest = 10
        config.timeoutIntervalForResource = 12
        return URLSession(configuration: config)
    }()

    static let defaultUA = "ClaudeChecker-Mobile/0.1 (iOS)"

    static func get(_ urlString: String, timeout: TimeInterval = 8, ua: String = defaultUA) async -> HTTPOutcome {
        guard let url = URL(string: urlString) else {
            return HTTPOutcome(status: 0, body: "", elapsedMs: 0)
        }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = timeout
        request.setValue(ua, forHTTPHeaderField: "User-Agent")
        request.setValue("no-cache", forHTTPHeaderField: "Cache-Control")

        let start = Date()
        do {
            let (data, response) = try await session.data(for: request)
            let ms = Int(Date().timeIntervalSince(start) * 1000)
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            let body = String(data: data.prefix(256 * 1024), encoding: .utf8) ?? ""
            return HTTPOutcome(status: code, body: body, elapsedMs: ms)
        } catch {
            return HTTPOutcome(status: 0, body: "", elapsedMs: 0)
        }
    }
}
