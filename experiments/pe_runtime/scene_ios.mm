#import <CommonCrypto/CommonDigest.h>
#import <UIKit/UIKit.h>
#import <mach/mach.h>
#import <pthread.h>
#import <os/proc.h>
#include <sys/sysctl.h>

#import "metal_surface.h"
#include "scene_dxmt.h"
#import "scene_ios_peripherals.h"
#include "runtime/runtime.h"

#include <algorithm>
#include <memory>
#include <mutex>
#include <string>
#include <cmath>
#include <numeric>
#include <vector>

namespace {

constexpr unsigned scene_width = 640, scene_height = 360;

struct RenderOptions { unsigned width = scene_width, seconds = 10, fps = 60, repetitions = 10; bool intervals = true; };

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

NSDictionary* run(NSString* mode, RenderOptions options, PocketPresentationLayer* layer,
                  recomp::SceneStats& stats, PocketScenePeripherals* peripherals) {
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
        @"width": @(options.width), @"height": @(options.width * 9 / 16),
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
    report[@"stream_sha256"] = reference[@"stream_sha256"];
    NSString* exe = [bundle.resourcePath stringByAppendingPathComponent:@"fixture.exe"];
    recomp::GameConfig config{};
    config.id = "pocketleague-scene";
    config.guest_dir = "C:\\PocketFixture";
    config.exe_name = "fixture.exe";
    config.exe_base = recomp::kPocketExeBase;
    config.static_startup = true;
    config.restartable = true;
    // Keep the sink valid if quiescence fails. Reclaim successful runs before reusing it.
    static Trace output;
    {
        std::lock_guard lock(output.guard);
        output.text.clear();
    }
    config.process_output = record;
    config.output_context = &output;
    std::string arguments;
    if ([mode isEqualToString:@"reference"]) arguments = "--iphone-reference";
    else if ([mode isEqualToString:@"smoke"]) arguments = "--smoke";
    else if ([mode isEqualToString:@"benchmark"]) {
        arguments = "--benchmark " + std::to_string(options.seconds) + " " + std::to_string(options.width) + " " + std::to_string(options.fps);
        report[@"requested_seconds"] = @(options.seconds);
        report[@"target_fps"] = @(options.fps);
    } else arguments = "--interactive";
    stats.cooperative_stop = ![mode isEqualToString:@"reference"] && ![mode isEqualToString:@"smoke"];
    const NSTimeInterval started = NSProcessInfo.processInfo.systemUptime;
    const recomp::SceneAudioHost audio = peripherals ? [peripherals guestAudio] : recomp::SceneAudioHost{};
    recomp::ScenePreparePeripherals(audio);
    recomp::PrepareSceneSurface((__bridge void*)layer, (__bridge void*)layer.device, stats);
    int status = -1;
    try {
        status = recomp::RunProcess(config, exe.fileSystemRepresentation, bundle.resourcePath.fileSystemRepresentation, arguments);
    } catch (const recomp::StaticProcessExit& exit) {
        status = int(exit.code);
    } catch (const std::exception& error) {
        report[@"error"] = [NSString stringWithUTF8String:error.what()];
    }
    const bool quiescent = recomp::WaitForProcessWorkers(2000);
    recomp::ProcessCleanup cleanup;
    if (quiescent) {
        recomp::FinishSceneSurface();
        recomp::SceneFinishPeripherals();
        recomp::ResetSceneWindow();
        cleanup = recomp::ReclaimProcess();
    }
    if (!cleanup.released) report[@"error"] = @"Guest process could not be reclaimed";
    report[@"cleanup"] = @{
        @"workers_quiescent": @(quiescent), @"arena_released": @(cleanup.released),
        @"guest_reserved_bytes": @(cleanup.reserved_bytes), @"guest_guard_bytes": @(cleanup.guard_bytes),
        @"guest_committed_at_shutdown_bytes": @(cleanup.committed_bytes),
        @"retired_thread_records": @(cleanup.retired_threads), @"released_modules": @(cleanup.retired_modules),
        @"released_handles": @(cleanup.handles), @"closed_win32_files": @(cleanup.files),
        @"closed_crt_streams": @(cleanup.streams), @"cleared_dispatch_slots": @(cleanup.thunks)
    };
    const auto input = recomp::SceneInputSnapshot();
    const auto sound = recomp::SceneAudioSnapshot();
    report[@"input"] = @{
        @"polls": @(input.polls), @"changed_packets": @(input.changed_packets), @"native_events": @(input.native_events),
        @"connections": @(input.connects), @"disconnects": @(input.disconnects), @"reconnections": @(input.reconnects),
        @"skipped_packets": @(input.skipped_packets), @"max_poll_gap_us": @(input.max_poll_gap_us),
        @"max_native_to_poll_us": @(input.max_native_to_poll_us), @"max_poll_to_present_us": @(input.max_poll_to_present_us),
        @"native_pressed": @(input.native_pressed), @"native_released": @(input.native_released),
        @"guest_pressed": @(input.pressed), @"guest_released": @(input.released), @"observed_axes": @(input.axes),
        @"observed_triggers": @(input.triggers)
    };
    report[@"audio"] = @{
        @"opened": @(sound.opened), @"submitted": @(sound.submitted), @"started": @(sound.started),
        @"completed": @(sound.completed), @"interrupted": @(sound.interrupted), @"errors": @(sound.errors),
        @"peak_queue": @(sound.peak_queue), @"max_enqueue_us": @(sound.max_enqueue_us),
        @"max_submit_to_start_us": @(sound.max_submit_to_start_us), @"underruns": NSNull.null
    };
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
    report[@"peak_sampled_metal_bytes"] = @(stats.peak_metal_bytes.load());
    report[@"released_interfaces"] = @(stats.released.load());
    report[@"forced_interface_releases"] = @(stats.forced_releases.load());
    NSDictionary* result = nil;
    NSString* gate = @"guest_entry";
    NSMutableArray* runtimeErrors = [NSMutableArray array];
    NSMutableOrderedSet* diagnostics = [NSMutableOrderedSet orderedSet];
    for (NSString* line in [trace componentsSeparatedByString:@"\n"]) {
        if ([line hasPrefix:@"PL_ENTRY "]) report[@"guest_entry_executed"] = @YES;
        if ([line hasPrefix:@"PL_WINDOW created "]) report[@"guest_hwnd"] = [line componentsSeparatedByString:@" "].lastObject;
        if ([line hasPrefix:@"PL_STREAM "]) {
            NSArray<NSString*>* values = [line componentsSeparatedByString:@" "];
            if (values.count == 7) report[@"streaming"] = @{
                @"reads": @(values[1].longLongValue), @"random_reads": @(values[2].longLongValue),
                @"bytes": @(values[3].longLongValue), @"read_time_us": @(values[4].longLongValue),
                @"max_read_us": @(values[5].longLongValue), @"large_offset_checked": @(values[6].intValue == 1),
                @"chunk_bytes": @65536
            };
        }
        if ([line hasPrefix:@"PL_GFX HRESULT "] || [line hasPrefix:@"PL_ERROR "] || [line containsString:@"failed (0x"])
            [runtimeErrors addObject:line];
        if ([line hasPrefix:@"PL_DIAG "]) {
            NSData* encoded = [[line substringFromIndex:8] dataUsingEncoding:NSUTF8StringEncoding];
            id event = [NSJSONSerialization JSONObjectWithData:encoded options:0 error:nullptr];
            if ([event isKindOfClass:NSDictionary.class] && diagnostics.count < 64) [diagnostics addObject:event];
        }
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
    report[@"runtime_diagnostics"] = diagnostics.array;
    if (runtimeErrors.count && !report[@"error"]) report[@"error"] = runtimeErrors.firstObject;
    report[@"first_failing_gate"] = gate;
    report[@"shader_creation_ms"] = @(stats.shader_us.load() * 0.001);
    if (stats.first_present_us) report[@"first_accepted_present_ms"] = @(stats.first_present_us.load() * 0.001);
    if (result) report[@"guest_result"] = result;
    if (cleanup.released && status == 0 && result && stats.bound && stats.device_created && stats.shaders == 2 &&
             stats.draws && stats.presents && stats.forced_releases == 0 &&
             ![trace containsString:@"PL_ERROR "]) report[@"status"] = @"guest_completed";
    else if (stats.stop.load()) report[@"status"] = @"stopped";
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
    unsigned _drawables, _zeroCallbacks;
    NSTimeInterval _started;
    NSTimeInterval _firstDisplay;
    CFTimeInterval _lastPresentation;
    std::vector<double> _intervals;
    RenderOptions _options;
    NSProcessInfoThermalState _lastThermal;
    bool _collectIntervals;
}
@property(nonatomic, strong) UIWindow* window;
@property(nonatomic, strong) PocketPresentationLayer* surface;
@property(nonatomic, strong) UILabel* statusLabel;
@property(nonatomic, strong) UIButton* runReference;
@property(nonatomic, strong) UIButton* runSmoke;
@property(nonatomic, strong) UIButton* runInteractive;
@property(nonatomic, strong) UIButton* runBenchmark;
@property(nonatomic, strong) UIButton* runLifecycle;
@property(nonatomic, strong) UIButton* runStress;
@property(nonatomic, strong) UIButton* settings;
@property(nonatomic, strong) UIButton* stop;
@property(nonatomic, strong) UIButton* reportButton;
@property(nonatomic, strong) NSTimer* timer;
@property(nonatomic, strong) NSDictionary* result;
@property(nonatomic, copy) NSString* runID;
@property(nonatomic, strong) PocketScenePeripherals* peripherals;
@property(nonatomic, copy) NSString* stopReason;
@property(nonatomic, strong) NSMutableArray<NSDictionary*>* lifecycleEvents;
@property(nonatomic, strong) NSDictionary* previousLifecycle;
- (void)runMode:(NSString*)mode options:(RenderOptions)options;
@end

struct Work {
    PocketGraphicalScene* __strong owner;
    NSString* __strong mode;
    RenderOptions options;
};

static void* worker(void* raw) {
    @autoreleasepool {
        std::unique_ptr<Work> work(static_cast<Work*>(raw));
        [work->owner runMode:work->mode options:work->options];
    }
    return nullptr;
}

@implementation PocketGraphicalScene
- (UIButton*)button:(NSString*)title action:(SEL)action {
    UIButton* button = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration* configuration = UIButtonConfiguration.filledButtonConfiguration;
    configuration.title = title;
    button.configuration = configuration;
    if (action) [button addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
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
    self.statusLabel = [UILabel new];
    self.statusLabel.numberOfLines = 0;
    self.statusLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    self.statusLabel.text = @"Choose a diagnostic.";
    self.runReference = [self button:@"Run 12-frame reference" action:@selector(startReference)];
    self.runSmoke = [self button:@"Run 10-second scene" action:@selector(startSmoke)];
    self.runInteractive = [self button:@"Interactive · controller + audio" action:@selector(startInteractive)];
    self.runBenchmark = [self button:@"Run performance benchmark" action:@selector(startBenchmark)];
    self.runLifecycle = [self button:@"Run lifecycle recovery" action:@selector(startLifecycle)];
    self.runStress = [self button:@"Run restart stress test" action:@selector(startStress)];
    self.settings = [self button:@"Benchmark and stress settings" action:nullptr];
    self.settings.showsMenuAsPrimaryAction = YES;
    [self updateSettings];
    self.stop = [self button:@"Stop" action:@selector(stopRun)];
    self.reportButton = [self button:@"Share report" action:@selector(shareReport)];
    self.stop.enabled = self.reportButton.enabled = NO;
    UIStackView* panel = [[UIStackView alloc] initWithArrangedSubviews:@[
        canvas, self.statusLabel, self.runReference, self.runSmoke, self.runInteractive, self.runLifecycle,
        self.settings, self.runBenchmark, self.runStress, self.stop, self.reportButton
    ]];
    panel.axis = UILayoutConstraintAxisVertical;
    panel.spacing = 8;
    panel.translatesAutoresizingMaskIntoConstraints = NO;
    UIScrollView* scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    [controller.view addSubview:scroll];
    [scroll addSubview:panel];
    UILayoutGuide* guide = controller.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [scroll.leadingAnchor constraintEqualToAnchor:guide.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:guide.trailingAnchor],
        [scroll.topAnchor constraintEqualToAnchor:guide.topAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:guide.bottomAnchor],
        [panel.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor constant:20],
        [panel.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor constant:-20],
        [panel.topAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.topAnchor constant:12],
        [panel.bottomAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.bottomAnchor constant:-12],
        [panel.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor constant:-40],
    ]];
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene*)scene];
    self.window.rootViewController = controller;
    [self.window makeKeyAndVisible];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(memoryWarning:)
        name:UIApplicationDidReceiveMemoryWarningNotification object:nil];
}

