# iPhone 13 compatibility

| Target | Current evidence |
| --- | --- |
| Standard iPhone 13 | A15 Bionic with four GPU cores. The project input specifies 4 GB of shared physical memory. [Apple technical specifications](https://support.apple.com/en-us/111872) |
| iOS 27.3 | Target supplied in the project brief. Diagnostic binary deployment floor is iOS 17. The launcher uses UIKit scenes as required when building with the iOS 27 SDK. [Apple UIKit scene migration](https://developer.apple.com/documentation/uikit/transitioning-to-the-uikit-scene-based-life-cycle) |
| Metal capability | Apple lists A15 in GPU family Apple8. The app probes Apple8, compiles a minimal shader and verifies two offscreen pixels. Wider format and feature support needs device tests. [Metal feature tables](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf) |
| Data Frog X3 | Controller and reported Game Controller profile are unverified. Pair the controller normally and log presence, profile, analog trigger range, stick axes, button mapping and reconnect behavior on device. [Apple Game Controller](https://developer.apple.com/documentation/gamecontroller) |
| Memory | The diagnostic reports available process memory as an advisory sample. Collect actual footprint and Metal allocation data under load and record OS memory pressure or termination events. [Apple memory guidance](https://developer.apple.com/documentation/os/os_proc_available_memory) |

Run the signed app on the standard iPhone 13 and record the iOS version, build revision, GPU family, AOT result, Metal readback, timing availability, process memory sample and thermal state. The Metal diagnostic measures a single offscreen draw and blit. A later trace should exercise DXMT's actual D3D11 workload.

1. Select Xcode with an iOS SDK compatible with iOS 27.3. Set the local signing variables from a profile covering the phone. Run `bash scripts/build_ios.sh ipa` and retain the printed validation sizes.
2. Pair and unlock the iPhone. Check the model and iOS version with `xcrun devicectl device info details --device "<device-id>"`. Install the signed app extracted from the IPA with the command in the README.
3. Launch with `xcrun devicectl device process launch --device "<device-id>" "<bundle-id>"`. Record the screen and confirm the AOT and Metal messages.
4. Copy `Documents/pocket-diagnostic.json` from the app data container with the command in the README. Keep any screenshot and device logs locally.
5. Capture a repeated draw workload with Instruments Game Performance and Metal System Trace. Record CPU/GPU time, process footprint, Metal allocations and thermal state. The current one-draw control cannot establish sustained frame rate.

The deterministic Metal control expects corner RGBA `00 00 ff ff` and center RGBA `00 ff 00 ff`. Its status is separate from the Windows D3D11 WARP reference. No current iOS probe invokes DXMT.

Epic documents supported PC offline play. Use the supported storefront launch options when testing the authorized Windows installation. If an essential protected service is required in that build, report the launch failure and the component that requires it. [Epic offline support](https://www.epicgames.com/help/c-37599050/c-32343914/a14361900)
