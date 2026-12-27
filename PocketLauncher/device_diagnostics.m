#import "device_diagnostics.h"
#import <AVFoundation/AVFoundation.h>
#import <GameController/GameController.h>
#import <TargetConditionals.h>
#include <math.h>
#include <string.h>
#include <sys/sysctl.h>

static NSData *PocketTone(void) {
    enum { Rate = 48000, Samples = Rate / 2, Fade = Rate / 50 };
    const uint32_t size = Samples * sizeof(int16_t);
    // RIFF/WAVE PCM, mono, signed 16-bit. iOS and iOS Simulator are little endian.
    const uint32_t header[] = {
        0x46464952, size + 36, 0x45564157, 0x20746d66, 16, 0x00010001,
        Rate, Rate * 2, 0x00100002, 0x61746164, size
    };
    NSMutableData *wave = [NSMutableData dataWithLength:sizeof(header) + size];
    memcpy(wave.mutableBytes, header, sizeof(header));
    int16_t *samples = (int16_t *)((uint8_t *)wave.mutableBytes + sizeof(header));
    for (unsigned i = 0; i < Samples; ++i) {
        double envelope = fmin(1.0, fmin(i, Samples - 1 - i) / Fade);
        samples[i] = (int16_t)lround(3276.0 * envelope * sin(2 * M_PI * 440 * i / Rate));
    }
    return wave;
}

@interface PocketDeviceDiagnostics : UIViewController <AVAudioPlayerDelegate>
@property(nonatomic) NSTimeInterval started;
@property(nonatomic, strong) UILabel *controllerStatus;
@property(nonatomic, strong) UILabel *audioStatus;
@property(nonatomic, strong) UITextView *eventsView;
@property(nonatomic, strong) NSMutableArray<NSDictionary *> *inputEvents;
@property(nonatomic, strong) NSMutableArray<NSDictionary *> *connections;
@property(nonatomic, strong) NSMapTable<GCController *, NSNumber *> *controllers;
@property(nonatomic) NSUInteger nextController;
@property(nonatomic) NSUInteger discardedInputs;
@property(nonatomic) NSUInteger discardedConnections;
@property(nonatomic, strong) NSMutableArray<NSDictionary *> *audioEvents;
@property(nonatomic, strong) AVAudioPlayer *player;
@property(nonatomic) BOOL audioActive;
- (void)attach:(GCController *)controller state:(NSString *)state;
- (void)recordInput:(GCControllerElement *)element pad:(GCExtendedGamepad *)pad number:(NSNumber *)number;
- (void)endTone:(NSString *)status error:(NSError *)error;
@end

@implementation PocketDeviceDiagnostics
- (UIButton *)button:(NSString *)title action:(SEL)action {
    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    [button setTitle:title forState:UIControlStateNormal];
    [button addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
    return button;
}

- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    self.started = NSProcessInfo.processInfo.systemUptime;
    self.controllers = [NSMapTable strongToStrongObjectsMapTable];
    self.connections = [NSMutableArray new];
    self.inputEvents = [NSMutableArray new];
    self.audioEvents = [NSMutableArray new];
    self.controllerStatus = [UILabel new];
    self.audioStatus = [UILabel new];
    self.controllerStatus.numberOfLines = 0;
    self.audioStatus.numberOfLines = 0;
    self.audioStatus.text = @"Audio ready to test";
    self.eventsView = [UITextView new];
    self.eventsView.editable = NO;
    self.eventsView.font = [UIFont monospacedSystemFontOfSize:13 weight:UIFontWeightRegular];
    self.eventsView.accessibilityLabel = @"Recent controller events";
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[
        [self button:@"Close" action:@selector(close)],
        self.controllerStatus, self.eventsView, self.audioStatus,
        [self button:@"Play test tone" action:@selector(playTone)],
        [self button:@"Stop tone" action:@selector(stopTone)],
        [self button:@"Save controller report" action:@selector(saveController)],
        [self button:@"Save audio report" action:@selector(saveAudio)]
    ]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 8;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [stack.topAnchor constraintEqualToAnchor:safe.topAnchor constant:8],
        [stack.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [stack.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [stack.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-8],
    ]];
    NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(connected:) name:GCControllerDidConnectNotification object:nil];
    [center addObserver:self selector:@selector(disconnected:) name:GCControllerDidDisconnectNotification object:nil];
    [center addObserver:self selector:@selector(audioInterrupted:) name:AVAudioSessionInterruptionNotification object:nil];
    [center addObserver:self selector:@selector(backgrounded:) name:UIApplicationDidEnterBackgroundNotification object:nil];
    for (GCController *controller in GCController.controllers) [self attach:controller state:@"already_connected"];
    [self refreshControllerStatus];
}

- (NSNumber *)elapsed {
    return @(NSProcessInfo.processInfo.systemUptime - self.started);
}

