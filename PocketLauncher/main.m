#import <UIKit/UIKit.h>
#import <os/proc.h>
#import "metal_probe.h"
#import "device_diagnostics.h"
#include "pocket_probe.h"
#include "signed_probe.h"
#include "indirect_probe.h"
#include "gap_probe.h"
#include "process_probe.h"
#import <TargetConditionals.h>
#import <sys/sysctl.h>
#import <mach/mach.h>
#if POCKET_LARGE_AOT
#include "large_fixture.h"
#endif
#if POCKET_DXMT
#include "dxmt_probe.h"
#import "presentation.h"
#import <Metal/Metal.h>
#endif

#if POCKET_DXMT
static NSString *PocketISO8601Now(void) {
    static NSISO8601DateFormatter *formatter;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ formatter = [NSISO8601DateFormatter new]; });
    return [formatter stringFromDate:[NSDate date]];
}

static dispatch_queue_t PocketReportWriteQueue(void) {
    static dispatch_queue_t queue;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ queue = dispatch_queue_create("org.pocketleague.dxmt-report-writer", DISPATCH_QUEUE_SERIAL); });
    return queue;
}

static NSString *PocketBytesAsString(const uint8_t bytes[4]) {
    return [NSString stringWithFormat:@"%02x%02x%02x%02x", bytes[0], bytes[1], bytes[2], bytes[3]];
}

#endif

#if POCKET_DXMT || POCKET_LARGE_AOT
static NSDictionary *PocketProcessMemory(void) {
    task_vm_info_data_t vm = {0};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&vm, &count) != KERN_SUCCESS) return nil;
    return @{@"process_footprint_bytes": @(vm.phys_footprint)};
}
#endif

static NSString *PocketHardwareModel(void) {
    char model[128] = {0};
    size_t size = sizeof(model);
    if (sysctlbyname("hw.machine", model, &size, NULL, 0) == 0 && model[0]) {
        return [NSString stringWithUTF8String:model] ?: UIDevice.currentDevice.model;
    }
    return UIDevice.currentDevice.model;
}

static NSDictionary *PocketStartupCase(PocketProcessResult result) {
    return @{@"exit_code": @(result.exit_code), @"regular_calls": @(result.read_calls),
             @"delay_calls": @(result.finish_calls), @"finish_argument": @(result.finish_argument)};
}

static NSDictionary *PocketStartupReport(void) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSString *identity = @(pocket_process_identity);
    BOOL matches = [identity isEqual:[bundle objectForInfoDictionaryKey:@"PocketProcessIdentity"]];
    PocketProcessResult first = {0}, repeat = {0}, failure = {0};
    PocketProcessResult inert = pocket_process_run(POCKET_PROCESS_INERT, 0);
    PocketProcessResult external = pocket_process_run(POCKET_PROCESS_EXTERNAL, 0);
    if (matches) {
        first = pocket_process_run(POCKET_PROCESS_LINKED, 0);
        repeat = pocket_process_run(POCKET_PROCESS_LINKED, 0);
        failure = pocket_process_run(POCKET_PROCESS_LINKED, 1);
    }
    BOOL passed = matches && first.exit_code == 42 && first.finish_argument == 7 &&
        first.read_calls == 1 && first.finish_calls == 1 && repeat.exit_code == 42 &&
        repeat.finish_argument == 7 && repeat.read_calls == 1 && repeat.finish_calls == 1 &&
        failure.exit_code == -23 && failure.finish_argument == -23 &&
        failure.read_calls == 1 && failure.finish_calls == 1 &&
        inert.exit_code == POCKET_PROCESS_REJECTED && !inert.read_calls &&
        !inert.finish_calls && !inert.finish_argument &&
        external.exit_code == POCKET_PROCESS_REJECTED && !external.read_calls &&
        !external.finish_calls && !external.finish_argument;
    return @{
        @"schema_version": @2, @"status": passed ? @"passed" : @"failed",
        @"platform": TARGET_OS_SIMULATOR ? @"simulator" : @"iphoneos",
        @"hardware_model": PocketHardwareModel(), @"ios": UIDevice.currentDevice.systemVersion,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"fixture_identity": identity, @"execution": @"linked-aot",
        @"raw_pe_transfer": @"unsupported", @"jit_used": @NO,
        @"dynamic_executable_mapping": @NO, @"fallback_used": @NO,
        @"normal": PocketStartupCase(first), @"repeat": PocketStartupCase(repeat),
        @"error": PocketStartupCase(failure),
        @"inert_request": PocketStartupCase(inert), @"external_request": PocketStartupCase(external)
    };
}

static NSDictionary *PocketSignedReport(void) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSString *expected = [bundle objectForInfoDictionaryKey:@"PocketSignedAOTIdentity"];
    if (![expected isKindOfClass:NSString.class]) expected = nil;
    PocketSignedResult result = pocket_run_signed_probe(POCKET_LINKED_AOT, expected.UTF8String);
    NSMutableArray *cases = [NSMutableArray array];
    if (result.identity_verified) {
        for (unsigned i = 0; i < POCKET_SIGNED_CASES; ++i) {
            PocketSignedCase observed = result.cases[i];
            [cases addObject:@{
                @"a": @(observed.a), @"b": @(observed.b), @"d": @(observed.d),
                @"e": @(observed.e), @"f": @(observed.f), @"calls": @(observed.calls),
                @"pointers_verified": @(observed.pointers_verified != 0),
                @"bridge_status": @(observed.bridge_status),
                @"result": [NSString stringWithFormat:@"%016llx", (unsigned long long)observed.result]
            }];
        }
    }
    return @{
        @"schema_version": @1, @"status": @(result.status),
        @"execution": @"linked-aot", @"architecture": @"arm64",
        @"platform": TARGET_OS_SIMULATOR ? @"simulator" : @"iphoneos",
        @"hardware_model": PocketHardwareModel(), @"ios": UIDevice.currentDevice.systemVersion,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"fixture_sha256": @(pocket_signed_aot_identity), @"expected_sha256": expected ?: @"",
        @"identity_verified": @(result.identity_verified != 0),
        @"jit_used": @NO, @"dynamic_executable_mapping": @NO, @"fallback_used": @NO,
        @"cases": cases
    };
}

static NSString *PocketGapDoubleBits(double value) {
    union { double floating; uint64_t bits; } word = {.floating = value};
    return [NSString stringWithFormat:@"%016llx", (unsigned long long)word.bits];
}

