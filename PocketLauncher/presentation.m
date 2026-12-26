#import "presentation.h"
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#import <math.h>
#import <os/proc.h>
#include <stdlib.h>
#import <sys/sysctl.h>
#include "dxmt_probe.h"
#include "pocket_runtime.h"

extern const char pocket_dxgi_identity[];

@interface PocketPresentationLayer : CAMetalLayer
@property(nonatomic, copy) void (^acquired)(void);
@property(nonatomic, copy) void (^presented)(CFTimeInterval);
@end

@implementation PocketPresentationLayer
- (id<CAMetalDrawable>)nextDrawable {
    id<CAMetalDrawable> drawable = [super nextDrawable];
    if (drawable) {
        dispatch_async(dispatch_get_main_queue(), self.acquired);
        void (^callback)(CFTimeInterval) = self.presented;
        [drawable addPresentedHandler:^(id<MTLDrawable> shown) {
            CFTimeInterval time = shown.presentedTime;
            dispatch_async(dispatch_get_main_queue(), ^{ callback(time); });
        }];
    }
    return drawable;
}
@end

// Window binding ABI used by pinned WineMetal. The synthetic window token is
// the app-owned layer; no Wine runtime, loader or display service is required.
typedef struct {
    void *window;
    void *cocoaWindow;
    void *view;
    void *clientView;
} PocketWindowData;

static PocketWindowData *PocketGetWindowData(void *window) {
    PocketWindowData *data = calloc(1, sizeof(*data));
    if (data) {
        data->window = window;
        data->clientView = window;
    }
    return data;
}

static void PocketReleaseWindowData(PocketWindowData *data) { free(data); }

static void *PocketRetainMetalView(void *view, void *device) {
    PocketPresentationLayer *layer = (__bridge PocketPresentationLayer *)view;
    if (![layer isKindOfClass:PocketPresentationLayer.class] || (__bridge void *)layer.device != device)
        return NULL;
    return (void *)CFRetain((__bridge CFTypeRef)layer);
}

static void *PocketMetalViewLayer(void *view) { return view; }
static void PocketReleaseMetalView(void *view) { if (view) CFRelease(view); }

__attribute__((used, visibility("default")))
const struct {
    void (*displayInit)(int32_t);
    PocketWindowData *(*getWindowData)(void *);
    void (*releaseWindowData)(PocketWindowData *);
    void *(*getCocoaWindow)(void *, int32_t);
    void *(*createMetalDevice)(void);
    void (*releaseMetalDevice)(void *);
    void *(*retainMetalView)(void *, void *);
    void *(*getMetalLayer)(void *);
    void (*releaseMetalView)(void *);
    void (*onMainThread)(dispatch_block_t);
} macdrv_functions = {
    .getWindowData = PocketGetWindowData,
    .releaseWindowData = PocketReleaseWindowData,
    .retainMetalView = PocketRetainMetalView,
    .getMetalLayer = PocketMetalViewLayer,
    .releaseMetalView = PocketReleaseMetalView
};

static NSString *PocketPresentationModel(void) {
    char name[64] = {0};
    size_t size = sizeof(name);
    if (sysctlbyname("hw.machine", name, &size, NULL, 0) != 0) return @"unknown";
    return [NSString stringWithUTF8String:name] ?: @"unknown";
}

@interface PocketPresentationController : UIViewController
@property(nonatomic) unsigned seconds;
@property(nonatomic, strong) UIView *canvas;
@property(nonatomic, strong) PocketPresentationLayer *surface;
@property(nonatomic, strong) UIButton *stop;
@property(nonatomic, strong) UILabel *counter;
@property(nonatomic, copy) NSString *runID;
@property(atomic, copy) NSString *stopReason;
@property(nonatomic) BOOL started;
@property(nonatomic) BOOL finished;
@property(nonatomic) unsigned drawableCount;
@property(nonatomic) unsigned zeroTimeCount;
@property(nonatomic, strong) NSMutableArray<NSNumber *> *displayTimes;
@end

