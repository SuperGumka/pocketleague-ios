#ifndef POCKET_PROBE_H
#define POCKET_PROBE_H

#include "pocket_runtime.h"

/* Returns 0 on success, otherwise the first failed case number (1-based). */
POCKET_API unsigned pocket_selftest(void);
POCKET_API uint32_t pocket_benchmark(uint32_t iterations);

#endif
