#import <CommonCrypto/CommonDigest.h>
#import <UIKit/UIKit.h>
#import <mach/mach.h>
#import <pthread.h>
#include <sys/sysctl.h>

#import "metal_surface.h"
#include "scene_dxmt.h"
#include "runtime/runtime.h"

#include <algorithm>
#include <memory>
#include <mutex>
#include <string>

namespace {

constexpr unsigned scene_width = 640, scene_height = 360;

NSString* digest(NSData* data) {
    if (!data || data.length > UINT32_MAX) return @"";
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, CC_LONG(data.length), hash);
    NSMutableString* text = [NSMutableString stringWithCapacity:2 * sizeof(hash)];
    for (unsigned char byte : hash) [text appendFormat:@"%02x", byte];
    return text;
}

NSString* model() {
    char name[64]{};
    size_t size = sizeof name;
    return sysctlbyname("hw.machine", name, &size, nullptr, 0) == 0 ? @(name) : @"unknown";
}

uint64_t footprint() {
    task_vm_info_data_t info{};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    return task_info(mach_task_self(), TASK_VM_INFO, reinterpret_cast<task_info_t>(&info), &count) == KERN_SUCCESS
        ? info.phys_footprint : 0;
}

struct Trace {
    std::mutex guard;
    std::string text;
};

void record(void* user, const char* text, size_t count) {
    auto& trace = *static_cast<Trace*>(user);
    std::lock_guard lock(trace.guard);
    trace.text.append(text, count);
}