static NSDictionary *PocketGapReport(void) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSArray<NSString *> *keys = @[@"fp", @"callback", @"unwind"];
    const char *identities[] = {pocket_gap_fp_identity, pocket_gap_callback_identity, pocket_gap_unwind_identity};
    NSMutableDictionary *fixtures = [NSMutableDictionary dictionary];
    NSMutableArray *errors = [NSMutableArray array];
    for (unsigned i = 0; i < keys.count; ++i) {
        NSString *actual = @(identities[i]);
        NSString *expected = [bundle objectForInfoDictionaryKey:[@"PocketGapIdentity-" stringByAppendingString:keys[i]]];
        if (![expected isKindOfClass:NSString.class]) expected = nil;
        if (![actual isEqualToString:expected]) [errors addObject:[keys[i] stringByAppendingString:@" identity mismatch"]];
        fixtures[keys[i]] = actual;
    }
    BOOL invoked = errors.count == 0;
    PocketGapResult result = {0};
    if (invoked) {
        result = pocket_run_gaps(0);
        if (result.errors & 1) [errors addObject:@"floating-point ABI mismatch"];
        if (result.errors & 2) [errors addObject:@"host-to-guest callback mismatch"];
        if (result.errors & 4) [errors addObject:@"unwind evidence mismatch"];
    }
    return @{
        @"schema_version": @1, @"status": errors.count ? @"failed" : @"passed", @"errors": errors,
        @"unavailable": invoked ? @[] : @[@"fixture execution"],
        @"platform": TARGET_OS_SIMULATOR ? @"simulator" : @"iphoneos",
        @"architecture": @"arm64", @"hardware_model": PocketHardwareModel(),
        @"ios": UIDevice.currentDevice.systemVersion,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"optimization": @"O2", @"execution": @"linked-aot", @"fixtures": fixtures,
        @"jit_used": @NO, @"dynamic_executable_mapping": @NO, @"fallback_used": @NO,
        @"fp": @{
            @"integer_argument": @(result.fp_a), @"pointer_value": @(result.fp_pointer_value),
            @"fp_argument_bits": @[PocketGapDoubleBits(result.fp_b), PocketGapDoubleBits(result.fp_d)],
            @"expected": @5.25, @"observed": @(result.fp_return), @"bridge_calls": @(result.fp_calls)
        },
        @"callback": @{
            @"seeds": @[@(result.callback_seed[0]), @(result.callback_seed[1])],
            @"pointer_values": @[@(result.callback_pointer_value[0]), @(result.callback_pointer_value[1])],
            @"expected": @[@26, @(-81)], @"observed": @[@(result.callback_return[0]), @(result.callback_return[1])],
            @"bridge_calls": @(result.callback_bridge_calls), @"guest_invocations": @(result.callback_invocations)
        },
        @"unwind": @{
            @"format": @"UWOP_ALLOC_SMALL", @"allocation_bytes": @(result.guest_frame_bytes),
            @"expected_guest_rip": @(POCKET_GAP_CALLER_RIP), @"guest_rip": @(result.guest_rip),
            @"expected_guest_rsp_offset": @64, @"guest_rsp_offset": @(result.guest_rsp),
            @"bridge_calls": @(result.unwind_calls), @"native_entry_seen": @((BOOL)result.native_entry_seen),
            @"native_caller_seen": @((BOOL)result.native_caller_seen),
            @"native_step_bytes": @(result.native_step_bytes)
        }
    };
}

static NSDictionary *PocketIndirectReport(void) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSArray<NSString *> *keys = @[@"rip", @"base"];
    NSArray<NSString *> *names = @[@"rip-relative", @"base-displacement"];
    const int64_t expectedResults[] = {324, -64};
    NSMutableArray *cases = [NSMutableArray array];
    NSMutableArray *errors = [NSMutableArray array];
    NSString *ripIdentity = nil;
    for (unsigned i = 0; i < POCKET_INDIRECT_COUNT; ++i) {
        NSString *key = [@"PocketIndirectIdentity-" stringByAppendingString:keys[i]];
        NSString *expected = [bundle objectForInfoDictionaryKey:key];
        if (![expected isKindOfClass:NSString.class]) expected = nil;
        if (i == POCKET_INDIRECT_RIP) ripIdentity = expected;
        PocketIndirectResult result = pocket_run_indirect((PocketIndirectForm)i,
            pocket_indirect_target((PocketIndirectForm)i), expected.UTF8String);
        NSString *status = @(result.status);
        if (![status isEqualToString:@"passed"]) {
            [errors addObject:[NSString stringWithFormat:@"%@ %@", names[i], status]];
        }
        [cases addObject:@{
            @"name": names[i], @"status": status, @"fixture_sha256": @(result.identity),
            @"expected_sha256": expected ?: @"", @"expected_result": @(expectedResults[i]),
            @"observed_result": @(result.entry_invoked ? (int64_t)result.observed.result : 0),
            @"target_rva": @(result.target_rva), @"entry_invoked": @((BOOL)result.entry_invoked),
            @"identity_verified": @((BOOL)result.identity_verified),
            @"bridge_calls": @(result.observed.calls),
            @"pointers_verified": @((BOOL)result.observed.pointers_verified),
            @"pointer_values": @[@(result.observed.p_value), @(result.observed.q_value)],
            @"bridge_status": @(result.observed.bridge_status)
        }];
    }
    PocketIndirectResult invalid = pocket_run_indirect(POCKET_INDIRECT_RIP, UINT32_MAX, ripIdentity.UTF8String);
    if (![@(invalid.status) isEqualToString:@"invalid-target"] || invalid.entry_invoked || invalid.observed.calls) {
        [errors addObject:@"Invalid target did not stop before dispatch"];
    }
    return @{
        @"schema_version": @1, @"status": errors.count ? @"failed" : @"passed",
        @"platform": TARGET_OS_SIMULATOR ? @"simulator" : @"iphoneos",
        @"architecture": @"arm64", @"hardware_model": PocketHardwareModel(),
        @"ios": UIDevice.currentDevice.systemVersion,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"execution": @"linked-aot", @"jit_used": @NO, @"dynamic_executable_mapping": @NO, @"fallback_used": @NO,
        @"cases": cases, @"invalid_target": @{
            @"status": @(invalid.status), @"requested_rva": @(invalid.target_rva),
            @"entry_invoked": @((BOOL)invalid.entry_invoked), @"bridge_calls": @(invalid.observed.calls)
        },
        @"errors": errors
    };
}