@implementation PocketPresentationController
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    self.runID = [NSUUID.UUID.UUIDString substringToIndex:8];
    self.displayTimes = [NSMutableArray array];
    self.counter = [UILabel new];
    self.counter.font = [UIFont monospacedDigitSystemFontOfSize:16 weight:UIFontWeightMedium];
    self.counter.numberOfLines = 0;
    self.counter.text = [NSString stringWithFormat:@"DXGI · %@ · Starting", self.runID];
    self.stop = [UIButton buttonWithType:UIButtonTypeSystem];
    [self.stop setTitle:@"Stop" forState:UIControlStateNormal];
    [self.stop addTarget:self action:@selector(stopOrClose) forControlEvents:UIControlEventTouchUpInside];
    self.canvas = [UIView new];
    self.canvas.backgroundColor = UIColor.blackColor;
    self.surface = [PocketPresentationLayer layer];
    self.surface.device = MTLCreateSystemDefaultDevice();
    self.surface.pixelFormat = MTLPixelFormatBGRA8Unorm;
    self.surface.framebufferOnly = YES;
    self.surface.allowsNextDrawableTimeout = YES;
    self.surface.opaque = YES;
    [self.canvas.layer addSublayer:self.surface];
    __weak PocketPresentationController *owner = self;
    self.surface.acquired = ^{
        PocketPresentationController *strong = owner;
        if (strong && !strong.finished) ++strong->_drawableCount;
    };
    self.surface.presented = ^(CFTimeInterval time) {
        PocketPresentationController *strong = owner;
        if (!strong || strong.finished) return;
        if (time > 0 && isfinite(time)) {
            [strong.displayTimes addObject:@(time)];
            strong.counter.text = [NSString stringWithFormat:@"DXGI · %@ · Displayed %lu",
                strong.runID, (unsigned long)strong.displayTimes.count];
        } else {
            ++strong->_zeroTimeCount;
        }
    };
    for (UIView *view in @[self.canvas, self.counter, self.stop]) {
        view.translatesAutoresizingMaskIntoConstraints = NO;
        [self.view addSubview:view];
    }
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [self.counter.topAnchor constraintEqualToAnchor:safe.topAnchor constant:12],
        [self.counter.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [self.stop.centerYAnchor constraintEqualToAnchor:self.counter.centerYAnchor],
        [self.stop.leadingAnchor constraintGreaterThanOrEqualToAnchor:self.counter.trailingAnchor constant:10],
        [self.stop.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [self.canvas.topAnchor constraintEqualToAnchor:self.counter.bottomAnchor constant:12],
        [self.canvas.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [self.canvas.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [self.canvas.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor]
    ]];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(interrupt:)
        name:UIApplicationWillResignActiveNotification object:nil];
}

- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    self.surface.frame = self.canvas.bounds;
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    if (self.started) return;
    self.started = YES;
    UIScreen *screen = self.view.window.windowScene.screen;
    unsigned width = (unsigned)round(CGRectGetWidth(self.canvas.bounds) * screen.scale);
    unsigned height = (unsigned)round(CGRectGetHeight(self.canvas.bounds) * screen.scale);
    self.surface.contentsScale = screen.scale;
    self.surface.drawableSize = CGSizeMake(width, height);
    NSInteger thermalStart = NSProcessInfo.processInfo.thermalState;
    id<MTLDevice> metal = self.surface.device;
    NSString *expected = [NSBundle.mainBundle objectForInfoDictionaryKey:@"PocketDXGIIdentity"];
    BOOL matches = [@(pocket_dxgi_identity) isEqual:expected];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        uint8_t unused[24] = {0};
        PocketDXGIPresentationResult result = {.stage = "validate linked fixture and surface", .hresult = 0x80070057u};
        void *session = matches && self.stopReason == nil
            ? PocketDXGICreatePresentation((__bridge void *)self.surface, (__bridge void *)metal, width, height)
            : NULL;
        unsigned calls = 0;
        CFTimeInterval start = CACurrentMediaTime();
        if (session) {
            while (self.stopReason == nil && CACurrentMediaTime() - start < self.seconds) {
                @autoreleasepool {
                    CFTimeInterval frame = CACurrentMediaTime();
                    ++calls;
                    if (pocket_execute_dxgi(session, unused) != 0) break;
                    const double remaining = 0.1 - (CACurrentMediaTime() - frame);
                    if (remaining > 0) [NSThread sleepForTimeInterval:remaining];
                }
            }
            PocketDXGIPresentationDrain(session);
            result = PocketDXGIPresentationSnapshot(session);
            PocketDXGIDestroyPresentation(session);
        }
        double elapsed = CACurrentMediaTime() - start;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.6 * NSEC_PER_SEC)),
                       dispatch_get_main_queue(), ^{
            [self finish:result aotCalls:calls elapsed:elapsed thermalStart:thermalStart metal:metal.name ?: @""];
        });
    });
}

- (void)interrupt:(NSNotification *)note {
    (void)note;
    if (!self.finished && !self.stopReason) self.stopReason = @"interrupted";
}