NSDictionary* run(NSString* mode, PocketPresentationLayer* layer, recomp::SceneStats& stats) {
    NSBundle* bundle = NSBundle.mainBundle;
    NSString* path = [bundle pathForResource:@"reference" ofType:@"json"];
    NSData* metadata = path ? [NSData dataWithContentsOfFile:path] : nil;
    NSDictionary* reference = metadata ? [NSJSONSerialization JSONObjectWithData:metadata options:0 error:nullptr] : nil;
    NSDictionary* hashes = reference[@"sha256"];
    NSMutableDictionary* report = [@{
        @"schema_version": @1, @"mode": mode, @"status": @"failed",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSourceRevision"],
        @"x86recomp_revision": [bundle objectForInfoDictionaryKey:@"PocketX86recompRevision"],
        @"dxmt_revision": [bundle objectForInfoDictionaryKey:@"PocketDXMTRevision"],
        @"device_model": model(), @"ios_version": NSProcessInfo.processInfo.operatingSystemVersionString,
        @"metal_device": layer.device.name ?: @"unknown", @"backend": @"DXMT / Metal",
        @"width": @(scene_width), @"height": @(scene_height),
        @"jit_used": @NO, @"interpreter_used": @NO, @"fallback_used": @NO,
    } mutableCopy];
    if (hashes.count != 8 || !hashes[@"fixture.exe"] || !layer.device) {
        report[@"error"] = @"Missing Windows reference or Metal surface";
        return report;
    }
    for (NSString* name in hashes) {
        if (![name isEqualToString:name.lastPathComponent]) {
            report[@"error"] = @"Invalid reference asset name";
            return report;
        }
        NSString* resource = [bundle.resourcePath stringByAppendingPathComponent:name];
        if (![digest([NSData dataWithContentsOfFile:resource]) isEqual:hashes[name]]) {
            report[@"error"] = [@"Reference identity mismatch for " stringByAppendingString:name];
            return report;
        }
    }
    report[@"sha256"] = hashes;
    NSString* exe = [bundle.resourcePath stringByAppendingPathComponent:@"fixture.exe"];
    recomp::GameConfig config{};
    config.id = "pocketleague-scene";
    config.guest_dir = "C:\\PocketFixture";
    config.exe_name = "fixture.exe";
    config.exe_base = recomp::kPocketExeBase;
    config.static_startup = true;
    // The pinned runtime retains the config until app exit. Keep its sink valid.
    static Trace output;
    config.process_output = record;
    config.output_context = &output;
    const NSTimeInterval started = NSProcessInfo.processInfo.systemUptime;
    recomp::PrepareSceneSurface((__bridge void*)layer, (__bridge void*)layer.device, stats);
    int status = -1;
    try {
        status = recomp::RunProcess(config, exe.fileSystemRepresentation, bundle.resourcePath.fileSystemRepresentation,
                                    [mode isEqualToString:@"smoke"] ? "--smoke" : "--iphone-reference");
    } catch (const recomp::StaticProcessExit& exit) {
        status = int(exit.code);
    } catch (const std::exception& error) {
        report[@"error"] = [NSString stringWithUTF8String:error.what()];
    }
    recomp::FinishSceneSurface();
    NSString* trace;
    {
        std::lock_guard lock(output.guard);
        trace = [[NSString alloc] initWithBytes:output.text.data() length:output.text.size()
                                      encoding:NSUTF8StringEncoding];
    }
    report[@"trace"] = trace ?: @"";
    report[@"elapsed_ms"] = @((NSProcessInfo.processInfo.systemUptime - started) * 1000);
    report[@"exit_status"] = @(status);
    report[@"window_bound"] = @(stats.bound.load());
    report[@"device_created"] = @(stats.device_created.load());
    report[@"swap_chain_created"] = @(stats.device_created.load());
    report[@"created_shaders"] = @(stats.shaders.load());
    report[@"created_resources"] = @(stats.resources.load());
    report[@"draws"] = @(stats.draws.load());
    report[@"accepted_presents"] = @(stats.presents.load());
    report[@"last_hresult"] = [NSString stringWithFormat:@"%08x", stats.last_hresult.load()];
    report[@"metal_allocation_bytes"] = @(stats.metal_bytes.load());
    report[@"released_interfaces"] = @(stats.released.load());
    report[@"forced_interface_releases"] = @(stats.forced_releases.load());
    NSDictionary* result = nil;
    NSString* gate = @"guest_entry";
    NSMutableArray* runtimeErrors = [NSMutableArray array];
    for (NSString* line in [trace componentsSeparatedByString:@"\n"]) {
        if ([line hasPrefix:@"PL_ENTRY "]) report[@"guest_entry_executed"] = @YES;
        if ([line hasPrefix:@"PL_WINDOW created "]) report[@"guest_hwnd"] = [line componentsSeparatedByString:@" "].lastObject;
        if ([line hasPrefix:@"PL_GFX HRESULT "] || [line hasPrefix:@"PL_ERROR "] || [line containsString:@"failed (0x"])
            [runtimeErrors addObject:line];
        if ([line hasPrefix:@"{"] && !result) {
            result = [NSJSONSerialization JSONObjectWithData:[line dataUsingEncoding:NSUTF8StringEncoding]
                                                     options:0 error:nullptr];
        }
    }
    if (report[@"guest_entry_executed"]) gate = @"window_device_swap_chain";
    if (stats.device_created) gate = @"render_target_and_clear";
    if (stats.clears) gate = @"shaders_and_indexed_draw";
    if (stats.draws) gate = @"present_and_display";
    report[@"runtime_errors"] = runtimeErrors;
    if (runtimeErrors.count && !report[@"error"]) report[@"error"] = runtimeErrors.firstObject;
    report[@"first_failing_gate"] = gate;
    report[@"shader_creation_ms"] = @(stats.shader_us.load() * 0.001);
    if (stats.first_present_us) report[@"first_accepted_present_ms"] = @(stats.first_present_us.load() * 0.001);
    if (result) report[@"guest_result"] = result;
    if (stats.stop.load()) report[@"status"] = @"stopped";
    else if (status == 0 && result && stats.bound && stats.device_created && stats.shaders == 2 &&
             stats.draws && stats.presents && stats.forced_releases == 0 &&
             ![trace containsString:@"PL_ERROR "]) report[@"status"] = @"guest_completed";
    return report;
}

} // namespace

@interface PocketSceneCanvas : UIView
@end
@implementation PocketSceneCanvas
+ (Class)layerClass { return PocketPresentationLayer.class; }
@end

