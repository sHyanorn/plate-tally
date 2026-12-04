import Core
import Estimation
import Foundation

/// The client's answer to one call (lm_result of App/LocalModel).
public struct Answer: Equatable, Sendable {
    /// The generated text without the end token.
    public let text: String
    public let stopReason: String
    public let promptTokens: Int
    public let outputTokens: Int
    public let imageMS: Double
    public let promptMS: Double
    public let generateMS: Double

    public init(
        text: String, stopReason: String, promptTokens: Int, outputTokens: Int, imageMS: Double, promptMS: Double,
        generateMS: Double
    ) {
        self.text = text
        self.stopReason = stopReason
        self.promptTokens = promptTokens
        self.outputTokens = outputTokens
        self.imageMS = imageMS
        self.promptMS = promptMS
        self.generateMS = generateMS
    }
}

/// What one call of the client gave back.
public enum ClientResult: Equatable, Sendable {
    case answered(Answer)
    /// lm_run returned -1 with this message.
    case failed(message: String)
}

/// ProcessInfo.ThermalState by name.
public enum ThermalState: String, Codable, Sendable {
    case nominal, fair, serious, critical
}

/// What the build reads of the phone before or after a call.
public struct DeviceReadings: Equatable, Sendable {
    public let modelIdentifier: String
    public let iosVersion: String
    /// os_proc_available_memory, in bytes.
    public let availableMemory: Int
    /// phys_footprint of TASK_VM_INFO, in bytes.
    public let footprint: Int
    public let thermalState: ThermalState
    /// From 0 to 1, as UIDevice gives it; -1 when the level is unknown.
    public let batteryLevel: Double
    public let charging: Bool

    public init(
        modelIdentifier: String, iosVersion: String, availableMemory: Int, footprint: Int,
        thermalState: ThermalState, batteryLevel: Double, charging: Bool
    ) {
        self.modelIdentifier = modelIdentifier
        self.iosVersion = iosVersion
        self.availableMemory = availableMemory
        self.footprint = footprint
        self.thermalState = thermalState
        self.batteryLevel = batteryLevel
        self.charging = charging
    }
}

/// The status and reason of a record, as the scorer's classify derives them.
public struct Judgement: Equatable, Sendable {
    public let status: String
    public let reason: String

    /// A call that the client reports as failed (amendment 4, Response handling).
    public static let clientError = Judgement(status: "error", reason: PhoneRecord.errorType)

    /// The app's reply handling on a response: Estimation.read, as the app reads a reply of the API.
    public static func of(response: Data) throws(PhoneRunError) -> Judgement {
        let reply: Reply
        do throws(EstimationError) {
            reply = try Estimation.read(status: 200, body: response)
        } catch {
            throw PhoneRunError(
                what: "the reply cannot be judged", expected: "a response with its usage", saw: error.description)
        }
        switch reply.items {
        case .success: return Judgement(status: "ok", reason: "")
        case .failure(let error) where error.reason == .refusal: return Judgement(status: "refusal", reason: "refusal")
        case .failure(let error): return Judgement(status: "invalid", reason: error.reason.rawValue)
        }
    }
}

/// One record of the cell in the form that eval/plate_eval/smoke.py writes for the client's calls, with what
/// amendment 4 adds (Records and scoring) and eval/plate_eval/phone.py reads.
public struct PhoneRecord: Codable, Equatable, Sendable {
    public struct Block: Codable, Equatable, Sendable {
        public let type: String
        public let text: String
    }

    public struct Usage: Codable, Equatable, Sendable {
        public let inputTokens: Int
        public let outputTokens: Int

        enum CodingKeys: String, CodingKey {
            case inputTokens = "input_tokens", outputTokens = "output_tokens"
        }
    }

    public struct Timings: Codable, Equatable, Sendable {
        public let promptN: Int
        public let promptMS: Double
        public let predictedN: Int
        public let predictedMS: Double

        enum CodingKeys: String, CodingKey {
            case promptN = "prompt_n", promptMS = "prompt_ms", predictedN = "predicted_n", predictedMS = "predicted_ms"
        }
    }

    public struct Response: Codable, Equatable, Sendable {
        public let model: String
        public let content: [Block]
        public let stopReason: String
        public let usage: Usage
        public let timings: Timings

        enum CodingKeys: String, CodingKey {
            case model, content, usage, timings
            case stopReason = "stop_reason"
        }
    }

    /// The error of a failed call, in the form of the runner's API errors (eval/plate_eval/runner.py).
    public struct ClientError: Codable, Equatable, Sendable {
        public let type: String
        public let message: String

        enum CodingKeys: String, CodingKey {
            case type, message, status
            case requestID = "request_id"
        }

        init(message: String) {
            type = PhoneRecord.errorType
            self.message = String(
                String.UnicodeScalarView(message.unicodeScalars.prefix(PhoneRecord.errorMessageLimit)))
        }

