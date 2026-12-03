// swift-tools-version: 6.0
import PackageDescription

// llama.cpp b12927 and the client that calls it. llama.xcframework is not committed: the iOS build
// (.github/workflows/ios-build.yml) merges the release's device slice, checked against the release
// digest, with a simulator slice it builds from the same commit by llama.cpp's own script.
let package = Package(
    name: "LocalModel",
    platforms: [.iOS("26.0")],
    products: [
        .library(name: "LocalModel", targets: ["LocalModel"]),
    ],
    targets: [
        .binaryTarget(name: "llama", path: "llama.xcframework"),
        .target(name: "LocalModel", dependencies: ["llama"]),
    ]
)
