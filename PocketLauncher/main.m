#import <UIKit/UIKit.h>
#import <os/proc.h>
#import "metal_probe.h"
#include "pocket_probe.h"
#if POCKET_DXMT
#include "dxmt_probe.h"
#import <Metal/Metal.h>
#include <mach/mach.h>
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
        @"device_model": UIDevice.currentDevice.model,
        @"status": @"started",
        @"expected_corner": @"0000ffff",
        @"expected_center": @"00ff00ff",
        @"pixel_tolerance": @0,
    } mutableCopy];
    NSURL *url = [documents URLByAppendingPathComponent:@"pocket-dxmt-diagnostic.json"];
    NSData *json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    [json writeToURL:url atomically:YES];

    __attribute__((objc_precise_lifetime)) id<MTLDevice> metal = MTLCreateSystemDefaultDevice();
    PocketDXMTResult result = PocketRunDXMT((__bridge void *)metal, vs.bytes, vs.length, ps.bytes, ps.length);
    report[@"status"] = result.passed ? @"passed" : @"failed";
    report[@"stage"] = @(result.stage);
    report[@"hresult"] = [NSString stringWithFormat:@"0x%08x", (unsigned)result.hresult];
    report[@"feature_level"] = @(result.feature_level);
    report[@"backend"] = result.backend_verified ? @"DXMT / Metal" : @"unverified";
    report[@"metal_device"] = @(result.metal_device);
    report[@"dxmt_metal_interface_verified"] = @(result.backend_verified != 0);
    report[@"fallback_attempted"] = @NO;
    report[@"shaders_created_from_dxbc"] = @(result.shaders_created != 0);
    report[@"pipeline_and_draw_verified_by_pixels"] = @(result.passed != 0);
    report[@"readback_mapped"] = @(result.readback_mapped != 0);
    if (result.readback_mapped) {
        report[@"observed_corner"] = [NSString stringWithFormat:@"%02x%02x%02x%02x",
            result.corner[0], result.corner[1], result.corner[2], result.corner[3]];
        report[@"observed_center"] = [NSString stringWithFormat:@"%02x%02x%02x%02x",
            result.center[0], result.center[1], result.center[2], result.center[3]];
    }
    if (result.metal_bytes) report[@"metal_allocation_bytes"] = @(result.metal_bytes);
    report[@"thermal_state"] = @(NSProcessInfo.processInfo.thermalState);
    task_vm_info_data_t vm = {0};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&vm, &count) == KERN_SUCCESS) {
        report[@"process_footprint_bytes"] = @(vm.phys_footprint);
    }
    json = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    if (![json writeToURL:url atomically:YES]) return @"DXMT report could not be saved";
    NSLog(@"PocketLeague DXMT %@ at %@", report[@"status"], report[@"stage"]);
    return result.passed ? @"DXMT / Metal triangle passed"
        : [NSString stringWithFormat:@"DXMT failed at %@ (%@)", report[@"stage"], report[@"hresult"]];
}
#endif

@interface PocketAppDelegate : UIResponder <UIApplicationDelegate>
@end
@implementation PocketAppDelegate
@end

@interface PocketSceneDelegate : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation PocketSceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session
      options:(UISceneConnectionOptions *)options {
    (void)session;
    (void)options;
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    UIViewController *controller = [UIViewController new];
    controller.view.backgroundColor = UIColor.systemBackgroundColor;
    UILabel *label = [UILabel new];
    label.translatesAutoresizingMaskIntoConstraints = NO;
    label.textColor = UIColor.labelColor;
    label.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    label.adjustsFontForContentSizeCategory = YES;
    label.numberOfLines = 0;
    label.text = @"Running PocketLeague diagnostics…";
    [controller.view addSubview:label];
    UILayoutGuide *safe = controller.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [label.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:24],
        [label.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-24],
        [label.topAnchor constraintEqualToAnchor:safe.topAnchor constant:24],
    ]];
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController = controller;
    [self.window makeKeyAndVisible];

    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        unsigned failed = pocket_selftest();
        NSString *cpu = failed
            ? [NSString stringWithFormat:@"ARM64 AOT failed at case %u", failed]
            : @"ARM64 AOT passed 125 cases";
        NSString *resultName = NSProcessInfo.processInfo.environment[@"POCKET_SIMULATOR_RESULT"];
        if ([resultName hasPrefix:@"pocket-selftest-"] && ![resultName containsString:@"/"]) {
            NSString *path = [NSTemporaryDirectory() stringByAppendingPathComponent:resultName];
            [cpu writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:NULL];
        }
        NSString *metal = PocketMetalProbe();
        NSProcessInfo *info = NSProcessInfo.processInfo;
        NSUInteger available = os_proc_available_memory();
        NSString *message = [NSString stringWithFormat:@"%@\n\n%@\n\nAvailable process memory %lu MiB\nThermal state %ld",
                             cpu, metal, (unsigned long)(available >> 20), (long)info.thermalState];
        NSArray<NSURL *> *documents = [[NSFileManager defaultManager]
            URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask];
        NSDictionary *record = @{
            @"cpu": cpu,
            @"metal": metal,
            @"device_model": UIDevice.currentDevice.model,
            @"ios_version": UIDevice.currentDevice.systemVersion,
            @"available_memory_bytes": @(available),
            @"thermal_state": @(info.thermalState),
        };
        NSData *json = [NSJSONSerialization dataWithJSONObject:record
            options:NSJSONWritingPrettyPrinted error:NULL];
        if (json && documents.count) {
            [json writeToURL:[documents[0] URLByAppendingPathComponent:@"pocket-diagnostic.json"]
                atomically:YES];
        }
#if POCKET_DXMT
        if (documents.count) {
            NSString *dxmt = RunAndSaveDXMT(documents[0]);
            message = [NSString stringWithFormat:@"%@\n\n%@", dxmt, message];
        }
#endif
        dispatch_async(dispatch_get_main_queue(), ^{
            label.text = message;
            NSLog(@"%@", message);
        });
    });
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(PocketAppDelegate.class));
    }
}