        public init(from decoder: Decoder) throws {
            let values = try decoder.container(keyedBy: CodingKeys.self)
            type = try values.decode(String.self, forKey: .type)
            message = try values.decode(String.self, forKey: .message)
        }

        public func encode(to encoder: Encoder) throws {
            var values = encoder.container(keyedBy: CodingKeys.self)
            try values.encode(type, forKey: .type)
            try values.encode(message, forKey: .message)
            try values.encodeNil(forKey: .status)
            try values.encodeNil(forKey: .requestID)
        }
    }

    public struct Runtime: Codable, Equatable, Sendable {
        public let client: String
        public let llamaCPP: String
        public let device: String
        /// nil when the call failed.
        public let imageMS: Double?

        enum CodingKeys: String, CodingKey {
            case client, device
            case llamaCPP = "llama_cpp", imageMS = "image_ms"
        }

        public func encode(to encoder: Encoder) throws {
            var values = encoder.container(keyedBy: CodingKeys.self)
            try values.encode(client, forKey: .client)
            try values.encode(llamaCPP, forKey: .llamaCPP)
            try values.encode(device, forKey: .device)
            try values.encode(imageMS, forKey: .imageMS)
        }
    }

    public struct Device: Codable, Equatable, Sendable {
        public let modelIdentifier: String
        public let iosVersion: String
        public let availableMemoryBefore: Int
        public let availableMemoryAfter: Int
        public let footprintBefore: Int
        public let footprintAfter: Int
        public let thermalState: ThermalState
        public let batteryLevel: Double
        public let charging: Bool

        enum CodingKeys: String, CodingKey {
            case charging
            case modelIdentifier = "model_identifier", iosVersion = "ios_version"
            case availableMemoryBefore = "available_memory_before", availableMemoryAfter = "available_memory_after"
            case footprintBefore = "footprint_before", footprintAfter = "footprint_after"
            case thermalState = "thermal_state", batteryLevel = "battery_level"
        }
    }

    public static let errorType = "LocalModelError"
    /// eval/plate_eval/config.py ERROR_MESSAGE_MAX_CHARS, in code points as Python counts them.
    static let errorMessageLimit = 500

    public let dishID: String
    public let model: String
    public let promptID: String
    public let promptSHA256: String
    public let imageSHA256: String
    public let imageWidth: Int
    public let imageHeight: Int
    public let response: Response?
    public let error: ClientError?
    public let startedUTC: String
    public let elapsedS: Double
    public let runtime: Runtime
    public let device: Device
    public let status: String
    public let reason: String

    enum CodingKeys: String, CodingKey {
        case model, request, attempts, response, error, runtime, device, status, reason
        case dishID = "dish_id", promptID = "prompt_id", promptSHA256 = "prompt_sha256"
        case imageSHA256 = "image_sha256", imageWidth = "image_width", imageHeight = "image_height"
        case startedUTC = "started_utc", elapsedS = "elapsed_s"
    }

    /// The record of one call. `prefix` is ReplyText.prefix of the chat prompt; `png` the bytes passed to the
    /// client and `pngSHA256` their SHA-256; `elapsed` the wall time of lm_run.
    public static func make(
        call: Call, png: Data, pngSHA256: String, result: ClientResult, prefix: String, started: Date,
        elapsed: Duration, before: DeviceReadings, after: DeviceReadings
    ) throws(PhoneRunError) -> PhoneRecord {
        let (width, height) = try pngSize(png)
        var response: Response?
        var error: ClientError?
        var imageMS: Double?
        let judgement: Judgement
        switch result {
        case .answered(let answer):
            let made = Response(
                model: Cell.id, content: [Block(type: "text", text: prefix + answer.text)],
                stopReason: answer.stopReason,
                usage: Usage(inputTokens: answer.promptTokens, outputTokens: answer.outputTokens),
                timings: Timings(
                    promptN: answer.promptTokens, promptMS: answer.promptMS, predictedN: answer.outputTokens,
                    predictedMS: answer.generateMS))
            judgement = try Judgement.of(response: try encoded(made))
            response = made
            imageMS = answer.imageMS
        case .failed(let message):
            error = ClientError(message: message)
            judgement = .clientError
        }
        return PhoneRecord(
            dishID: call.dish.id, model: Cell.id, promptID: Cell.promptID, promptSHA256: Cell.promptSHA256,
            imageSHA256: pngSHA256, imageWidth: width, imageHeight: height, response: response, error: error,
            startedUTC: UTC.text(started), elapsedS: seconds(elapsed),
            runtime: Runtime(client: "App/LocalModel", llamaCPP: "b12927", device: "gpu", imageMS: imageMS),
            device: Device(
                modelIdentifier: before.modelIdentifier, iosVersion: before.iosVersion,
                availableMemoryBefore: before.availableMemory, availableMemoryAfter: after.availableMemory,
                footprintBefore: before.footprint, footprintAfter: after.footprint,
                thermalState: before.thermalState, batteryLevel: before.batteryLevel, charging: before.charging),
            status: judgement.status, reason: judgement.reason)
    }