- (void)refreshControllerStatus {
    NSMutableArray *names = [NSMutableArray new];
    for (GCController *controller in self.controllers.keyEnumerator) {
        [names addObject:[NSString stringWithFormat:@"#%@ %@%@", [self.controllers objectForKey:controller],
            controller.vendorName ?: @"Controller", controller.extendedGamepad ? @"" : @" (no extended profile)"]];
    }
    self.controllerStatus.text = names.count ? [names componentsJoinedByString:@"\n"] : @"No controller detected";
}

- (void)showEvent:(NSString *)event {
    NSMutableArray *lines = self.eventsView.text.length
        ? [[self.eventsView.text componentsSeparatedByString:@"\n"] mutableCopy] : [NSMutableArray new];
    [lines addObject:[NSString stringWithFormat:@"%7.3fs %@", self.elapsed.doubleValue, event]];
    if (lines.count > 16) [lines removeObjectAtIndex:0];
    self.eventsView.text = [lines componentsJoinedByString:@"\n"];
    [self.eventsView scrollRangeToVisible:NSMakeRange(self.eventsView.text.length, 0)];
}

- (void)connection:(GCController *)controller number:(NSNumber *)number state:(NSString *)state {
    if (self.connections.count >= 128) {
        [self.connections removeObjectAtIndex:0];
        ++self.discardedConnections;
    }
    [self.connections addObject:@{
        @"seconds": self.elapsed, @"controller": number, @"state": state,
        @"extended_profile": @(controller.extendedGamepad != nil)
    }];
    [self showEvent:[NSString stringWithFormat:@"#%@ %@", number, state]];
}

- (void)attach:(GCController *)controller state:(NSString *)state {
    if ([self.controllers objectForKey:controller]) return;
    NSNumber *number = @(++self.nextController);
    [self.controllers setObject:number forKey:controller];
    [self connection:controller number:number state:state];
    controller.handlerQueue = dispatch_get_main_queue();
    __weak PocketDeviceDiagnostics *weakSelf = self;
    __weak GCController *weakController = controller;
    controller.extendedGamepad.valueChangedHandler = ^(GCExtendedGamepad *pad, GCControllerElement *element) {
        PocketDeviceDiagnostics *screen = weakSelf;
        GCController *active = weakController;
        if (!screen || !active || ![[screen.controllers objectForKey:active] isEqual:number]) return;
        [screen recordInput:element pad:pad number:number];
    };
}

- (void)recordInput:(GCControllerElement *)element pad:(GCExtendedGamepad *)pad number:(NSNumber *)number {
    NSString *name = element.localizedName ?: @"Control";
    NSMutableDictionary *event = [@{@"seconds": self.elapsed, @"controller": number} mutableCopy];
    NSString *values;
    if ([element isKindOfClass:GCControllerDirectionPad.class]) {
        GCControllerDirectionPad *axis = (GCControllerDirectionPad *)element;
        if (axis == pad.leftThumbstick) name = @"Left stick";
        else if (axis == pad.rightThumbstick) name = @"Right stick";
        else if (axis == pad.dpad) name = @"D-pad";
        event[@"kind"] = @"axis";
        event[@"x"] = @(axis.xAxis.value);
        event[@"y"] = @(axis.yAxis.value);
        values = [NSString stringWithFormat:@"%+.2f %+.2f", axis.xAxis.value, axis.yAxis.value];
    } else if ([element isKindOfClass:GCControllerButtonInput.class]) {
        GCControllerButtonInput *button = (GCControllerButtonInput *)element;
        event[@"kind"] = @"button";
        event[@"value"] = @(button.value);
        event[@"pressed"] = @(button.isPressed);
        values = button.isPressed ? @"pressed" : @"released";
    } else {
        return;
    }
    event[@"element"] = name;
    if (self.inputEvents.count >= 512) {
        [self.inputEvents removeObjectAtIndex:0];
        ++self.discardedInputs;
    }
    [self.inputEvents addObject:event];
    [self showEvent:[NSString stringWithFormat:@"#%@ %@ %@", number, name, values]];
}

- (void)connected:(NSNotification *)notice {
    [self attach:notice.object state:@"connected"];
    [self refreshControllerStatus];
}

- (void)disconnected:(NSNotification *)notice {
    GCController *controller = notice.object;
    NSNumber *number = [self.controllers objectForKey:controller];
    if (!number) return;
    controller.extendedGamepad.valueChangedHandler = nil;
    [self.controllers removeObjectForKey:controller];
    [self connection:controller number:number state:@"disconnected"];
    [self refreshControllerStatus];
}

- (void)audioEvent:(NSString *)stage error:(NSError *)error {
    NSMutableDictionary *event = [@{@"seconds": self.elapsed, @"stage": stage} mutableCopy];
    if (error) {
        event[@"error_domain"] = error.domain;
        event[@"error_code"] = @(error.code);
    }
    [self.audioEvents addObject:event];
    self.audioStatus.text = [NSString stringWithFormat:@"Audio: %@", stage];
}