- (void)startReference { [self start:@"reference"]; }
- (void)startSmoke { [self start:@"smoke"]; }
- (void)startInteractive { [self start:@"interactive"]; }
- (void)startBenchmark { [self start:@"benchmark"]; }
- (void)startLifecycle { [self start:@"lifecycle"]; }
- (void)startStress { [self start:@"stress"]; }
- (void)stopRun { [self requestStop:@"user"]; }
- (void)memoryWarning:(NSNotification*)notice { [self requestStop:@"memory_warning"]; }
- (void)recordLifecycle:(NSString*)event {
    if (self.lifecycleEvents.count < 64) [self.lifecycleEvents addObject:@{
        @"event": event, @"ms": @((NSProcessInfo.processInfo.systemUptime - _started) * 1000)
    }];
}
- (void)requestStop:(NSString*)reason {
    if (!self.stop.enabled || _stats.stop.exchange(true)) return;
    self.stopReason = reason;
    [self refresh];
}
- (void)sceneWillResignActive:(UIScene*)scene { [self recordLifecycle:@"resign_active"]; [self requestStop:@"inactive"]; }
- (void)sceneDidEnterBackground:(UIScene*)scene { [self recordLifecycle:@"background"]; [self.peripherals end]; }
- (void)sceneWillEnterForeground:(UIScene*)scene { [self recordLifecycle:@"foreground"]; }
- (void)sceneDidBecomeActive:(UIScene*)scene { [self recordLifecycle:@"active"]; }

