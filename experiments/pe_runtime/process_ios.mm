#import <CommonCrypto/CommonDigest.h>
#import <UIKit/UIKit.h>
#import <mach/mach.h>
#import <pthread.h>

#include "runtime/runtime.h"

#include <mutex>
#include <string>

namespace {

NSString* digest(NSData* data) {
    if (!data || data.length > UINT32_MAX) return @"";
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, CC_LONG(data.length), hash);
    NSMutableString* text = [NSMutableString stringWithCapacity:2 * sizeof(hash)];
    for (unsigned char byte : hash) [text appendFormat:@"%02x", byte];
    return text;
}

NSNumber* footprint() {
    task_vm_info_data_t info{};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, reinterpret_cast<task_info_t>(&info), &count) != KERN_SUCCESS)
        return nil;
    return @(info.phys_footprint);
}

struct Output {
    std::mutex guard;
    std::string text;
};

// The one-shot runtime retains its process config until the app exits.
Output output;

void record(void*, const char* text, size_t size) {
    std::lock_guard lock(output.guard);
    output.text.append(text, size);
}

NSDictionary* runFixture(NSString* mode) {
    NSBundle* bundle = NSBundle.mainBundle;
    NSString* manifest = [bundle pathForResource:@"evaluation" ofType:@"json"];
    NSData* metadata = manifest ? [NSData dataWithContentsOfFile:manifest] : nil;
    NSDictionary* reference = metadata ? [NSJSONSerialization JSONObjectWithData:metadata options:0 error:nullptr] : nil;
    NSString* runtimePath = [bundle pathForResource:@"runtime-manifest" ofType:@"json"];
    NSData* runtimeData = runtimePath ? [NSData dataWithContentsOfFile:runtimePath] : nil;
    NSDictionary* runtime = runtimeData ? [NSJSONSerialization JSONObjectWithData:runtimeData options:0 error:nullptr] : nil;
    NSMutableDictionary* report = [@{
        @"schema_version": @1, @"mode": mode, @"status": @"failed",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSourceRevision"],
        @"x86recomp_revision": [bundle objectForInfoDictionaryKey:@"PocketX86recompRevision"],
        @"recovered_entry_count": [bundle objectForInfoDictionaryKey:@"PocketRecoveredEntryCount"],
        @"ios_version": NSProcessInfo.processInfo.operatingSystemVersionString,
        @"expected_sum": @94,
        @"jit_used": @NO, @"fallback_used": @NO,
    } mutableCopy];
    if (![runtime[@"schema_version"] isEqual:@1] || ![runtime[@"profile"] isEqual:@"x86_64-static-compact"] ||
        ![runtime[@"guest_arena_bytes"] isEqual:@(1ull << recomp::kArenaBits64)] ||
        ![runtime[@"filesystem"][@"host_install"] isEqual:@"bundle_resources"] ||
        ![runtime[@"modules"] isKindOfClass:NSArray.class] || ![runtime[@"exe"] isKindOfClass:NSDictionary.class] ||
        ![runtime[@"app_id"] length] || ![runtime[@"filesystem"][@"guest_install"] length]) {
        report[@"error"] = @"Invalid signed runtime manifest.";
        return report;
    }
    recomp::GameConfig config{};
    config.id = [runtime[@"app_id"] UTF8String];
    config.guest_dir = [runtime[@"filesystem"][@"guest_install"] UTF8String];
    NSMutableDictionary* identities = [NSMutableDictionary dictionary];
    NSMutableSet* bases = [NSMutableSet set];
    NSString* exe = nil;
    NSArray* images = [@[runtime[@"exe"]] arrayByAddingObjectsFromArray:runtime[@"modules"]];
    for (NSDictionary* image in images) {
        NSString* file = image[@"file"];
        const auto base = [image[@"guest_base"] unsignedLongLongValue];
        const BOOL isMain = image == runtime[@"exe"];
        if (!file.length || ![file isEqualToString:file.lastPathComponent] ||
            ![file.pathExtension isEqual:(isMain ? @"exe" : @"dll")] || !base || (base & 0xFFFF) ||
            base >= (1ull << recomp::kArenaBits64) || [bases containsObject:@(base)] || identities[file]) {
            report[@"error"] = @"Invalid signed runtime image mapping.";
            return report;
        }
        NSString* path = [bundle.resourcePath stringByAppendingPathComponent:file];
        NSString* sha = digest([NSData dataWithContentsOfFile:path]);
        if (!sha.length || ![sha isEqual:image[@"sha256"]] || ![sha isEqual:reference[@"images"][file][@"sha256"]]) {
            report[@"error"] = @"The fixture files do not match the Windows reference.";
            return report;
        }
        identities[file] = sha;
        [bases addObject:@(base)];
        if (isMain) {
            exe = path;
            config.exe_name = file.UTF8String;
            config.exe_base = base;
            report[@"exe_sha256"] = sha;
        } else config.lifted_dlls.push_back({file.UTF8String, base});
    }
    report[@"image_sha256"] = identities;
    report[@"dll_sha256"] = identities[@"fixture.dll"];

    NSProcessInfo* process = NSProcessInfo.processInfo;
    report[@"footprint_before_bytes"] = footprint();
    report[@"thermal_state_before"] = @(process.thermalState);
    NSTimeInterval start = process.systemUptime;
    config.static_startup = true;
    config.reject_initialization = [mode isEqualToString:@"reject-init"];
    config.reject_worker = [mode isEqualToString:@"reject-thread"];
    config.process_output = record;
    int status = -1;
    try {
        status = recomp::RunProcess(config, exe.fileSystemRepresentation,
                                    [exe stringByDeletingLastPathComponent].fileSystemRepresentation, "");
    } catch (const recomp::StaticProcessExit& exit) {
        status = int(exit.code);
    } catch (const std::exception& error) {
        report[@"error"] = [NSString stringWithUTF8String:error.what()];
    }
    recomp::StaticProcessLog("PL_RESULT %d\n", status);

    NSString* trace;
    {
        std::lock_guard lock(output.guard);
        trace = [[NSString alloc] initWithBytes:output.text.data() length:output.text.size()
                                      encoding:NSUTF8StringEncoding];
    }
    report[@"trace"] = trace ?: @"";
    report[@"exit_status"] = @(status);
    report[@"elapsed_ms"] = @((process.systemUptime - start) * 1000.0);
    report[@"thermal_state_after"] = @(process.thermalState);
    report[@"footprint_after_bytes"] = footprint();

    NSDictionary* result = nil;
    for (NSString* line in [trace componentsSeparatedByString:@"\n"]) {
        if ([line hasPrefix:@"{"]) {
            NSData* json = [line dataUsingEncoding:NSUTF8StringEncoding];
            result = [NSJSONSerialization JSONObjectWithData:json options:0 error:nullptr];
            break;
        }
    }
    report[@"guest_result"] = result;
    report[@"actual_sum"] = result[@"sum"];
    bool passed = status == 0 && result && [result isEqual:reference[@"windows_oracle"]] &&
                  [trace containsString:@"PL_ENTRY "] && [trace containsString:@"PL_THREAD enter "];
    if (config.reject_initialization)
        passed = status == 1114 && ![trace containsString:@"PL_ENTRY "];
    if (config.reject_worker)
        passed = status == 3 && [trace containsString:@"PL_THREAD rejected target "] &&
                 ![trace containsString:@"PL_THREAD enter "];
    if (passed && ![trace containsString:@"PL_ERROR "]) report[@"status"] = @"passed";
    return report;
}

}  // namespace