#if POCKET_LARGE_AOT
static NSDictionary *PocketLargeAOTReport(void) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSString *expected = [bundle objectForInfoDictionaryKey:@"PocketLargeAOTIdentity"];
    if (![expected isKindOfClass:NSString.class]) expected = nil;
    NSDictionary *before = PocketProcessMemory();
    NSTimeInterval start = NSProcessInfo.processInfo.systemUptime;
    PocketLargeResult result = pocket_run_large(expected.UTF8String);
    NSTimeInterval elapsed = NSProcessInfo.processInfo.systemUptime - start;
    NSDictionary *after = PocketProcessMemory();
    return @{
        @"schema_version": @1, @"status": @(result.status),
        @"hardware_model": PocketHardwareModel(), @"ios": UIDevice.currentDevice.systemVersion,
        @"platform": TARGET_OS_SIMULATOR ? @"simulator" : @"iphoneos",
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"fixture_sha256": [NSString stringWithUTF8String:pocket_large_identity],
        @"expected_sha256": expected ?: @"", @"workers": @(pocket_large_count),
        @"calls": @(result.calls), @"checksum": @(result.checksum), @"execution_ms": @(elapsed * 1000),
        @"footprint_before": before[@"process_footprint_bytes"] ?: NSNull.null,
        @"footprint_after": after[@"process_footprint_bytes"] ?: NSNull.null,
        @"jit_used": @NO, @"dynamic_executable_mapping": @NO, @"fallback_used": @NO
    };
}
#endif

#if POCKET_DXMT
static NSString *RunAndSaveDXMT(NSURL *documents) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSData *vs = [NSData dataWithContentsOfURL:[bundle URLForResource:@"triangle.vs" withExtension:@"dxbc"]];
    NSData *ps = [NSData dataWithContentsOfURL:[bundle URLForResource:@"triangle.ps" withExtension:@"dxbc"]];
    NSMutableDictionary *report = [@{
        @"schema_version": @1,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"unknown",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSourceRevision"] ?: @"unknown",
        @"dxmt_revision": @"894091fc2525a7f3efb711a8f49a7ba0529c0d03",
        @"ios_version": UIDevice.currentDevice.systemVersion,
        @"device_model": PocketHardwareModel(),
        @"status": @"started",
        @"expected_corner": @"0000ffff",
        @"expected_center": @"00ff00ff",
        @"pixel_tolerance": @0,
        @"fallback_attempted": @NO,
    } mutableCopy];
    NSURL *url = [documents URLByAppendingPathComponent:@"pocket-dxmt-diagnostic.json"];
    NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    [json writeToURL:url atomically:YES];

    __attribute__((objc_precise_lifetime)) id<MTLDevice> metal = MTLCreateSystemDefaultDevice();
    PocketDXMTResult result = PocketRunDXMT((__bridge void *)metal, vs.bytes, vs.length, ps.bytes, ps.length);
    report[@"status"] = result.passed ? @"passed" : @"failed";
    report[@"stage"] = @(result.stage ?: "unknown");
    report[@"hresult"] = [NSString stringWithFormat:@"0x%08x", (unsigned)result.hresult];
    report[@"feature_level"] = @(result.feature_level);
    report[@"backend"] = result.backend_verified ? @"DXMT / Metal" : @"unverified";
    report[@"metal_device"] = @(result.metal_device);
    report[@"dxmt_metal_interface_verified"] = @(result.backend_verified != 0);
    report[@"shaders_created_from_dxbc"] = @(result.shaders_created != 0);
    report[@"pipeline_and_draw_verified_by_pixels"] = @(result.passed != 0);
    report[@"readback_mapped"] = @(result.readback_mapped != 0);
    if (result.readback_mapped) {
        report[@"observed_corner"] = PocketBytesAsString(result.corner);
        report[@"observed_center"] = PocketBytesAsString(result.center);
    }
    if (result.metal_bytes) report[@"metal_allocation_bytes"] = @(result.metal_bytes);
    report[@"thermal_state"] = @(NSProcessInfo.processInfo.thermalState);
    [report addEntriesFromDictionary:PocketProcessMemory() ?: @{}];
    json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    if (![json writeToURL:url atomically:YES]) return @"DXMT report could not be saved";
    NSLog(@"PocketLeague DXMT %@ at %@", report[@"status"], report[@"stage"]);
    return result.passed ? @"DXMT / Metal triangle passed"
        : [NSString stringWithFormat:@"DXMT failed at %@ (%@)", report[@"stage"], report[@"hresult"]];
}

static NSString *RunAndSaveAOTDXMT(NSURL *documents) {
    NSBundle *bundle = NSBundle.mainBundle;
    NSData *vs = [NSData dataWithContentsOfURL:[bundle URLForResource:@"triangle.vs" withExtension:@"dxbc"]];
    NSData *ps = [NSData dataWithContentsOfURL:[bundle URLForResource:@"triangle.ps" withExtension:@"dxbc"]];
    float vertices[6] = {-0.75f, -0.75f, 0.0f, 0.75f, 0.75f, -0.75f};
    __attribute__((objc_precise_lifetime)) id<MTLDevice> metal = MTLCreateSystemDefaultDevice();
    PocketDXMTAOTContext context = {
        .metal_device = (__bridge void *)metal,
        .vs = vs.bytes, .vs_size = vs.length, .ps = ps.bytes, .ps_size = ps.length,
    };
    uint32_t returned = vs && ps ? pocket_execute_dxmt(&context, (uint8_t *)vertices) : (uint32_t)0x8007000e;
    PocketDXMTResult result = context.result;
    BOOL passed = vs && ps && returned == 0 && context.bridge_calls == 1 && result.passed;
    NSMutableDictionary *report = [@{
        @"schema_version": @1,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"unknown",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSourceRevision"] ?: @"unknown",
        @"aot_fixture": @"fixtures/dxmt_guest.S",
        @"aot_fixture_identity": @"synthetic-dxmt-call-v1",
        @"aot_guest_sha256": [bundle objectForInfoDictionaryKey:@"PocketAOTGuestSHA256"] ?: @"unknown",
        @"aot_pe_sha256": [bundle objectForInfoDictionaryKey:@"PocketAOTPESHA256"] ?: @"unknown",
        @"aot_pipeline": @"x86-64 PE -> PocketRecompiler C -> iPhone ARM64",
        @"device_model": PocketHardwareModel(),
        @"ios_version": UIDevice.currentDevice.systemVersion,
        @"dxmt_revision": @"894091fc2525a7f3efb711a8f49a7ba0529c0d03",
        @"status": passed ? @"passed" : @"failed",
        @"stage": result.stage ? @(result.stage) : @"shader assets unavailable",
        @"hresult": [NSString stringWithFormat:@"0x%08x", returned],
        @"aot_arm64_executed": @YES,
        @"bridge_calls": @(context.bridge_calls),
        @"bridge_arguments_verified": @(returned == 0 && context.bridge_calls == 1),
        @"bridge_return_value": @(returned),
        @"backend": result.backend_verified ? @"DXMT / Metal" : @"unverified",
        @"dxmt_metal_interface_verified": @(result.backend_verified != 0),
        @"fallback_attempted": @NO,
        @"buffer_created_and_uploaded": @(result.buffer_uploaded != 0),
        @"render_target_created": @(result.render_target_created != 0),
        @"shaders_created_from_dxbc": @(result.shaders_created != 0),
        @"render_target_draw_readback_passed": @(result.passed != 0),
        @"readback_mapped": @(result.readback_mapped != 0),
        @"expected_corner": @"0000ffff",
        @"expected_center": @"00ff00ff",
        @"pixel_tolerance": @0,
        @"errors": returned == 0 ? @[] : @[[NSString stringWithFormat:@"bridge returned 0x%08x", returned]],
    } mutableCopy];
    if (result.readback_mapped) {
        report[@"observed_corner"] = PocketBytesAsString(result.corner);
        report[@"observed_center"] = PocketBytesAsString(result.center);
    }
    if (result.metal_device[0]) report[@"metal_device"] = @(result.metal_device);
    if (result.metal_bytes) report[@"metal_allocation_bytes"] = @(result.metal_bytes);
    NSURL *url = [documents URLByAppendingPathComponent:@"pocket-aot-dxmt-report.json"];
    NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    if (!json || ![json writeToURL:url atomically:YES]) return @"AOT-to-DXMT report could not be saved";
    NSLog(@"PocketLeague AOT-to-DXMT %@", report[@"status"]);
    return passed ? @"AOT → DXMT → Metal passed" : [NSString stringWithFormat:@"AOT → DXMT failed (%@)", report[@"hresult"]];
}
#endif