- (void)updateSettings {
    __weak PocketGraphicalScene* weakSelf = self;
    NSMutableArray* groups = [NSMutableArray new];
    for (unsigned group = 0; group != 5; ++group) {
        NSMutableArray* items = [NSMutableArray new];
        NSArray<NSNumber*>* choices = @[@[@640, @960, @1280, @1920], @[@10, @60, @300, @1200], @[@30, @60, @0], @[@10, @100], @[@1, @0]][group];
        const unsigned selected = group == 0 ? _options.width : group == 1 ? _options.seconds : group == 2 ? _options.fps :
            group == 3 ? _options.repetitions : unsigned(_options.intervals);
        for (NSNumber* item in choices) {
            const unsigned value = item.unsignedIntValue;
            NSString* title = group == 0 ? [NSString stringWithFormat:@"%u × %u", value, value * 9 / 16] :
                group == 1 ? [NSString stringWithFormat:@"%u s", value] : group == 3 ? [NSString stringWithFormat:@"%u runs", value] :
                group == 4 ? (value ? @"Enabled" : @"Disabled") : value ? [NSString stringWithFormat:@"%u FPS", value] : @"Uncapped";
            UIAction* action = [UIAction actionWithTitle:title image:nil identifier:nil handler:^(UIAction* unused) {
                PocketGraphicalScene* owner = weakSelf;
                if (!owner) return;
                if (group == 0) owner->_options.width = value;
                else if (group == 1) owner->_options.seconds = value;
                else if (group == 2) owner->_options.fps = value;
                else if (group == 3) owner->_options.repetitions = value;
                else owner->_options.intervals = value != 0;
                [owner updateSettings];
            }];
            action.state = value == selected ? UIMenuElementStateOn : UIMenuElementStateOff;
            [items addObject:action];
        }
        [groups addObject:[UIMenu menuWithTitle:@[@"Resolution", @"Duration", @"Frame target", @"Stress repetitions", @"Display interval sampling"][group] children:items]];
    }
    self.settings.menu = [UIMenu menuWithTitle:@"Benchmark settings" children:groups];
}