- (void)playTone {
    if (self.player || self.audioActive) return;
    [self.audioEvents removeAllObjects];
    AVAudioSession *session = AVAudioSession.sharedInstance;
    NSError *error = nil;
    [self audioEvent:@"initializing" error:nil];
    if (![session setCategory:AVAudioSessionCategoryPlayback mode:AVAudioSessionModeDefault
                       options:AVAudioSessionCategoryOptionMixWithOthers error:&error] ||
        ![session setActive:YES error:&error]) {
        [self audioEvent:@"session_error" error:error];
        return;
    }
    self.audioActive = YES;
    self.player = [[AVAudioPlayer alloc] initWithData:PocketTone() error:&error];
    if (!self.player || ![self.player prepareToPlay]) {
        [self endTone:@"initialization_error" error:error];
        return;
    }
    self.player.delegate = self;
    [self audioEvent:@"initialized" error:nil];
    if (![self.player play]) {
        [self endTone:@"start_error" error:nil];
        return;
    }
    [self audioEvent:@"started" error:nil];
}

- (void)endTone:(NSString *)status error:(NSError *)error {
    if (!self.player && !self.audioActive) return;
    self.player.delegate = nil;
    [self.player stop];
    self.player = nil;
    [self audioEvent:status error:error];
    self.audioActive = NO;
    NSError *deactivationError = nil;
    if (![AVAudioSession.sharedInstance setActive:NO error:&deactivationError])
        [self audioEvent:@"session_deactivation_error" error:deactivationError];
}

- (void)stopTone { [self endTone:@"stopped" error:nil]; }

- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer *)player successfully:(BOOL)success {
    if (player == self.player) [self endTone:success ? @"completed" : @"playback_error" error:nil];
}

- (void)audioPlayerDecodeErrorDidOccur:(AVAudioPlayer *)player error:(NSError *)error {
    if (player == self.player) [self endTone:@"decode_error" error:error];
}

- (void)audioInterrupted:(NSNotification *)notice {
    if ([notice.userInfo[AVAudioSessionInterruptionTypeKey] unsignedIntegerValue] == AVAudioSessionInterruptionTypeBegan)
        [self endTone:@"interrupted" error:nil];
}

- (void)backgrounded:(NSNotification *)notice {
    (void)notice;
    [self endTone:@"backgrounded" error:nil];
}

- (void)save:(NSDictionary *)fields kind:(NSString *)kind {
    NSBundle *bundle = NSBundle.mainBundle;
    char hardware[64] = {0};
    size_t size = sizeof(hardware);
    if (sysctlbyname("hw.machine", hardware, &size, NULL, 0) != 0) hardware[0] = 0;
    NSMutableDictionary *report = [@{
        @"schema_version": @1, @"diagnostic": kind,
        @"environment": TARGET_OS_SIMULATOR ? @"simulator" : @"iphone",
        @"hardware_model": @(hardware), @"ios": UIDevice.currentDevice.systemVersion,
        @"app_build": [bundle objectForInfoDictionaryKey:@"CFBundleVersion"] ?: @"",
        @"source_revision": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSource"] ?: @"",
        @"sdk": [bundle objectForInfoDictionaryKey:@"PocketSignedAOTSDK"] ?: @"",
        @"fixture_identity": [bundle objectForInfoDictionaryKey:@"PocketDeviceDiagnosticIdentity"] ?: @""
    } mutableCopy];
    [report addEntriesFromDictionary:fields];
    NSString *name = [NSString stringWithFormat:@"pocket-%@-report.json", kind];
    NSURL *documents = [NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory
        inDomains:NSUserDomainMask].firstObject;
    NSData *data = [NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted error:NULL];
    BOOL saved = data && documents && [data writeToURL:[documents URLByAppendingPathComponent:name] atomically:YES];
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:saved ? @"Report saved" : @"Could not save report"
        message:saved ? name : nil preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"OK" style:UIAlertActionStyleDefault handler:nil]];
    [self presentViewController:alert animated:YES completion:nil];
}

- (void)saveController {
    [self save:@{@"connections": self.connections, @"input_events": self.inputEvents,
                 @"discarded_input_events": @(self.discardedInputs),
                 @"discarded_connection_events": @(self.discardedConnections)} kind:@"controller"];
}

- (void)saveAudio {
    [self save:@{@"events": self.audioEvents, @"frequency_hz": @440, @"duration_ms": @500}
          kind:@"audio"];
}

- (void)close {
    [self stopTone];
    [NSNotificationCenter.defaultCenter removeObserver:self];
    for (GCController *controller in self.controllers.keyEnumerator)
        controller.extendedGamepad.valueChangedHandler = nil;
    [self.controllers removeAllObjects];
    [self dismissViewControllerAnimated:YES completion:nil];
}
@end

void PocketShowDeviceDiagnostics(UIViewController *presenter) {
    PocketDeviceDiagnostics *screen = [PocketDeviceDiagnostics new];
    screen.modalPresentationStyle = UIModalPresentationFullScreen;
    [presenter presentViewController:screen animated:YES completion:nil];
}
