import CryptoKit
import Foundation
import PhoneRun
import UIKit
import os

/// The phone's readings of amendment 4 (rules 8, 10 and 11, What is reported). Battery monitoring is turned on at
/// launch (PhoneRunApp); before that UIDevice reports the level as -1.
@MainActor enum Phone {
    static func readings() -> DeviceReadings {
        let device = UIDevice.current
        return DeviceReadings(
            modelIdentifier: modelIdentifier, iosVersion: device.systemVersion,
            availableMemory: os_proc_available_memory(), footprint: footprint(),
            thermalState: thermal(ProcessInfo.processInfo.thermalState), batteryLevel: Double(device.batteryLevel),
            charging: device.batteryState == .charging || device.batteryState == .full)
    }

    /// The free space for the downloads; 0 when the volume cannot be read, which refuses the start.
    static func freeSpace(_ url: URL) -> Int {
        let values = try? url.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        return Int(values?.volumeAvailableCapacityForImportantUsage ?? 0)
    }

    /// The hardware model, such as iPhone18,1.
    private static let modelIdentifier: String = {
        var info = utsname()
        uname(&info)
        return withUnsafeBytes(of: info.machine) { String(decoding: $0.prefix { $0 != 0 }, as: UTF8.self) }
    }()

    /// The task's port. Swift 6 refuses a reference to the C global mach_task_self_, so it is read through the
    /// loader (-2 is RTLD_DEFAULT).
    private static let task = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "mach_task_self_")!
        .load(as: mach_port_t.self)

    /// phys_footprint of TASK_VM_INFO, in bytes.
    private static func footprint() -> Int {
        var info = task_vm_info_data_t()
        var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<natural_t>.size)
        let result = withUnsafeMutablePointer(to: &info) {
            $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                task_info(task, task_flavor_t(TASK_VM_INFO), $0, &count)
            }
        }
        precondition(result == KERN_SUCCESS, "task_info TASK_VM_INFO: expected KERN_SUCCESS, saw \(result)")
        return Int(info.phys_footprint)
    }

    private static func thermal(_ state: ProcessInfo.ThermalState) -> ThermalState {
        switch state {
        case .nominal: .nominal
        case .fair: .fair
        case .serious: .serious
        case .critical: .critical
        // A state that a later system adds is read as the one that holds the calls.
        @unknown default: .critical
        }
    }
}

enum FileHash {
    static func sha256(_ data: Data) -> String { hex(SHA256.hash(data: data)) }

    /// Read in parts of 8 MiB, so that a 3 GB model file is never in memory whole.
    static func sha256(of url: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        var hasher = SHA256()
        var more = true
        while more {
            more = try autoreleasepool {
                guard let part = try handle.read(upToCount: 8 << 20), !part.isEmpty else { return false }
                hasher.update(data: part)
                return true
            }
        }
        return hex(hasher.finalize())
    }

    private static func hex(_ digest: SHA256.Digest) -> String { digest.map { String(format: "%02x", $0) }.joined() }
}