    /// The bytes of the record's file: sorted keys, indented, with a final line feed. The keys are those of
    /// smoke.py; `request` is null, since the client takes the chat prompt and no API request exists, and
    /// `attempts` is empty.
    public func encoded() throws(PhoneRunError) -> Data {
        try Self.encoded(self, pretty: true) + Data("\n".utf8)
    }

    public init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        dishID = try values.decode(String.self, forKey: .dishID)
        model = try values.decode(String.self, forKey: .model)
        promptID = try values.decode(String.self, forKey: .promptID)
        promptSHA256 = try values.decode(String.self, forKey: .promptSHA256)
        imageSHA256 = try values.decode(String.self, forKey: .imageSHA256)
        imageWidth = try values.decode(Int.self, forKey: .imageWidth)
        imageHeight = try values.decode(Int.self, forKey: .imageHeight)
        response = try values.decode(Response?.self, forKey: .response)
        error = try values.decode(ClientError?.self, forKey: .error)
        startedUTC = try values.decode(String.self, forKey: .startedUTC)
        elapsedS = try values.decode(Double.self, forKey: .elapsedS)
        runtime = try values.decode(Runtime.self, forKey: .runtime)
        device = try values.decode(Device.self, forKey: .device)
        status = try values.decode(String.self, forKey: .status)
        reason = try values.decode(String.self, forKey: .reason)
    }

    public func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(dishID, forKey: .dishID)
        try values.encode(model, forKey: .model)
        try values.encode(promptID, forKey: .promptID)
        try values.encode(promptSHA256, forKey: .promptSHA256)
        try values.encode(imageSHA256, forKey: .imageSHA256)
        try values.encode(imageWidth, forKey: .imageWidth)
        try values.encode(imageHeight, forKey: .imageHeight)
        try values.encodeNil(forKey: .request)
        try values.encode([String](), forKey: .attempts)
        try values.encode(response, forKey: .response)
        try values.encode(error, forKey: .error)
        try values.encode(startedUTC, forKey: .startedUTC)
        try values.encode(elapsedS, forKey: .elapsedS)
        try values.encode(runtime, forKey: .runtime)
        try values.encode(device, forKey: .device)
        try values.encode(status, forKey: .status)
        try values.encode(reason, forKey: .reason)
    }

    init(
        dishID: String, model: String, promptID: String, promptSHA256: String, imageSHA256: String, imageWidth: Int,
        imageHeight: Int, response: Response?, error: ClientError?, startedUTC: String, elapsedS: Double,
        runtime: Runtime, device: Device, status: String, reason: String
    ) {
        self.dishID = dishID
        self.model = model
        self.promptID = promptID
        self.promptSHA256 = promptSHA256
        self.imageSHA256 = imageSHA256
        self.imageWidth = imageWidth
        self.imageHeight = imageHeight
        self.response = response
        self.error = error
        self.startedUTC = startedUTC
        self.elapsedS = elapsedS
        self.runtime = runtime
        self.device = device
        self.status = status
        self.reason = reason
    }

    /// Seconds to three decimals, rounded half up on the exact duration.
    static func seconds(_ duration: Duration) -> Double {
        let (whole, atto) = duration.components
        let millis = whole * 1000 + (atto + 500_000_000_000_000) / 1_000_000_000_000_000
        return Double(millis) / 1000
    }

    /// Width and height from the IHDR chunk, as eval/plate_eval/data.py png_size reads them.
    static func pngSize(_ png: Data) throws(PhoneRunError) -> (Int, Int) {
        let head = [UInt8](png.prefix(24))
        guard head.count == 24, head[0..<8] == [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A],
            head[12..<16] == [0x49, 0x48, 0x44, 0x52]
        else {
            throw PhoneRunError(
                what: "the image is not a PNG", expected: "a PNG file with an IHDR chunk",
                saw: "the bytes \(head.map { String(format: "%02x", $0) }.joined())")
        }
        func number(_ at: Int) -> Int { head[at..<(at + 4)].reduce(0) { $0 << 8 | Int($1) } }
        return (number(16), number(20))
    }

    static func encoded(_ value: some Encodable, pretty: Bool = false) throws(PhoneRunError) -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        if pretty { encoder.outputFormatting.insert(.prettyPrinted) }
        do {
            return try encoder.encode(value)
        } catch {
            throw PhoneRunError(
                what: "the data cannot be written as JSON", expected: "numbers that are finite",
                saw: String(describing: error))
        }
    }
}

/// Times as eval/ writes them: Python's isoformat to the second, which drops the fraction, in UTC
/// ("2026-12-03T09:24:29+00:00").
public enum UTC {
    public static func text(_ date: Date) -> String {
        let second = Date(timeIntervalSince1970: date.timeIntervalSince1970.rounded(.down))
        return String(second.formatted(.iso8601).dropLast()) + "+00:00"
    }
}