@interface PocketProcessScene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow* window;
@property(nonatomic, strong) UILabel* statusLabel;
@property(nonatomic, strong) NSArray<UIButton*>* runButtons;
@property(nonatomic, strong) UIButton* shareButton;
@property(nonatomic, strong) NSURL* reportURL;
- (void)finished:(NSDictionary*)report;
@end

struct ProbeRun {
    PocketProcessScene* __strong scene;
    NSString* __strong mode;
};

static void* runOnWorker(void* context) {
    @autoreleasepool {
        std::unique_ptr<ProbeRun> run(static_cast<ProbeRun*>(context));
        PocketProcessScene* scene = run->scene;
        NSDictionary* report = runFixture(run->mode);
        dispatch_async(dispatch_get_main_queue(), ^{ [scene finished:report]; });
    }
    return nullptr;
}

@implementation PocketProcessScene
- (void)scene:(UIScene*)scene willConnectToSession:(UISceneSession*)session options:(UISceneConnectionOptions*)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    UIViewController* controller = [UIViewController new];
    controller.view.backgroundColor = UIColor.systemBackgroundColor;
    UIStackView* panel = [UIStackView new];
    panel.axis = UILayoutConstraintAxisVertical;
    panel.spacing = 16;
    panel.translatesAutoresizingMaskIntoConstraints = NO;
    [controller.view addSubview:panel];
    UILayoutGuide* safe = controller.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [panel.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:24],
        [panel.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-24],
        [panel.topAnchor constraintEqualToAnchor:safe.topAnchor constant:24],
    ]];
    UILabel* title = [UILabel new];
    title.numberOfLines = 0;
    title.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    title.text = @"Full x86recomp Process Execution";
    [panel addArrangedSubview:title];
    self.statusLabel = [UILabel new];
    self.statusLabel.numberOfLines = 0;
    self.statusLabel.text = @"Choose one diagnostic per launch.";
    [panel addArrangedSubview:self.statusLabel];
    NSMutableArray<UIButton*>* buttons = [NSMutableArray new];
    for (NSString* label in @[@"Run once", @"Test initialization failure", @"Test thread failure"]) {
        UIButton* button = [UIButton buttonWithType:UIButtonTypeSystem];
        button.configuration = UIButtonConfiguration.filledButtonConfiguration;
        [button setTitle:label forState:UIControlStateNormal];
        button.tag = buttons.count;
        [button addTarget:self action:@selector(start:) forControlEvents:UIControlEventTouchUpInside];
        [buttons addObject:button];
        [panel addArrangedSubview:button];
    }
    self.runButtons = buttons;
    self.shareButton = [UIButton buttonWithType:UIButtonTypeSystem];
    [self.shareButton setTitle:@"Share report" forState:UIControlStateNormal];
    [self.shareButton addTarget:self action:@selector(shareReport) forControlEvents:UIControlEventTouchUpInside];
    self.shareButton.enabled = NO;
    [panel addArrangedSubview:self.shareButton];
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene*)scene];
    self.window.rootViewController = controller;
    [self.window makeKeyAndVisible];
}