- (void)start:(NSString*)mode {
    self.runReference.enabled = self.runSmoke.enabled = self.runInteractive.enabled = self.runBenchmark.enabled =
        self.runLifecycle.enabled = self.runStress.enabled = self.settings.enabled = NO;
    self.previousLifecycle = [self.result[@"mode"] isEqual:@"lifecycle"] ? @{
        @"run_id": self.runID, @"events": [self.lifecycleEvents copy],
        @"stop_reason": self.stopReason ?: @"completed", @"cleanup": self.result[@"cleanup"] ?: NSNull.null
    } : nil;
    self.result = nil;
    self.stopReason = nil;
    self.reportButton.enabled = NO;
    _stats.stop = false;
    _stats.reset_counters();
    _displayed = 0;
    _drawables = _zeroCallbacks = 0;
    _lastPresentation = _firstDisplay = 0;
    _intervals.clear();
    _peak = 0;
    self.stop.enabled = YES;
    self.runID = [[NSUUID.UUID.UUIDString substringToIndex:8] uppercaseString];
    _started = NSProcessInfo.processInfo.systemUptime;
    _lastThermal = NSProcessInfo.processInfo.thermalState;
    self.lifecycleEvents = [NSMutableArray new];
    [self recordLifecycle:@"start"];
    RenderOptions options = [mode isEqualToString:@"benchmark"] ? _options : RenderOptions{};
    options.repetitions = _options.repetitions;
    _collectIntervals = options.intervals && ![mode isEqualToString:@"stress"];
    self.surface.drawableSize = CGSizeMake(options.width, options.width * 9 / 16);
    if ([mode isEqualToString:@"interactive"] || [mode isEqualToString:@"lifecycle"]) {
        self.peripherals = [PocketScenePeripherals new];
        [self.peripherals begin];
    }
    __weak PocketGraphicalScene* weakSelf = self;
    NSString* runID = self.runID;
    self.surface.acquired = ^{
        PocketGraphicalScene* owner = weakSelf;
        if (owner && [owner.runID isEqualToString:runID]) ++owner->_drawables;
    };
    self.surface.presented = ^(CFTimeInterval time) {
        PocketGraphicalScene* owner = weakSelf;
        if (!owner || ![owner.runID isEqualToString:runID]) return;
        if (time <= 0) { ++owner->_zeroCallbacks; return; }
        if (!owner->_displayed++) owner->_firstDisplay = NSProcessInfo.processInfo.systemUptime - owner->_started;
        if (owner->_collectIntervals && owner->_lastPresentation && time > owner->_lastPresentation && owner->_intervals.size() < 144000)
            owner->_intervals.push_back((time - owner->_lastPresentation) * 1000);
        owner->_lastPresentation = time;
        if (!owner.stop.enabled) [owner refresh];
    };
    [self refresh];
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
        Work* work = new Work{self, mode, options};
        error = pthread_create(&thread, &attributes, worker, work);
        if (error) delete work;
    }
    pthread_attr_destroy(&attributes);
    if (error) [self finished:@{@"status": @"failed", @"error": @"Could not launch the guest worker"}];
}

