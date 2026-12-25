#import "metal_probe.h"
#import <Metal/Metal.h>
#include <string.h>

NSString *PocketMetalProbe(void) {
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    if (!device) return @"Metal device unavailable";
    NSString *source =
        @"#include <metal_stdlib>\n"
        @"using namespace metal;\n"
        @"vertex float4 vs(uint id [[vertex_id]]) {\n"
        @"    float2 p[] = {float2(-.75,-.75),float2(0,.75),float2(.75,-.75)};\n"
        @"    return float4(p[id], 0, 1);\n"
        @"}\n"
        @"fragment float4 ps() { return float4(0, 1, 0, 1); }\n";
    NSError *error = nil;
    id<MTLLibrary> library = [device newLibraryWithSource:source options:nil error:&error];
    if (!library) return [NSString stringWithFormat:@"Metal shader failed (%ld)", (long)error.code];

    MTLRenderPipelineDescriptor *pipelineDesc = [MTLRenderPipelineDescriptor new];
    pipelineDesc.vertexFunction = [library newFunctionWithName:@"vs"];
    pipelineDesc.fragmentFunction = [library newFunctionWithName:@"ps"];
    pipelineDesc.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
    id<MTLRenderPipelineState> pipeline = [device newRenderPipelineStateWithDescriptor:pipelineDesc error:&error];
    if (!pipeline) return [NSString stringWithFormat:@"Metal pipeline failed (%ld)", (long)error.code];

    const NSUInteger side = 64;
    const NSUInteger row = side * 4;
    MTLTextureDescriptor *targetDesc = [MTLTextureDescriptor
        texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:side height:side mipmapped:NO];
    targetDesc.usage = MTLTextureUsageRenderTarget;
    targetDesc.storageMode = MTLStorageModePrivate;
    id<MTLTexture> target = [device newTextureWithDescriptor:targetDesc];
    id<MTLBuffer> readback = [device newBufferWithLength:side * row options:MTLResourceStorageModeShared];
    id<MTLCommandQueue> queue = [device newCommandQueue];
    id<MTLCommandBuffer> commands = [queue commandBuffer];
    if (!target || !readback || !commands) return @"Metal resource allocation failed";
    const NSUInteger activeBytes = device.currentAllocatedSize;

    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = target;
    pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 1, 1);
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> render = [commands renderCommandEncoderWithDescriptor:pass];
    if (!render) return @"Metal render encoder unavailable";
    [render setRenderPipelineState:pipeline];
    [render drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [render endEncoding];

    id<MTLBlitCommandEncoder> blit = [commands blitCommandEncoder];
    if (!blit) return @"Metal blit encoder unavailable";
    [blit copyFromTexture:target
              sourceSlice:0
              sourceLevel:0
             sourceOrigin:MTLOriginMake(0, 0, 0)
               sourceSize:MTLSizeMake(side, side, 1)
                 toBuffer:readback
        destinationOffset:0
   destinationBytesPerRow:row
 destinationBytesPerImage:side * row];
    [blit endEncoding];
    [commands commit];
    [commands waitUntilCompleted];
    if (commands.status != MTLCommandBufferStatusCompleted) {
        return [NSString stringWithFormat:@"Metal draw failed (%ld)", (long)commands.error.code];
    }

    const uint8_t blue[] = {0, 0, 255, 255};
    const uint8_t green[] = {0, 255, 0, 255};
    const uint8_t *pixels = readback.contents;
    if (memcmp(pixels, blue, 4) || memcmp(pixels + 32 * row + 32 * 4, green, 4)) {
        return @"Metal triangle pixel mismatch";
    }
    BOOL hasTiming = commands.GPUStartTime > 0 && commands.GPUEndTime >= commands.GPUStartTime;
    NSString *timing = hasTiming
        ? [NSString stringWithFormat:@"%.3f ms GPU", 1000 * (commands.GPUEndTime - commands.GPUStartTime)]
        : @"GPU time unavailable";
    return [NSString stringWithFormat:@"Metal triangle passed\nPixels RGBA corner 0000ffff center 00ff00ff\nApple GPU family 8: %@\n%@ · %lu Metal bytes",
                                      [device supportsFamily:MTLGPUFamilyApple8] ? @"yes" : @"no",
                                      timing, (unsigned long)activeBytes];
}