- (void)stopOrClose {
    if (self.finished) {
        [self dismissViewControllerAnimated:YES completion:nil];
    } else {
        if (!self.stopReason) self.stopReason = @"stopped";
        self.stop.enabled = NO;
    }
}

- (void)finish:(PocketDXGIPresentationResult)result aotCalls:(unsigned)calls elapsed:(double)elapsed
    thermalStart:(NSInteger)thermalStart metal:(NSString *)metal {
    self.finished = YES;
    NSString *completion = self.stopReason ?: (result.hresult == 0 ? @"duration_elapsed" : @"failed");
    NSArray<NSNumber *> *times = [self.displayTimes sortedArrayUsingSelector:@selector(compare:)];
    NSMutableArray<NSNumber *> *intervals = [NSMutableArray array];
    for (NSUInteger i = 1; i < times.count; ++i) {
        [intervals addObject:@((times[i].doubleValue - times[i-1].doubleValue) * 1000)];
    }
    BOOL passed = result.hresult == 0 && [completion isEqual:@"duration_elapsed"] &&
        result.backend_verified && result.swap_chain_created && result.layer_bound &&
        result.color_mask == 7 && result.present_errors == 0 && times.count >= 15 &&
        result.bridge_calls == calls && result.present_s_ok == result.present_attempts &&
        times.count <= result.present_s_ok && self.drawableCount >= times.count + self.zeroTimeCount;
    NSBundle *bundle = NSBundle.mainBundle;
    NSDictionary *report = @{
        @"schema_version": @1, @"status": passed ? @"display_callbacks_passed" : @"failed",
        @"completion": completion, @"run_id": self.runID,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"fixture_identity": @(pocket_dxgi_identity),
        @"dxmt_revision": [bundle objectForInfoDictionaryKey:@"PocketDXMTRevision"] ?: @"",
        @"hardware_model": PocketPresentationModel(), @"ios": UIDevice.currentDevice.systemVersion,
        @"backend": result.backend_verified ? @"DXMT / Metal" : @"unverified", @"metal_device": metal,
        @"layer_bound": @(result.layer_bound), @"swap_chain_created": @(result.swap_chain_created),
        @"aot_calls": @(calls), @"bridge_calls": @(result.bridge_calls),
        @"present_attempts": @(result.present_attempts), @"present_s_ok": @(result.present_s_ok),
        @"present_errors": @(result.present_errors), @"drawables_acquired": @(self.drawableCount),
        @"metal_presented_frames": @(times.count), @"zero_timestamp_callbacks": @(self.zeroTimeCount),
        @"presented_intervals_ms": intervals, @"submitted_color_mask": @(result.color_mask),
        @"requested_seconds": @(self.seconds), @"elapsed_seconds": @(elapsed),
        @"hresult": [NSString stringWithFormat:@"0x%08x", result.hresult],
        @"stage": result.stage ? @(result.stage) : @"unavailable",
        @"metal_peak_bytes": @(result.metal_bytes), @"available_process_bytes": @(os_proc_available_memory()),
        @"thermal_start": @(thermalStart), @"thermal_end": @(NSProcessInfo.processInfo.thermalState),
        @"fallback_attempted": @NO, @"jit_used": @NO, @"dynamic_executable_mapping": @NO,
        @"visual_evidence": @{@"required": @YES, @"kind": @"screen_recording_or_two_screenshots",
                              @"run_id": self.runID, @"pattern": @"red_green_blue"}
    };
    NSURL *documents = [NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory
        inDomains:NSUserDomainMask].firstObject;
    NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    BOOL saved = documents && [json writeToURL:[documents URLByAppendingPathComponent:@"pocket-dxgi-present-report.json"]
                                      atomically:YES];
    self.counter.text = [NSString stringWithFormat:@"DXGI · %@ · Displayed %lu\n%@", self.runID,
        (unsigned long)times.count, !saved ? @"Report could not be saved" :
        passed ? @"Display callbacks verified" : [NSString stringWithFormat:@"Run ended · %@ · %@", completion, report[@"hresult"]]];
    [self.stop setTitle:@"Close" forState:UIControlStateNormal];
    self.stop.enabled = YES;
}
@end

void PocketShowPresentation(UIViewController *presenter, unsigned seconds) {
    PocketPresentationController *controller = [PocketPresentationController new];
    controller.modalPresentationStyle = UIModalPresentationFullScreen;
    controller.seconds = seconds;
    [presenter presentViewController:controller animated:YES completion:nil];
}