- (void)start:(UIButton*)sender {
    for (UIButton* button in self.runButtons) button.enabled = NO;
    self.statusLabel.text = @"Running the Windows fixture…";
    NSString* mode = @[@"normal", @"reject-init", @"reject-thread"][sender.tag];
    auto run = std::make_unique<ProbeRun>(ProbeRun{self, mode});
    pthread_attr_t attributes;
    if (pthread_attr_init(&attributes) != 0) {
        self.statusLabel.text = @"Could not initialize the diagnostic worker.";
        return;
    }
    pthread_t thread;
    int error = pthread_attr_setstacksize(&attributes, 8u << 20);
    if (!error) error = pthread_attr_setdetachstate(&attributes, PTHREAD_CREATE_DETACHED);
    if (!error) {
        ProbeRun* context = run.release();
        error = pthread_create(&thread, &attributes, runOnWorker, context);
        if (error) run.reset(context);
    }
    pthread_attr_destroy(&attributes);
    if (error) self.statusLabel.text = @"Could not start the diagnostic worker.";
}

- (void)finished:(NSDictionary*)report {
    NSError* error = nil;
    NSData* data = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:&error];
    NSURL* url = [NSURL fileURLWithPath:[NSTemporaryDirectory()
        stringByAppendingPathComponent:@"pocket-full-x86recomp-process-report.json"]];
    if ([data writeToURL:url options:NSDataWritingAtomic error:&error]) {
        self.reportURL = url;
        self.shareButton.enabled = YES;
    }
    NSString* result = report[@"actual_sum"] ? [NSString stringWithFormat:@"\nSum %@", report[@"actual_sum"]] : @"";
    NSString* detail = report[@"error"] ?: error.localizedDescription ?: @"";
    self.statusLabel.text = [NSString stringWithFormat:@"%@%@\n%@", [report[@"status"] capitalizedString], result, detail];
}

- (void)shareReport {
    UIActivityViewController* sheet = [[UIActivityViewController alloc] initWithActivityItems:@[self.reportURL]
                                                                       applicationActivities:nil];
    sheet.popoverPresentationController.sourceView = self.shareButton;
    [self.window.rootViewController presentViewController:sheet animated:YES completion:nil];
}
@end

@interface PocketProcessApp : UIResponder <UIApplicationDelegate>
@end
@implementation PocketProcessApp
@end

int main(int argc, char** argv) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(PocketProcessApp.class));
    }
}
