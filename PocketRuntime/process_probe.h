#ifndef POCKET_PROCESS_PROBE_H
#define POCKET_PROCESS_PROBE_H

#include <stdint.h>

enum {
    POCKET_PROCESS_LINKED = 1,
    POCKET_PROCESS_INERT = 2,
    POCKET_PROCESS_EXTERNAL = 3,
    POCKET_PROCESS_REJECTED = -25
};

typedef struct {
    uint8_t tls[4];
    unsigned read_calls;
    unsigned finish_calls;
    int32_t finish_argument;
    unsigned fail_read;
} PocketProcessContext;

typedef struct {
    int32_t exit_code;
    unsigned read_calls;
    unsigned finish_calls;
    int32_t finish_argument;
} PocketProcessResult;

extern const char pocket_process_identity[];
extern const unsigned char pocket_process_tls[4];
int32_t pocket_process_entry(PocketProcessContext *context);
int32_t pocket_process_read_value(PocketProcessContext *context);
int32_t pocket_process_finish(PocketProcessContext *context, int32_t value);
PocketProcessResult pocket_process_run(unsigned source, unsigned fail_read);
unsigned pocket_process_selftest(void);

#endif