@interface PocketGraphicalScene : UIResponder <UIWindowSceneDelegate> {
    recomp::SceneStats _stats;
    uint64_t _peak;
    unsigned _displayed;
    NSTimeInterval _started;
    NSTimeInterval _firstDisplay;
}
@property(nonatomic, strong) UIWindow* window;
@property(nonatomic, strong) PocketPresentationLayer* surface;
@property(nonatomic, strong) UILabel* statusLabel;
@property(nonatomic, strong) UIButton* runReference;
@property(nonatomic, strong) UIButton* runSmoke;
@property(nonatomic, strong) UIButton* stop;
@property(nonatomic, strong) UIButton* reportButton;
@property(nonatomic, strong) NSTimer* timer;
@property(nonatomic, strong) NSDictionary* result;
@property(nonatomic, copy) NSString* runID;
- (void)runMode:(NSString*)mode;
@end

struct Work {
    PocketGraphicalScene* __strong owner;
    NSString* __strong mode;
};

static void* worker(void* raw) {
    @autoreleasepool {
        std::unique_ptr<Work> work(static_cast<Work*>(raw));
        [work->owner runMode:work->mode];
    }
    return nullptr;
}

@implementation PocketGraphicalScene
- (UIButton*)button:(NSString*)title action:(SEL)action {
    UIButton* button = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration* configuration = UIButtonConfiguration.filledButtonConfiguration;
    configuration.title = title;
    button.configuration = configuration;
    [button addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
    return button;
}

- (void)scene:(UIScene*)scene willConnectToSession:(UISceneSession*)session options:(UISceneConnectionOptions*)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    UIViewController* controller = [UIViewController new];
    controller.view.backgroundColor = UIColor.systemBackgroundColor;
    PocketSceneCanvas* canvas = [PocketSceneCanvas new];
    [canvas.heightAnchor constraintEqualToAnchor:canvas.widthAnchor multiplier:9.0 / 16.0].active = YES;
    PocketPresentationLayer* layer = (PocketPresentationLayer*)canvas.layer;
    layer.device = MTLCreateSystemDefaultDevice();
    layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
    layer.framebufferOnly = NO;
    layer.drawableSize = CGSizeMake(scene_width, scene_height);
    self.surface = layer;
    __weak PocketGraphicalScene* weakSelf = self;
    layer.presented = ^(CFTimeInterval time) {
        PocketGraphicalScene* owner = weakSelf;
        if (!owner || time <= 0) return;
        if (!owner->_displayed++) owner->_firstDisplay = NSProcessInfo.processInfo.systemUptime - owner->_started;
        [owner refresh];
    };

    self.statusLabel = [UILabel new];
    self.statusLabel.numberOfLines = 0;
    self.statusLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    self.statusLabel.text = @"Choose one diagnostic per launch.";
    self.runReference = [self button:@"Run 12-frame reference" action:@selector(startReference)];
    self.runSmoke = [self button:@"Run 10-second scene" action:@selector(startSmoke)];
    self.stop = [self button:@"Stop" action:@selector(stopRun)];
    self.reportButton = [self button:@"Share report" action:@selector(shareReport)];
    self.stop.enabled = self.reportButton.enabled = NO;
    UIStackView* panel = [[UIStackView alloc] initWithArrangedSubviews:@[
        canvas, self.statusLabel, self.runReference, self.runSmoke, self.stop, self.reportButton
    ]];
    panel.axis = UILayoutConstraintAxisVertical;
    panel.spacing = 12;
    panel.translatesAutoresizingMaskIntoConstraints = NO;
    [controller.view addSubview:panel];
    UILayoutGuide* guide = controller.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [panel.leadingAnchor constraintEqualToAnchor:guide.leadingAnchor constant:20],
        [panel.trailingAnchor constraintEqualToAnchor:guide.trailingAnchor constant:-20],
        [panel.topAnchor constraintEqualToAnchor:guide.topAnchor constant:12],
    ]];
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene*)scene];
    self.window.rootViewController = controller;
    [self.window makeKeyAndVisible];
}

- (void)startReference { [self start:@"reference"]; }
- (void)startSmoke { [self start:@"smoke"]; }
- (void)stopRun { _stats.stop = true; [self refresh]; }
- (void)sceneWillResignActive:(UIScene*)scene { if (self.stop.enabled) [self stopRun]; }

