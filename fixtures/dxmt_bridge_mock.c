#include "pocket_runtime.h"

#include <stdio.h>

typedef struct {
    uint32_t calls;
    uint32_t operation;
    uint32_t vertex_count;
    uint32_t marker;
    uint32_t return_value;
    uint8_t *vertex_data;
} MockContext;

uint32_t pocket_dxmt_bridge(void *opaque, uint32_t operation, uint32_t vertex_count,
                            uint32_t marker, uint8_t *vertex_data) {
    MockContext *context = (MockContext *)opaque;
    if (!context) return UINT32_C(0x80070057);
    ++context->calls;
    context->operation = operation;
    context->vertex_count = vertex_count;
    context->marker = marker;
    context->vertex_data = vertex_data;
    return context->return_value;
}

int main(void) {
    MockContext context = {.return_value = UINT32_C(0x12345678)};
    uint8_t vertices[24] = {0};
    if (pocket_execute_dxmt(&context, vertices) != context.return_value) {
        fputs("Bridge did not return the mock result\n", stderr);
        return 1;
    }
    if (context.calls != 1 || context.operation != 1 || context.vertex_count != 3 ||
        context.marker != 0xd311 || context.vertex_data != vertices) {
        fputs("Bridge arguments or call count did not match\n", stderr);
        return 1;
    }
    context.return_value = UINT32_C(0x8007000e);
    if (pocket_execute_dxmt(&context, vertices) != context.return_value || context.calls != 2) {
        fputs("Bridge did not propagate the mock failure\n", stderr);
        return 1;
    }
    return 0;
}
