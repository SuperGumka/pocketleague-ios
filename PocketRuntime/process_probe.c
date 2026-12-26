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

PocketProcessResult pocket_process_run(unsigned fail_read) {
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
    PocketProcessResult first = pocket_process_run(0);
    PocketProcessResult second = pocket_process_run(0);
    PocketProcessResult failure = pocket_process_run(1);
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