- (void)runMode:(NSString*)mode options:(RenderOptions)options {
    NSDictionary* result = nil;
    if ([mode isEqualToString:@"stress"]) {
        NSMutableArray<NSDictionary*>* runs = [NSMutableArray new];
        unsigned successes = 0;
        for (unsigned i = 0; i < options.repetitions; ++i) {
            if (i && _stats.stop.load()) break;
            @autoreleasepool {
                _stats.reset_counters();
                const uint64_t before = footprint();
                result = run(@"reference", options, self.surface, _stats, nil);
                const bool passed = [result[@"status"] isEqual:@"guest_completed"];
                [runs addObject:@{@"iteration": @(i + 1), @"passed": @(passed),
                    @"cleanup": result[@"cleanup"] ?: NSNull.null, @"exit_status": result[@"exit_status"] ?: NSNull.null,
                    @"footprint_before_bytes": @(before), @"footprint_after_bytes": @(footprint()),
                    @"draws": @(_stats.draws.load()), @"accepted_presents": @(_stats.presents.load()),
                    @"forced_interface_releases": @(_stats.forced_releases.load()), @"elapsed_ms": result[@"elapsed_ms"] ?: NSNull.null}];
                if (!passed) break;
                ++successes;
            }
        }
        NSMutableDictionary* summary = [result mutableCopy];
        summary[@"mode"] = @"stress";
        summary[@"requested_runs"] = @(options.repetitions);
        summary[@"successful_runs"] = @(successes);
        summary[@"iterations"] = runs;
        summary[@"status"] = successes == options.repetitions ? @"guest_completed" : _stats.stop ? @"stopped" : @"failed";
        result = summary;
    } else result = run(mode, options, self.surface, _stats, self.peripherals);
    dispatch_async(dispatch_get_main_queue(), ^{ [self finished:result]; });
}

