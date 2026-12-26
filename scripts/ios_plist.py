import argparse
from pathlib import Path
import plistlib
import re


def build_info(bundle):
    return {
        "CFBundleIdentifier": bundle,
        "CFBundleName": "PocketLeague",
        "CFBundleExecutable": "PocketLeague",
        "CFBundlePackageType": "APPL",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleShortVersionString": "0.1.0",
        "CFBundleVersion": "1",
        "MinimumOSVersion": "17.0",
        "UIDeviceFamily": [1],
        "UIFileSharingEnabled": True,
        "LSSupportsOpeningDocumentsInPlace": True,
        "UILaunchScreen": {},
        "UIApplicationSceneManifest": {
            "UIApplicationSupportsMultipleScenes": False,
            "UISceneConfigurations": {
                "UIWindowSceneSessionRoleApplication": [{
                    "UISceneConfigurationName": "PocketLeague",
                    "UISceneDelegateClassName": "PocketSceneDelegate",
                }],
            },
        },
    }


def entitlements(bundle, profile):
    granted = profile["Entitlements"]
    prefix, allowed = granted["application-identifier"].split(".", 1)
    if allowed != bundle and not (allowed.endswith("*") and bundle.startswith(allowed[:-1])):
        raise ValueError("the provisioning profile does not cover the chosen bundle ID")
    return {
        "application-identifier": f"{prefix}.{bundle}",
        "com.apple.developer.team-identifier": granted["com.apple.developer.team-identifier"],
        "get-task-allow": granted.get("get-task-allow", False),
    }


def main():
    parser = argparse.ArgumentParser(description="Generate the PocketLeague bundle plist or signing entitlements.")
    parser.add_argument("output", type=Path)
    parser.add_argument("bundle")
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", args.bundle):
        parser.error("invalid bundle identifier")
    try:
        if args.profile:
            with args.profile.open("rb") as source:
                document = entitlements(args.bundle, plistlib.load(source))
        else:
            document = build_info(args.bundle)
        with args.output.open("wb") as target:
            plistlib.dump(document, target)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"Could not generate bundle metadata: {exc}\n")


if __name__ == "__main__":
    main()
