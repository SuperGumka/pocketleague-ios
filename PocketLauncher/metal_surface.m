#import "metal_surface.h"

#include <stdlib.h>

@implementation PocketPresentationLayer
- (id<CAMetalDrawable>)nextDrawable {
    id<CAMetalDrawable> drawable = [super nextDrawable];
    if (drawable) {
        dispatch_block_t acquired = self.acquired;
        if (acquired) dispatch_async(dispatch_get_main_queue(), acquired);
        void (^callback)(CFTimeInterval) = self.presented;
        if (callback) [drawable addPresentedHandler:^(id<MTLDrawable> shown) {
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
