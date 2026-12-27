#include "process_probe.h"

int32_t pocket_process_read_value(PocketProcessContext *context) {
    ++context->read_calls;
    if (context->fail_read) return -23;
    if (context->tls[1] || context->tls[2] || context->tls[3]) return -24;
    return context->tls[0]++;
}

int32_t pocket_process_finish(PocketProcessContext *context, int32_t value) {
    ++context->finish_calls;
    context->finish_argument = value;
    return value < 0 ? value : value + 35;
}

PocketProcessResult pocket_process_run(unsigned source, unsigned fail_read) {
    // This dispatcher accepts no guest address, buffer or path. Only the
    // compiled-in entry can receive control.
    if (source != POCKET_PROCESS_LINKED)
        return (PocketProcessResult){.exit_code = POCKET_PROCESS_REJECTED};
    PocketProcessContext context = {
        .tls = {pocket_process_tls[0], pocket_process_tls[1],
                pocket_process_tls[2], pocket_process_tls[3]},
        .fail_read = fail_read
    };
    // The linked entry returns to the harness. Each invocation gets its own TLS.
    int32_t exit_code = pocket_process_entry(&context);
    return (PocketProcessResult){
        .exit_code = exit_code,
        .read_calls = context.read_calls,
        .finish_calls = context.finish_calls,
        .finish_argument = context.finish_argument
    };
}

unsigned pocket_process_selftest(void) {
    const unsigned rejected[] = {POCKET_PROCESS_INERT, POCKET_PROCESS_EXTERNAL, 0, UINT32_MAX};
    for (unsigned i = 0; i < sizeof(rejected) / sizeof(*rejected); ++i) {
        PocketProcessResult result = pocket_process_run(rejected[i], 0);
        if (result.exit_code != POCKET_PROCESS_REJECTED || result.read_calls ||
            result.finish_calls || result.finish_argument) return 1;
    }
    PocketProcessResult first = pocket_process_run(POCKET_PROCESS_LINKED, 0);
    PocketProcessResult second = pocket_process_run(POCKET_PROCESS_LINKED, 0);
    PocketProcessResult failure = pocket_process_run(POCKET_PROCESS_LINKED, 1);
    return (first.exit_code != 42 || first.read_calls != 1 || first.finish_calls != 1 ||
            first.finish_argument != 7 || second.exit_code != 42 || second.finish_argument != 7 ||
            second.read_calls != 1 || second.finish_calls != 1 ||
            failure.exit_code != -23 || failure.read_calls != 1 || failure.finish_calls != 1 ||
            failure.finish_argument != -23);
}

#if POCKET_PROCESS_MAIN
int main(void) {
    return (int)pocket_process_selftest();
}
#endif
