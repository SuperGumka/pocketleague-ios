#import <UIKit/UIKit.h>
#import <os/proc.h>
#import "metal_probe.h"
#include "pocket_probe.h"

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