- (void)finished:(NSDictionary*)result {
    self.result = result;
    [self recordLifecycle:@"guest_finished"];
    [self.peripherals end];
    if ([result[@"cleanup"][@"arena_released"] boolValue]) self.peripherals = nil;
    self.stop.enabled = NO;
    self.reportButton.enabled = result[@"schema_version"] != nil;
    const BOOL restart = [result[@"cleanup"][@"arena_released"] boolValue] || !result[@"schema_version"];
    self.runReference.enabled = self.runSmoke.enabled = self.runInteractive.enabled = self.runBenchmark.enabled =
        self.runLifecycle.enabled = self.runStress.enabled = self.settings.enabled = restart;
    [self.timer invalidate];
    self.timer = nil;
    [self refresh];
}

- (void)refresh {
    _peak = std::max(_peak, footprint());
    const auto thermal = NSProcessInfo.processInfo.thermalState;
    if (thermal != _lastThermal) {
        _lastThermal = thermal;
        [self recordLifecycle:[NSString stringWithFormat:@"thermal_%ld", (long)thermal]];
    }
    if (self.stop.enabled && thermal >= NSProcessInfoThermalStateSerious)
        [self requestStop:@"thermal"];
    NSString* stage = self.result[@"error"] ?: self.result[@"status"];
    if (!stage) stage = _stats.stop ? @"Stopping" : _stats.device_created ? @"Rendering" :
                       _stats.bound ? @"Creating DXMT device" : @"Starting Windows process";
    self.statusLabel.text = [NSString stringWithFormat:@"%@\n%u draws / %u presents / %u displayed\nRun %@",
                             stage, _stats.draws.load(), _stats.presents.load(), _displayed, self.runID];
}

- (void)shareReport {
    NSMutableDictionary* report = [self.result mutableCopy];
    report[@"displayed_frames"] = @(_displayed);
    report[@"drawables_acquired"] = @(_drawables);
    report[@"zero_timestamp_callbacks"] = @(_zeroCallbacks);
    report[@"run_id"] = self.runID;
    if (_displayed && [report[@"first_failing_gate"] isEqual:@"present_and_display"])
        report[@"first_failing_gate"] = [report[@"status"] isEqual:@"guest_completed"] ? NSNull.null : @"reference_completion";
    report[@"first_display_callback_ms"] = _displayed ? @(_firstDisplay * 1000) : NSNull.null;
    report[@"peak_sampled_footprint_bytes"] = _peak ? @(_peak) : NSNull.null;
    report[@"available_process_bytes"] = @(os_proc_available_memory());
    report[@"thermal_state"] = @(NSProcessInfo.processInfo.thermalState);
    report[@"gpu_frame_ms"] = NSNull.null;
    report[@"cpu_frame_ms"] = NSNull.null;
    report[@"display_interval_sampling"] = @(_collectIntervals);
    report[@"lifecycle_events"] = self.lifecycleEvents;
    if (self.previousLifecycle && [report[@"mode"] isEqual:@"lifecycle"]) report[@"previous_lifecycle_run"] = self.previousLifecycle;
    report[@"stop_reason"] = self.stopReason ?: @"completed";
    auto sorted = _intervals;
    std::sort(sorted.begin(), sorted.end());
    if (!sorted.empty()) {
        const auto percentile = [&](double p) { return sorted[size_t(std::ceil(p * sorted.size())) - 1]; };
        const size_t slow = size_t(std::ceil(sorted.size() * .01));
        const double tail = std::accumulate(sorted.end() - slow, sorted.end(), 0.0) / slow;
        report[@"display_intervals"] = @{@"samples": @(sorted.size()), @"median_ms": @(percentile(.5)),
            @"p95_ms": @(percentile(.95)), @"p99_ms": @(percentile(.99)), @"one_percent_low_fps": @(1000 / tail)};
    }
    NSDictionary* names = @{@"interactive": @"pocket-full-graphical-interactive-report.json",
        @"benchmark": @"pocket-a15-performance-report.json", @"lifecycle": @"pocket-graphical-lifecycle-report.json",
        @"stress": @"pocket-graphical-restart-stress-report.json"};
    NSString* file = names[report[@"mode"]] ?: @"pocket-full-graphical-pe-first-frame-report.json";
    NSURL* url = [NSURL fileURLWithPath:[NSTemporaryDirectory()
        stringByAppendingPathComponent:file]];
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