- (void)start:(NSString*)mode {
    self.runReference.enabled = self.runSmoke.enabled = NO;
    self.stop.enabled = YES;
    self.runID = [[NSUUID.UUID.UUIDString substringToIndex:8] uppercaseString];
    _started = NSProcessInfo.processInfo.systemUptime;
    [self refresh];
    __weak PocketGraphicalScene* weakSelf = self;
    self.timer = [NSTimer scheduledTimerWithTimeInterval:0.1 repeats:YES block:^(NSTimer* unused) {
        [weakSelf refresh];
    }];
    pthread_attr_t attributes;
    if (pthread_attr_init(&attributes) != 0) {
        [self finished:@{@"status": @"failed", @"error": @"Could not initialize the guest worker"}];
        return;
    }
    int error = pthread_attr_setstacksize(&attributes, 8u << 20);
    if (!error) error = pthread_attr_setdetachstate(&attributes, PTHREAD_CREATE_DETACHED);
    if (!error) {
        pthread_t thread;
        Work* work = new Work{self, mode};
        error = pthread_create(&thread, &attributes, worker, work);
        if (error) delete work;
    }
    pthread_attr_destroy(&attributes);
    if (error) [self finished:@{@"status": @"failed", @"error": @"Could not launch the guest worker"}];
}

- (void)runMode:(NSString*)mode {
    NSDictionary* result = run(mode, self.surface, _stats);
    dispatch_async(dispatch_get_main_queue(), ^{ [self finished:result]; });
}

- (void)finished:(NSDictionary*)result {
    self.result = result;
    self.stop.enabled = NO;
    self.reportButton.enabled = result[@"schema_version"] != nil;
    [self.timer invalidate];
    self.timer = nil;
    [self refresh];
}

- (void)refresh {
    _peak = std::max(_peak, footprint());
    if (self.stop.enabled && NSProcessInfo.processInfo.thermalState >= NSProcessInfoThermalStateSerious)
        _stats.stop = true;
    NSString* stage = self.result[@"error"] ?: self.result[@"status"];
    if (!stage) stage = _stats.stop ? @"Stopping" : _stats.device_created ? @"Rendering" :
                       _stats.bound ? @"Creating DXMT device" : @"Starting Windows process";
    self.statusLabel.text = [NSString stringWithFormat:@"%@\n%u draws / %u presents / %u displayed\nRun %@",
                             stage, _stats.draws.load(), _stats.presents.load(), _displayed, self.runID];
}

- (void)shareReport {
    NSMutableDictionary* report = [self.result mutableCopy];
    report[@"displayed_frames"] = @(_displayed);
    report[@"run_id"] = self.runID;
    if (_displayed && [report[@"first_failing_gate"] isEqual:@"present_and_display"])
        report[@"first_failing_gate"] = [report[@"status"] isEqual:@"guest_completed"] ? NSNull.null : @"reference_completion";
    report[@"first_display_callback_ms"] = _displayed ? @(_firstDisplay * 1000) : NSNull.null;
    report[@"peak_sampled_footprint_bytes"] = _peak ? @(_peak) : NSNull.null;
    NSURL* url = [NSURL fileURLWithPath:[NSTemporaryDirectory()
        stringByAppendingPathComponent:@"pocket-full-graphical-pe-first-frame-report.json"]];
    NSData* data = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:nullptr];
    if (![data writeToURL:url options:NSDataWritingAtomic error:nullptr]) {
        self.statusLabel.text = @"Could not write the graphical report";
        return;
    }
    UIActivityViewController* sheet = [[UIActivityViewController alloc] initWithActivityItems:@[url]
                                                                       applicationActivities:nil];
    sheet.popoverPresentationController.sourceView = self.reportButton;
    [self.window.rootViewController presentViewController:sheet animated:YES completion:nil];
}
@end

@interface PocketGraphicalApp : UIResponder <UIApplicationDelegate>
@end
@implementation PocketGraphicalApp
@end

int main(int argc, char** argv) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(PocketGraphicalApp.class));
    }
}
