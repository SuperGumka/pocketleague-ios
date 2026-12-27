#include <cstdio>
#include <cstdlib>

namespace {
[[noreturn]] void unavailable(const char* function) {
    std::fprintf(stderr, "PL_UNSUPPORTED: CORE-MATH service %s\n", function);
    std::exit(3);
}
}

#define REJECT_UNARY(type, name) extern "C" type cr_##name(type) { unavailable(#name); }
#define REJECT_BINARY(type, name) extern "C" type cr_##name(type, type) { unavailable(#name); }
REJECT_UNARY(float, acosf)
REJECT_UNARY(float, asinf)
REJECT_UNARY(float, atanf)
REJECT_BINARY(float, atan2f)
REJECT_UNARY(float, cosf)
REJECT_UNARY(float, logf)
REJECT_UNARY(float, log2f)
REJECT_UNARY(float, log10f)
REJECT_BINARY(float, powf)
REJECT_UNARY(float, sinf)
REJECT_UNARY(float, tanf)
REJECT_UNARY(double, atan)
REJECT_UNARY(double, cos)
REJECT_UNARY(double, exp)
REJECT_UNARY(double, log)
REJECT_BINARY(double, pow)
REJECT_UNARY(double, sin)
