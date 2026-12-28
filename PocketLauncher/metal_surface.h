#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>

@interface PocketPresentationLayer : CAMetalLayer
@property(nonatomic, copy) void (^acquired)(void);
@property(nonatomic, copy) void (^presented)(CFTimeInterval);
@end
