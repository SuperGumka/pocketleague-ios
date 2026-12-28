#pragma once

#import <Foundation/Foundation.h>
#include "scene_peripherals.h"

@interface PocketScenePeripherals : NSObject
- (void)begin;
- (void)end;
- (recomp::SceneAudioHost)guestAudio;
@end
