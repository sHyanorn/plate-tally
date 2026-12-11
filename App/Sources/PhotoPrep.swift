import Core
import Estimation
import ImageIO
import PhotosUI
import SwiftUI
import UIKit

/// The photo that goes to the model, and a copy of those bytes for the screen.
struct Photo: Sendable {
    let jpeg: JPEGImage
    let thumbnail: UIImage
}

struct PhotoError: PlateError {
    let what: String
    let expected: String
    let saw: String
}

/// Where the picture of one analysis comes from. The capture cover opens with it, and the photo is prepared
/// behind the cover's spinner, so the shutter or the pick gets an answer at once.
enum PhotoSource: Sendable {
    case camera(UIImage)
    case library(PhotosPickerItem)

    /// Loads the library picture, which may come down from iCloud, then prepares the photo off the main actor.
    func photo() async -> Result<Photo, Problem> {
        switch self {
        case .camera(let image):
            return await Task.detached(priority: .userInitiated) {
                Result { () throws(Problem) in try PhotoPrep.photo(from: image) }
            }.value
        case .library(let item):
            let data: Data
            do {
                guard let loaded = try await item.loadTransferable(type: Data.self) else {
                    return .failure(PhotoPrep.unreadable)
                }
                data = loaded
            } catch {
                return .failure(
                    Problem(
                        PhotoError(
                            what: "the photo cannot be loaded", expected: "image data from the library",
                            saw: error.localizedDescription)))
            }
            return await Task.detached(priority: .userInitiated) {
                Result { () throws(Problem) in try PhotoPrep.photo(from: data) }
            }.value
        }
    }
}

/// Turns a camera or library picture into the JPEG of R2 and R3. Nothing here touches the screen, so it runs
/// off the main actor.
enum PhotoPrep {
    /// Not measured against the evaluation, which sent PNG.
    private static let quality: CGFloat = 0.8

    static let unreadable = Problem(
        PhotoError(what: "the photo cannot be read", expected: "image data the system can decode", saw: "no image"))

    /// Decodes the encoded picture at 1024 px on the long side at most, upright, instead of at its full size: a
    /// 12 MP photo would be about 48 MB of pixels. A smaller picture keeps its size (R2).
    static func photo(from data: Data) throws(Problem) -> Photo {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
            let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
            let width = properties[kCGImagePropertyPixelWidth] as? Int,
            let height = properties[kCGImagePropertyPixelHeight] as? Int
        else { throw unreadable }
        // The documentation does not say whether a larger maximum enlarges a picture, so it never exceeds the
        // picture's own long side.
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: min(max(width, height), JPEGImage.maxLongSide),
        ]
        guard let upright = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            throw unreadable
        }
        return try photo(from: UIImage(cgImage: upright, scale: 1, orientation: .up))
    }

    static func photo(from image: UIImage) throws(Problem) -> Photo {
        // The size is in points, so the screen scale of the picture turns it into pixels.
        let width = image.size.width * image.scale
        let height = image.size.height * image.scale
        let longSide = max(width, height)
        guard longSide >= 1 else {
            throw Problem(
                PhotoError(
                    what: "the photo has no pixels", expected: "an image of at least 1 px",
                    saw: "\(Int(width)) x \(Int(height)) px"))
        }
        // Multiply first, then divide, so the long side comes out as exactly 1024. A photo that is
        // small enough is not enlarged (R2).
        let target = min(longSide, CGFloat(JPEGImage.maxLongSide))
        let size = CGSize(
            width: max(1, (width * target / longSide).rounded(.down)),
            height: max(1, (height * target / longSide).rounded(.down)))

        // A scale of 1 makes one point one pixel. The default is the screen scale, which would triple the size.
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        format.opaque = true
        format.preferredRange = .standard
        // Drawing applies the orientation of the picture, so the pixels come out upright.
        let data = UIGraphicsImageRenderer(size: size, format: format).jpegData(withCompressionQuality: quality) { _ in
            image.draw(in: CGRect(origin: .zero, size: size))
        }
        // The check removes every segment that could hold a location, a time or a device (R3).
        let jpeg: JPEGImage
        do throws(JPEGError) {
            jpeg = try JPEGImage(encoded: data)
        } catch {
            throw Problem(error)
        }
        guard let thumbnail = UIImage(data: jpeg.bytes) else {
            throw Problem(
                PhotoError(
                    what: "the encoded photo cannot be shown", expected: "JPEG bytes that decode",
                    saw: "\(jpeg.bytes.count) bytes"))
        }
        return Photo(jpeg: jpeg, thumbnail: thumbnail)
    }
}