@interface PocketSceneDelegate : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow *window;
@property(nonatomic, strong) UILabel *statusLabel;
#if POCKET_DXMT
@property(nonatomic, strong) CADisplayLink *displayLink;
@property(nonatomic, strong) NSMutableDictionary *loadReport;
@property(nonatomic, strong) NSMutableArray *loadSamples;
@property(nonatomic, strong) NSMutableArray *interruptions;
@property(nonatomic, strong) NSMutableArray *thermalChanges;
@property(nonatomic, strong) NSMutableArray *memoryWarnings;
@property(nonatomic, copy) NSString *loadReportPath;
@property(nonatomic) uint64_t displayCallbackCount;
@property(nonatomic) uint64_t displayMissedEstimate;
@property(nonatomic) uint64_t memoryPressureEvents;
@property(nonatomic) CFTimeInterval previousDisplayTarget;
@property(nonatomic) uint32_t requestedDuration;
@property(nonatomic) volatile int stopRequested;
@property(nonatomic) BOOL loadActive;
@property(nonatomic) BOOL interrupted;
@property(nonatomic) NSInteger previousThermalState;
#endif
@end

#if POCKET_DXMT
@interface PocketSceneDelegate (LoadPrivate)
- (void)appendLoadSample:(const PocketDXMTLoadSample *)sample;
@end

static void PocketAppendLoadSample(const PocketDXMTLoadSample *sample, void *context) {
    PocketSceneDelegate *delegate = (__bridge PocketSceneDelegate *)context;
    PocketDXMTLoadSample copiedSample = *sample;
    dispatch_async(dispatch_get_main_queue(), ^{
        [delegate appendLoadSample:&copiedSample];
    });
}
#endif

