import Core
import Estimation
import Foundation
import Tally

/// The one place that talks to the network (R22). It adds the key of the request's provider just before the
/// request leaves, so a key is in no record, no log and no package code, and goes only to its provider (R23).
/// It never retries (R7).
struct URLSessionTransport: Sendable {
    let keys: Keys
    private let anthropicSession: URLSession
    private let kimiSession: URLSession

    /// Ephemeral by default, so nothing is cached on disk. An ephemeral configuration still keeps cookies in
    /// memory and times only the wait between two packets, so the sessions store and send no cookie and give
    /// the whole call the time of its model: 60 s for Claude Opus 5.6 (D015), 120 s for Kimi (D032). They follow no
    /// redirect.
    init(keys: Keys, configuration: URLSessionConfiguration = .ephemeral) {
        configuration.httpCookieStorage = nil
        configuration.httpShouldSetCookies = false
        func makeSession(for model: HostedModel) -> URLSession {
            // A configuration is a class, and a copy of one is of its class: each session gets its own timeout.
            let copy = configuration.copy() as! URLSessionConfiguration
            copy.timeoutIntervalForResource = model.callTimeout
            return URLSession(configuration: copy, delegate: RedirectRefusal(), delegateQueue: nil)
        }
        self.keys = keys
        self.anthropicSession = makeSession(for: .claudeOpus)
        self.kimiSession = makeSession(for: .kimi)
    }

    func session(for model: HostedModel) -> URLSession {
        switch model {
        case .claudeOpus: anthropicSession
        case .kimi: kimiSession
        }
    }

    var transport: Transport {
        { [self] request throws(TransportFailure) in try await send(request) }
    }

    func send(_ request: HTTPRequest) async throws(TransportFailure) -> HTTPResponse {
        let key: String?
        do throws(KeychainError) {
            key = try keys.store(for: request.model).read()
        } catch {
            throw TransportFailure(what: error.what, expected: error.expected, saw: error.saw)
        }
        guard let key else {
            let missing = MissingKey()
            throw TransportFailure(what: missing.what, expected: missing.expected, saw: missing.saw)
        }
        var urlRequest = URLRequest(url: request.url)
        urlRequest.httpMethod = request.method
        for (name, value) in request.headers { urlRequest.setValue(value, forHTTPHeaderField: name) }
        urlRequest.setValue(request.model.keyValue(key), forHTTPHeaderField: request.model.keyHeader)
        urlRequest.httpBody = request.body

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session(for: request.model).data(for: urlRequest)
        } catch {
            throw Self.failure(error, host: request.url.host() ?? request.url.absoluteString)
        }
        guard let http = response as? HTTPURLResponse else {
            throw TransportFailure(
                what: "the response is not an HTTP response", expected: "an HTTP response",
                saw: String(describing: type(of: response)))
        }
        return HTTPResponse(status: http.statusCode, body: data)
    }

    private static func failure(_ error: any Error, host: String) -> TransportFailure {
        let reason =
            (error as? URLError).map { "URL error \($0.code.rawValue), \($0.localizedDescription)" }
            ?? String(describing: error)
        return TransportFailure(what: "the request did not complete", expected: "a response from \(host)", saw: reason)
    }
}

/// Refuses every redirect, so a 3xx is the final response and reaches the package, which takes it for an error.
/// Followed, it would carry the key, and with a 307 the photo, to another host in a second request (R4, R22, R23).
private final class RedirectRefusal: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest
    ) async -> URLRequest? {
        nil
    }
}
