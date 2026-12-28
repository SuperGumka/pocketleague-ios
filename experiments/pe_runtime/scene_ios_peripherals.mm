#import "scene_ios_peripherals.h"

#import <AVFoundation/AVFoundation.h>
#import <GameController/GameController.h>
#import "pcm_wave.h"
#include <cmath>

@interface PocketScenePeripherals () <AVAudioPlayerDelegate>
@property(nonatomic, strong) GCController* controller;
@property(nonatomic, strong) AVAudioPlayer* player;
@property(nonatomic) uint64_t ticket;
@property(nonatomic) BOOL active;
@property(nonatomic) BOOL audioActive;
- (void)play:(NSData*)wave ticket:(uint64_t)ticket;
- (void)finishAudio:(BOOL)success interrupted:(BOOL)interrupted;
@end

namespace {

uint8_t trigger(GCControllerButtonInput* input) {
    return uint8_t(fmaxf(0, fminf(1, input.value)) * 255);
}

void sample(GCExtendedGamepad* pad) {
    const uint16_t buttons =
        (pad.dpad.up.pressed ? 0x0001 : 0) | (pad.dpad.down.pressed ? 0x0002 : 0) |
        (pad.dpad.left.pressed ? 0x0004 : 0) | (pad.dpad.right.pressed ? 0x0008 : 0) |
        (pad.buttonMenu.pressed ? 0x0010 : 0) | (pad.buttonOptions.pressed ? 0x0020 : 0) |
        (pad.leftThumbstickButton.pressed ? 0x0040 : 0) | (pad.rightThumbstickButton.pressed ? 0x0080 : 0) |
        (pad.leftShoulder.pressed ? 0x0100 : 0) | (pad.rightShoulder.pressed ? 0x0200 : 0) |
        (pad.buttonA.pressed ? 0x1000 : 0) | (pad.buttonB.pressed ? 0x2000 : 0) |
        (pad.buttonX.pressed ? 0x4000 : 0) | (pad.buttonY.pressed ? 0x8000 : 0);
    recomp::SceneUpdateController(pad != nil, buttons, trigger(pad.leftTrigger), trigger(pad.rightTrigger),
        pad.leftThumbstick.xAxis.value, pad.leftThumbstick.yAxis.value,
        pad.rightThumbstick.xAxis.value, pad.rightThumbstick.yAxis.value);
}

void enqueue(void* context, uint64_t ticket, const void* pcm, size_t size, unsigned rate) {
    @autoreleasepool {
        PocketScenePeripherals* target = (__bridge PocketScenePeripherals*)context;
        NSMutableData* wave = PocketPCM16MonoWave(uint32_t(size), rate);
        memcpy(static_cast<uint8_t*>(wave.mutableBytes) + 44, pcm, size);
        dispatch_async(dispatch_get_main_queue(), ^{ [target play:wave ticket:ticket]; });
    }
}

void stop(void* context) {
    PocketScenePeripherals* target = (__bridge PocketScenePeripherals*)context;
    dispatch_async(dispatch_get_main_queue(), ^{ [target finishAudio:NO interrupted:YES]; });
}

} // namespace

@implementation PocketScenePeripherals

- (void)selectController {
    if (self.controller || !self.active) return;
    for (GCController* candidate in GCController.controllers) {
        GCExtendedGamepad* pad = candidate.extendedGamepad;
        if (!pad) continue;
        self.controller = candidate;
        candidate.handlerQueue = dispatch_get_main_queue();
        __weak PocketScenePeripherals* weakSelf = self;
        __weak GCController* weakController = candidate;
        pad.valueChangedHandler = ^(GCExtendedGamepad* current, GCControllerElement* element) {
            if (weakSelf.controller == weakController && weakController) sample(current);
        };
        sample(pad);
        break;
    }
}

- (void)connected:(NSNotification*)notice { [self selectController]; }

- (void)disconnected:(NSNotification*)notice {
    if (notice.object != self.controller) return;
    self.controller.extendedGamepad.valueChangedHandler = nil;
    self.controller = nil;
    sample(nil);
    [self selectController];
}

- (void)audioInterruption:(NSNotification*)notice {
    if ([notice.userInfo[AVAudioSessionInterruptionTypeKey] unsignedIntegerValue] == AVAudioSessionInterruptionTypeBegan)
        [self finishAudio:NO interrupted:YES];
}

- (void)begin {
    self.active = YES;
    NSNotificationCenter* center = NSNotificationCenter.defaultCenter;
    [center addObserver:self selector:@selector(connected:) name:GCControllerDidConnectNotification object:nil];
    [center addObserver:self selector:@selector(disconnected:) name:GCControllerDidDisconnectNotification object:nil];
    [center addObserver:self selector:@selector(audioInterruption:) name:AVAudioSessionInterruptionNotification object:nil];
    [self selectController];
}

- (void)end {
    self.active = NO;
    [NSNotificationCenter.defaultCenter removeObserver:self];
    self.controller.extendedGamepad.valueChangedHandler = nil;
    self.controller = nil;
    sample(nil);
    [self finishAudio:NO interrupted:YES];
}

- (recomp::SceneAudioHost)guestAudio { return {(__bridge void*)self, enqueue, stop}; }

- (void)play:(NSData*)wave ticket:(uint64_t)ticket {
    if (!self.active || self.ticket) {
        recomp::SceneAudioFinished(ticket, false, !self.active);
        return;
    }
    self.ticket = ticket;
    AVAudioSession* session = AVAudioSession.sharedInstance;
    NSError* error = nil;
    if (![session setCategory:AVAudioSessionCategoryPlayback mode:AVAudioSessionModeDefault
                       options:AVAudioSessionCategoryOptionMixWithOthers error:&error] ||
        ![session setActive:YES error:&error]) {
        [self finishAudio:NO interrupted:NO];
        return;
    }
    self.audioActive = YES;
    self.player = [[AVAudioPlayer alloc] initWithData:wave error:&error];
    self.player.delegate = self;
    if (![self.player prepareToPlay] || ![self.player play]) {
        [self finishAudio:NO interrupted:NO];
        return;
    }
    recomp::SceneAudioStarted(ticket);
}

- (void)finishAudio:(BOOL)success interrupted:(BOOL)interrupted {
    if (!self.ticket) return;
    const uint64_t ticket = self.ticket;
    self.ticket = 0;
    self.player.delegate = nil;
    [self.player stop];
    self.player = nil;
    if (self.audioActive) {
        [AVAudioSession.sharedInstance setActive:NO error:nullptr];
        self.audioActive = NO;
    }
    recomp::SceneAudioFinished(ticket, success, interrupted);
}

- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer*)player successfully:(BOOL)success {
    if (player == self.player) [self finishAudio:success interrupted:NO];
}

- (void)audioPlayerDecodeErrorDidOccur:(AVAudioPlayer*)player error:(NSError*)error {
    if (player == self.player) [self finishAudio:NO interrupted:NO];
}

@end