@implementation PocketSceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session
      options:(UISceneConnectionOptions *)options {
    (void)session;
    (void)options;
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    UIViewController *controller = [UIViewController new];
    controller.view.backgroundColor = UIColor.systemBackgroundColor;
    UILayoutGuide *safe = controller.view.safeAreaLayoutGuide;
    UIScrollView *scroll = [UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    [controller.view addSubview:scroll];
    UIButton *devices = [UIButton buttonWithType:UIButtonTypeSystem];
    devices.translatesAutoresizingMaskIntoConstraints = NO;
    [devices setTitle:@"Audio and controller tests" forState:UIControlStateNormal];
    [devices addTarget:self action:@selector(showDeviceDiagnostics) forControlEvents:UIControlEventTouchUpInside];
    [controller.view addSubview:devices];
    self.statusLabel = [UILabel new];
    self.statusLabel.translatesAutoresizingMaskIntoConstraints = NO;
    self.statusLabel.textColor = UIColor.labelColor;
    self.statusLabel.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    self.statusLabel.adjustsFontForContentSizeCategory = YES;
    self.statusLabel.numberOfLines = 0;
    [scroll addSubview:self.statusLabel];
    NSMutableArray<NSLayoutConstraint *> *constraints = [NSMutableArray arrayWithArray:@[
        [devices.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],
        [devices.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [devices.heightAnchor constraintGreaterThanOrEqualToConstant:44],
        [scroll.topAnchor constraintEqualToAnchor:safe.topAnchor],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],
        [scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [scroll.bottomAnchor constraintEqualToAnchor:devices.topAnchor],
        [scroll.contentLayoutGuide.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor],
        [self.statusLabel.leadingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.leadingAnchor constant:24],
        [self.statusLabel.trailingAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.trailingAnchor constant:-24],
        [self.statusLabel.topAnchor constraintEqualToAnchor:scroll.contentLayoutGuide.topAnchor constant:24],
    ]];
    UIView *last = self.statusLabel;
#if POCKET_DXMT
    NSArray<NSNumber *> *durations = @[@60, @300, @1200];
    NSArray<NSString *> *titles = @[@"Run 1 minute", @"Run 5 minutes", @"Run 20 minutes"];
    UIButton *previous = nil;
    for (NSUInteger index = 0; index < durations.count; ++index) {
        UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
        button.translatesAutoresizingMaskIntoConstraints = NO;
        [button setTitle:titles[index] forState:UIControlStateNormal];
        button.tag = durations[index].unsignedIntegerValue;
        [button addTarget:self action:@selector(startLoad:) forControlEvents:UIControlEventTouchUpInside];
        [scroll addSubview:button];
        [constraints addObject:[button.leadingAnchor constraintEqualToAnchor:self.statusLabel.leadingAnchor]];
        [constraints addObject:[button.topAnchor constraintEqualToAnchor:(previous ? previous.bottomAnchor : self.statusLabel.bottomAnchor) constant:16]];
        previous = button;
    }
    UIButton *stop = [UIButton buttonWithType:UIButtonTypeSystem];
    stop.translatesAutoresizingMaskIntoConstraints = NO;
    [stop setTitle:@"Stop load" forState:UIControlStateNormal];
    [stop setTitleColor:UIColor.systemRedColor forState:UIControlStateNormal];
    [stop addTarget:self action:@selector(stopLoad) forControlEvents:UIControlEventTouchUpInside];
    [scroll addSubview:stop];
    [constraints addObject:[stop.leadingAnchor constraintEqualToAnchor:self.statusLabel.leadingAnchor]];
    [constraints addObject:[stop.topAnchor constraintEqualToAnchor:previous.bottomAnchor constant:16]];
    UIButton *present = [UIButton buttonWithType:UIButtonTypeSystem];
    present.translatesAutoresizingMaskIntoConstraints = NO;
    [present setTitle:@"Test DXGI presentation" forState:UIControlStateNormal];
    [present addTarget:self action:@selector(choosePresentationDuration) forControlEvents:UIControlEventTouchUpInside];
    [scroll addSubview:present];
    last = present;
    [constraints addObject:[present.leadingAnchor constraintEqualToAnchor:self.statusLabel.leadingAnchor]];
    [constraints addObject:[present.topAnchor constraintEqualToAnchor:stop.bottomAnchor constant:12]];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(appWillResignActive:)
        name:UIApplicationWillResignActiveNotification object:nil];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(memoryWarning:)
        name:UIApplicationDidReceiveMemoryWarningNotification object:nil];
#endif
    [constraints addObject:[scroll.contentLayoutGuide.bottomAnchor constraintEqualToAnchor:last.bottomAnchor constant:12]];
    [NSLayoutConstraint activateConstraints:constraints];
    self.statusLabel.text = @"Running PocketLeague diagnostics…";
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController = controller;
    [self.window makeKeyAndVisible];

    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSDictionary *signedReport = PocketSignedReport();
        NSData *signedJSON = [NSJSONSerialization dataWithJSONObject:signedReport
            options:NSJSONWritingPrettyPrinted error:NULL];
        BOOL signedPassed = [signedReport[@"status"] isEqual:@"passed"];
        NSDictionary *indirectReport = PocketIndirectReport();
        NSData *indirectJSON = [NSJSONSerialization dataWithJSONObject:indirectReport
            options:NSJSONWritingPrettyPrinted error:NULL];
        NSDictionary *gapReport = PocketGapReport();
        NSData *gapJSON = [NSJSONSerialization dataWithJSONObject:gapReport
            options:NSJSONWritingPrettyPrinted error:NULL];
        NSDictionary *processReport = PocketStartupReport();
        NSData *processJSON = [NSJSONSerialization dataWithJSONObject:processReport
            options:NSJSONWritingPrettyPrinted error:NULL];
#if POCKET_LARGE_AOT
        NSDictionary *largeReport = PocketLargeAOTReport();
        NSData *largeJSON = [NSJSONSerialization dataWithJSONObject:largeReport
            options:NSJSONWritingPrettyPrinted error:NULL];
#endif
        unsigned failed = pocket_selftest();
        NSString *cpu = failed
            ? [NSString stringWithFormat:@"ARM64 AOT failed at case %u", failed]
            : @"ARM64 AOT passed 125 cases";
        NSString *resultName = NSProcessInfo.processInfo.environment[@"POCKET_SIMULATOR_RESULT"];
        NSString *metal = PocketMetalProbe();
        NSProcessInfo *info = NSProcessInfo.processInfo;
        NSUInteger available = os_proc_available_memory();
        NSString *deviceModel = UIDevice.currentDevice.model;
#if POCKET_DXMT
        deviceModel = PocketHardwareModel();
#endif
        NSString *message = [NSString stringWithFormat:@"%@\n\n%@\n\nAvailable process memory %lu MiB\nThermal state %ld",
            cpu, metal, (unsigned long)(available >> 20), (long)info.thermalState];
        NSArray<NSURL *> *documents = [[NSFileManager defaultManager]
            URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask];
        if (documents.count) {
            [signedJSON writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-signed-aot-report.json"]
                atomically:YES];
            [indirectJSON writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-indirect-aot-report.json"]
                atomically:YES];
            [gapJSON writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-abi-gap-report.json"]
                atomically:YES];
            [processJSON writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-process-report.json"]
                atomically:YES];
        }
        NSString *signedStatus = signedPassed ? @"Linked AOT ABI passed" :
            [NSString stringWithFormat:@"Linked AOT ABI failed (%@)", signedReport[@"status"]];
        NSLog(@"%@", signedStatus);
        message = [NSString stringWithFormat:@"%@\n\n%@", signedStatus, message];
        NSString *indirectStatus = [indirectReport[@"status"] isEqual:@"passed"]
            ? @"Indirect linked AOT passed"
            : [NSString stringWithFormat:@"Indirect linked AOT failed: %@", indirectReport[@"errors"]];
        NSLog(@"%@", indirectStatus);
        message = [NSString stringWithFormat:@"%@\n%@", indirectStatus, message];
#if POCKET_LARGE_AOT
        if (documents.count) {
            [largeJSON writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-large-aot-report.json"]
                atomically:YES];
        }
        NSString *largeStatus = [largeReport[@"status"] isEqual:@"passed"]
            ? @"Large linked AOT passed"
            : [NSString stringWithFormat:@"Large linked AOT failed (%@)", largeReport[@"status"]];
        NSLog(@"%@", largeStatus);
        message = [NSString stringWithFormat:@"%@\n%@", largeStatus, message];
#endif
        NSString *gapStatus = [gapReport[@"status"] isEqual:@"passed"]
            ? @"Linked ABI gaps passed"
            : [NSString stringWithFormat:@"Linked ABI gaps failed: %@", gapReport[@"errors"]];
        NSLog(@"%@", gapStatus);
        message = [NSString stringWithFormat:@"%@\n%@", gapStatus, message];
        NSString *processStatus = [processReport[@"status"] isEqual:@"passed"]
            ? @"Linked process startup passed" : @"Linked process startup failed";
        message = [NSString stringWithFormat:@"%@\n%@", processStatus, message];
        NSDictionary *record = @{
            @"cpu": cpu,
            @"metal": metal,
            @"device_model": deviceModel,
            @"ios_version": UIDevice.currentDevice.systemVersion,
            @"available_memory_bytes": @(available),
            @"thermal_state": @(info.thermalState),
        };
        NSData *json = [NSJSONSerialization dataWithJSONObject:record options:NSJSONWritingPrettyPrinted error:NULL];
        if (json && documents.count) {
            [json writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-diagnostic.json"] atomically:YES];
        }
#if POCKET_DXMT
        NSString *dxmt = documents.count ? RunAndSaveDXMT(documents[0]) : @"DXMT report path unavailable";
        NSString *aotDxmt = documents.count ? RunAndSaveAOTDXMT(documents[0]) : @"AOT-to-DXMT report path unavailable";
        message = [NSString stringWithFormat:@"%@\n%@\n\n%@", aotDxmt, dxmt, message];
#endif
        dispatch_async(dispatch_get_main_queue(), ^{
            self.statusLabel.text = message;
            if ([resultName hasPrefix:@"pocket-selftest-"] && ![resultName containsString:@"/"]) {
                NSString *path = [NSTemporaryDirectory() stringByAppendingPathComponent:resultName];
                BOOL visible = self.window && self.statusLabel.window == self.window
                    && !self.window.hidden && !self.statusLabel.hidden;
                NSString *simulatorResult = visible ? cpu : @"Diagnostic label is not attached to a visible window";
                [signedJSON writeToFile:[path stringByAppendingString:@".signed.json"] atomically:YES];
                [indirectJSON writeToFile:[path stringByAppendingString:@".indirect.json"] atomically:YES];
                [gapJSON writeToFile:[path stringByAppendingString:@".gaps.json"] atomically:YES];
                [processJSON writeToFile:[path stringByAppendingString:@".process.json"] atomically:YES];
#if POCKET_LARGE_AOT
                [largeJSON writeToFile:[path stringByAppendingString:@".large.json"] atomically:YES];
#endif
                [simulatorResult writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:NULL];
            }
        });
    });
}

