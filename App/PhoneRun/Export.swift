import Foundation
import PhoneRun
import SwiftUI
import UIKit

enum Export {
    /// Writes the files as one folder named after the cell and has the system zip it, as Files does for a shared
    /// folder (eval/plate_eval/phone.py reads the folder that holds SHA256SUMS).
    static func zip(_ files: [String: Data]) throws -> URL {
        let base = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let folder = base.appendingPathComponent(Manifest.folder)
        for (path, data) in files {
            let url = folder.appendingPathComponent(path)
            try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try data.write(to: url)
        }
        let zip = base.appendingPathComponent("\(Manifest.folder).zip")
        var coordination: NSError?
        var copy: (any Error)?
        // The zip at `zipped` exists only until the block returns.
        NSFileCoordinator().coordinate(readingItemAt: folder, options: .forUploading, error: &coordination) { zipped in
            do {
                try FileManager.default.copyItem(at: zipped, to: zip)
            } catch {
                copy = error
            }
        }
        if let coordination { throw coordination }
        if let copy { throw copy }
        return zip
    }
}

/// The share sheet for the export's zip.
struct ShareSheet: UIViewControllerRepresentable {
    let url: URL

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [url], applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}