- (void)showDeviceDiagnostics {
    UIViewController *presenter = self.window.rootViewController;
    if (!presenter.presentedViewController) PocketShowDeviceDiagnostics(presenter);
}

#if POCKET_DXMT
- (void)choosePresentationDuration {
    if (self.loadActive) {
        self.statusLabel.text = @"Stop the offscreen load test before starting presentation.";
        return;
    }
    UIViewController *presenter = self.window.rootViewController;
    if (presenter.presentedViewController) return;
    UIAlertController *picker = [UIAlertController alertControllerWithTitle:@"DXGI presentation"
        message:@"Record the screen during the test so the changing colors and run ID are visible."
        preferredStyle:UIAlertControllerStyleAlert];
    for (NSNumber *duration in @[@5, @10, @20]) {
        [picker addAction:[UIAlertAction actionWithTitle:[NSString stringWithFormat:@"%@ seconds", duration]
            style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
                (void)action;
                PocketShowPresentation(presenter, duration.unsignedIntValue);
            }]];
    }
    [picker addAction:[UIAlertAction actionWithTitle:@"Cancel" style:UIAlertActionStyleCancel handler:nil]];
    [presenter presentViewController:picker animated:YES completion:nil];
}

- (void)startLoad:(UIButton *)sender {
    if (self.loadActive) return;
    NSData *vs = [NSData dataWithContentsOfURL:[NSBundle.mainBundle URLForResource:@"triangle.vs" withExtension:@"dxbc"]];
    NSData *ps = [NSData dataWithContentsOfURL:[NSBundle.mainBundle URLForResource:@"triangle.ps" withExtension:@"dxbc"]];
    if (!vs || !ps) { self.statusLabel.text = @"DXBC shader files are missing from this app"; return; }
    NSArray<NSURL *> *documents = [[NSFileManager defaultManager]
        URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask];
    if (!documents.count) { self.statusLabel.text = @"App Documents directory is unavailable"; return; }
    self.requestedDuration = (uint32_t)sender.tag;
    self.stopRequested = 0;
    self.interrupted = NO;
    self.loadActive = YES;
    self.displayCallbackCount = 0;
    self.displayMissedEstimate = 0;
    self.memoryPressureEvents = 0;
    self.previousDisplayTarget = 0;
    self.loadSamples = [NSMutableArray array];
    self.interruptions = [NSMutableArray array];
    self.thermalChanges = [NSMutableArray array];
    self.memoryWarnings = [NSMutableArray array];
    self.previousThermalState = NSProcessInfo.processInfo.thermalState;
    NSString *filename = [NSString stringWithFormat:@"pocket-dxmt-load-%lum.json", (unsigned long)(self.requestedDuration / 60)];
    NSURL *reportURL = [documents[0] URLByAppendingPathComponent:filename];
    self.loadReportPath = reportURL.path;
    NSData *correctnessData = [NSData dataWithContentsOfURL:[documents[0] URLByAppendingPathComponent:@"pocket-dxmt-diagnostic.json"]];
    NSDictionary *correctness = correctnessData ? [NSJSONSerialization JSONObjectWithData:correctnessData options:0 error:NULL] : nil;
    NSDictionary *bundle = NSBundle.mainBundle.infoDictionary;
    id<MTLDevice> currentMetalDevice = MTLCreateSystemDefaultDevice();
    if (![correctness[@"status"] isEqual:@"passed"] || ![correctness[@"backend"] isEqual:@"DXMT / Metal"]) {
        self.loadActive = NO;
        self.statusLabel.text = @"Run the DXMT triangle correctness check successfully before starting load";
        return;
    }
    self.loadReport = [@{
        @"schema_version": @2,
        @"app_build": bundle[@"CFBundleVersion"] ?: @"unknown",
        @"source_revision": bundle[@"PocketSourceRevision"] ?: @"unknown",
        @"dxmt_revision": @"894091fc2525a7f3efb711a8f49a7ba0529c0d03",
        @"ios_version": UIDevice.currentDevice.systemVersion,
        @"device_model": PocketHardwareModel(),
        @"metal_device": currentMetalDevice.name ?: @"unknown",
        @"backend": @"DXMT / Metal",
        @"dxmt_metal_interface_verified": @1,
        @"fallback_attempted": @0,
        @"shaders_created_from_dxbc": @1,
        @"triangle_correctness": correctness ?: @{},
        @"workload": @{
            @"name": @"offscreen_dxmt_triangle",
            @"target_width": @512,
            @"target_height": @512,
            @"draws_per_frame": @8,
            @"target_frame_rate": @60,
            @"sampling_interval_seconds": @5,
            @"requested_duration_seconds": @(self.requestedDuration),
        },
        @"measurement_methods": @{
            @"cpu_submission_ms": @{ @"available": @YES, @"definition": @"steady_clock around ClearRenderTargetView, eight Draw calls, and Flush" },
            @"completion_wait_ms": @{ @"available": @YES, @"definition": @"steady_clock around DXMT IMTLD3D11DeviceContext::WaitUntilGPUIdle; includes synchronization overhead and is not GPU-only time" },
            @"frame_interval_ms": @{ @"available": @YES, @"definition": @"steady_clock from one offscreen frame start to the next, including the 60 Hz pacing wait" },
            @"process_footprint_bytes": @{ @"available": @YES, @"definition": @"task_info(TASK_VM_INFO).phys_footprint sampled every five seconds; null if the OS call fails" },
            @"metal_allocation_bytes": @{ @"available": @YES, @"definition": @"DXMT's pinned WMT::Device.currentAllocatedSize sampled every five seconds" },
            @"thermal_state": @{ @"available": @YES, @"definition": @"NSProcessInfo.thermalState sampled every five seconds and on transitions" },
            @"memory_pressure_events": @{ @"available": @YES, @"definition": @"UIApplicationDidReceiveMemoryWarningNotification count; this is an app memory warning count, not a full kernel pressure history" },
            @"display_callback_count": @{ @"available": @YES, @"definition": @"CADisplayLink callbacks for the app UI, not DXMT presentation" },
            @"gpu_frame_time_ms": @{ @"available": @NO, @"reason": @"DXMT does not expose a per-frame Metal command-buffer GPU interval through this D3D11 context", @"external_collection_method": @"On a Mac, capture the iPhone with Xcode Instruments > Metal System Trace, filter PocketLeague command buffers, and inspect GPUStartTime to GPUEndTime. No Mac is available to the user, so this value remains unavailable." },
            @"presented_frames": @{ @"available": @NO, @"reason": @"The current DXMT probe is offscreen and has no D3D11 swap chain or present call", @"external_collection_method": @"Not collectable for this offscreen probe; a swap chain and present instrumentation are required." },
            @"dropped_frames": @{ @"available": @NO, @"reason": @"No DXMT frames are presented; display-link callback gaps below are estimates for the app UI only", @"external_collection_method": @"Not collectable for this offscreen probe; a swap chain and present instrumentation are required." },
        },
        @"samples": self.loadSamples,
    } mutableCopy];
    [self.loadReport addEntriesFromDictionary:@{
        @"run": @{
            @"status": @"running",
            @"completed_normally": @0,
            @"started_at_utc": PocketISO8601Now(),
            @"actual_duration_seconds": @0,
            @"completed_frames": @0,
            @"missed_deadlines": @0,
            @"display_callback_count": @0,
            @"display_missed_callback_estimate": @0,
            @"memory_pressure_events": @0,
            @"initial_thermal_state": @(self.previousThermalState),
            @"lifecycle_interruptions": self.interruptions,
            @"thermal_changes": self.thermalChanges,
            @"memory_pressure_warnings": self.memoryWarnings,
            @"errors": @[],
        },
    }];
    [self saveLoadReport];
    UIApplication.sharedApplication.idleTimerDisabled = YES;
    self.displayLink = [CADisplayLink displayLinkWithTarget:self selector:@selector(displayTick:)];
    if (@available(iOS 15.0, *)) self.displayLink.preferredFrameRateRange = CAFrameRateRangeMake(60, 60, 60);
    [self.displayLink addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    self.statusLabel.text = [NSString stringWithFormat:@"DXMT load running: %u minutes\nKeep PocketLeague in the foreground. Stop to end early.", self.requestedDuration / 60];

    PocketDXMTLoadConfig config = {self.requestedDuration, 5, 60, 8, 512, 512};
    __attribute__((objc_precise_lifetime)) id<MTLDevice> metal = MTLCreateSystemDefaultDevice();
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        PocketDXMTResult result = PocketRunDXMTLoad((__bridge void *)metal, vs.bytes, vs.length,
            ps.bytes, ps.length, &config, &self->_stopRequested, PocketAppendLoadSample,
            (__bridge void *)self);
        dispatch_async(dispatch_get_main_queue(), ^{ [self finishLoad:result]; });
    });
}

- (void)stopLoad {
    if (!self.loadActive) return;
    __atomic_store_n(&self->_stopRequested, 1, __ATOMIC_RELAXED);
    self.statusLabel.text = @"Stopping after the current DXMT frame completes…";
}

- (void)appWillResignActive:(NSNotification *)notification {
    (void)notification;
    if (!self.loadActive || self.interrupted) return;
    self.interrupted = YES;
    [self.interruptions addObject:@{@"timestamp_utc": PocketISO8601Now(), @"event": @"app_will_resign_active"}];
    [self stopLoad];
}

- (void)memoryWarning:(NSNotification *)notification {
    (void)notification;
    if (self.loadActive) {
        ++self.memoryPressureEvents;
        [self.memoryWarnings addObject:@{@"timestamp_utc": PocketISO8601Now(), @"event": @"UIApplicationDidReceiveMemoryWarningNotification"}];
    }
}

- (void)displayTick:(CADisplayLink *)displayLink {
    ++self.displayCallbackCount;
    if (self.previousDisplayTarget > 0 && displayLink.duration > 0) {
        double steps = (displayLink.targetTimestamp - self.previousDisplayTarget) / displayLink.duration;
        if (steps > 1.5) self.displayMissedEstimate += (uint64_t)MAX(0, llround(steps) - 1);
    }
    self.previousDisplayTarget = displayLink.targetTimestamp;
}

- (void)appendLoadSample:(const PocketDXMTLoadSample *)sample {
    NSInteger thermal = NSProcessInfo.processInfo.thermalState;
    if (thermal != self.previousThermalState) {
        [self.thermalChanges addObject:@{@"timestamp_utc": PocketISO8601Now(), @"thermal_state": @(thermal)}];
        self.previousThermalState = thermal;
    }
    NSDictionary *memory = PocketProcessMemory();
    NSMutableDictionary *record = [@{
        @"timestamp_utc": PocketISO8601Now(),
        @"stage": @(sample->stage),
        @"elapsed_ms": @(sample->elapsed_ms),
        @"cpu_submission_p50_ms": @(sample->cpu_submission_p50_ms),
        @"cpu_submission_p95_ms": @(sample->cpu_submission_p95_ms),
        @"completion_wait_p50_ms": @(sample->completion_wait_p50_ms),
        @"completion_wait_p95_ms": @(sample->completion_wait_p95_ms),
        @"frame_interval_p50_ms": @(sample->frame_interval_p50_ms),
        @"frame_interval_p95_ms": @(sample->frame_interval_p95_ms),
        @"frame_interval_p99_ms": @(sample->frame_interval_p99_ms),
        @"pacing_wake_samples": @(sample->pacing_wake_samples),
        @"pacing_wake_late_p50_ms": sample->pacing_wake_samples ? @(sample->pacing_wake_late_p50_ms) : NSNull.null,
        @"pacing_wake_late_p95_ms": sample->pacing_wake_samples ? @(sample->pacing_wake_late_p95_ms) : NSNull.null,
        @"pacing_resume_samples": @(sample->pacing_resume_samples),
        @"pacing_resume_p50_ms": sample->pacing_resume_samples ? @(sample->pacing_resume_p50_ms) : NSNull.null,
        @"pacing_resume_p95_ms": sample->pacing_resume_samples ? @(sample->pacing_resume_p95_ms) : NSNull.null,
        @"cumulative_completed_frames": @(sample->completed_frames),
        @"cumulative_missed_deadlines": @(sample->missed_deadlines),
        @"metal_allocation_bytes": @(sample->metal_allocation_bytes),
        @"thermal_state": @(thermal),
        @"display_callback_count": @(self.displayCallbackCount),
        @"display_missed_callback_estimate": @(self.displayMissedEstimate),
        @"memory_pressure_events": @(self.memoryPressureEvents),
        @"process_footprint_available": @(memory != nil),
        @"process_footprint_bytes": memory[@"process_footprint_bytes"] ?: NSNull.null,
        @"backend": @"DXMT / Metal",
        @"dxmt_metal_interface_verified": @1,
        @"fallback_attempted": @0,
        @"hresult": [NSString stringWithFormat:@"0x%08x", (unsigned)sample->hresult],
    } mutableCopy];
    [self.loadSamples addObject:record];
    if (sample->elapsed_ms == 0 && !self.loadReport[@"run"][@"workload_started_at_utc"]) {
        NSMutableDictionary *run = [self.loadReport[@"run"] mutableCopy];
        run[@"workload_started_at_utc"] = record[@"timestamp_utc"];
        self.loadReport[@"run"] = run;
    }
    [self saveLoadReport];
}

- (void)saveLoadReport {
    if (!self.loadReportPath || !self.loadReport) return;
    NSData *json = [NSJSONSerialization dataWithJSONObject:self.loadReport options:NSJSONWritingPrettyPrinted error:NULL];
    if (!json) return;
    NSString *path = [self.loadReportPath copy];
    dispatch_async(PocketReportWriteQueue(), ^{
        [json writeToFile:path options:NSDataWritingAtomic error:NULL];
    });
}

- (void)finishLoad:(PocketDXMTResult)result {
    if (!self.loadActive) return;
    self.loadActive = NO;
    [self.displayLink invalidate];
    self.displayLink = nil;
    UIApplication.sharedApplication.idleTimerDisabled = NO;
    BOOL complete = result.load_completed_normally && !self.interrupted && result.passed;
    double elapsed = result.load_elapsed_ms / 1000.0;
    self.loadReport[@"backend"] = result.backend_verified ? @"DXMT / Metal" : @"unverified";
    self.loadReport[@"metal_device"] = @(result.metal_device);
    self.loadReport[@"dxmt_metal_interface_verified"] = @(result.backend_verified != 0);
    self.loadReport[@"shaders_created_from_dxbc"] = @(result.shaders_created != 0);
    NSString *status = complete ? @"completed" : (self.interrupted ? @"interrupted" : (result.passed ? @"stopped" : @"failed"));
    NSMutableDictionary *run = [self.loadReport[@"run"] mutableCopy];
    run[@"status"] = status;
    run[@"completed_normally"] = @(complete);
    run[@"ended_at_utc"] = PocketISO8601Now();
    run[@"actual_duration_seconds"] = @(elapsed);
    run[@"completed_frames"] = @(result.load_completed_frames);
    run[@"missed_deadlines"] = @(result.load_missed_deadlines);
    run[@"display_callback_count"] = @(self.displayCallbackCount);
    run[@"display_missed_callback_estimate"] = @(self.displayMissedEstimate);
    run[@"memory_pressure_events"] = @(self.memoryPressureEvents);
    run[@"memory_pressure_warnings"] = self.memoryWarnings;
    run[@"final_metal_allocation_bytes"] = @(result.metal_bytes);
    run[@"feature_level"] = @(result.feature_level);
    uint64_t peakMetalBytes = 0;
    NSNumber *peakFootprintBytes = nil;
    for (NSDictionary *sample in self.loadSamples) {
        peakMetalBytes = MAX(peakMetalBytes, [sample[@"metal_allocation_bytes"] unsignedLongLongValue]);
        if ([sample[@"process_footprint_available"] boolValue]) {
            uint64_t footprint = [sample[@"process_footprint_bytes"] unsignedLongLongValue];
            if (!peakFootprintBytes || footprint > peakFootprintBytes.unsignedLongLongValue) peakFootprintBytes = @(footprint);
        }
    }
    run[@"peak_sampled_metal_allocation_bytes"] = @(peakMetalBytes);
    run[@"peak_sampled_process_footprint_bytes"] = peakFootprintBytes ?: NSNull.null;
    run[@"dxmt_stage"] = @(result.stage ?: "unknown");
    run[@"hresult"] = [NSString stringWithFormat:@"0x%08x", (unsigned)result.hresult];
    if (!result.passed) run[@"errors"] = @[@{
        @"timestamp_utc": PocketISO8601Now(),
        @"stage": run[@"dxmt_stage"],
        @"hresult": run[@"hresult"],
    }];
    self.loadReport[@"run"] = run;
    [self saveLoadReport];
    NSString *message = complete ? @"DXMT load completed" : [NSString stringWithFormat:@"DXMT load %@", status];
    self.statusLabel.text = [NSString stringWithFormat:@"%@\nFrames %llu, missed 60 Hz deadlines %llu\nReport: %@", message,
        result.load_completed_frames, result.load_missed_deadlines, self.loadReportPath.lastPathComponent];
    NSLog(@"%@", self.statusLabel.text);
}
#endif
@end

@interface PocketAppDelegate : UIResponder <UIApplicationDelegate>
@end
@implementation PocketAppDelegate
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(PocketAppDelegate.class));
    }
}
