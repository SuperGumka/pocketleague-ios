"""Apply PocketLeague's bounded process profile to a clean pinned x86recomp tree."""

import argparse
from pathlib import Path
import subprocess

from scripts.evaluate_pe_runtime import UPSTREAM
from experiments.pe_runtime.restart_overlay import apply_restart
from experiments.pe_runtime.services_overlay import apply_services
from experiments.pe_runtime.image_overlay import apply_image
from experiments.pe_runtime.thread_overlay import apply_threads
from experiments.pe_runtime.diagnostics_overlay import apply_diagnostics


def apply(source):
    head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True)
    if head != UPSTREAM or status:
        raise ValueError("the process overlay requires the clean reviewed x86recomp revision")
    changes = {}

    def replace(name, old, new):
        path = source / "src/runtime" / name
        text = changes.get(path)
        if text is None:
            text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ValueError(f"{name}: upstream context differs from the reviewed source")
        changes[path] = text.replace(old, new, 1)

    replace("runtime.h", "  std::vector<LiftedDll> lifted_dlls;", """  std::vector<LiftedDll> lifted_dlls;
  gaddr exe_base = 0;
  // Bounded x64 profile: supplied DLLs are statically imported. No dynamic loads.
  bool static_startup = false;
  bool reject_initialization = false;
  bool reject_worker = false;
  void (*process_output)(void*, const char*, size_t) = nullptr;
  void* output_context = nullptr;""")
    replace("runtime.h", "  gaddr stack_lo = 0, stack_hi = 0;", """  gaddr stack_lo = 0, stack_hi = 0;
  std::vector<gaddr> startup_tls;""")
    replace("runtime.h", "Thread* CurrentThread();", """Thread* CurrentThread();
bool HasLinkedTarget(gaddr target);
struct StaticProcessExit { uint32_t code; };
void StaticProcessLog(const char* fmt, ...);""")
    replace("dispatch.cpp", "  InstallFaultHandler();\n  g_exe", """#if !defined(POCKET_PROCESS_IOS)
  InstallFaultHandler();
#endif
  g_exe""")
    replace("dispatch.cpp", '[[noreturn]] void FatalReport(const char* msg) {',
            '''[[noreturn]] void FatalReport(const char* msg) {
#if defined(POCKET_PROCESS_IOS)
  StaticProcessLog("PL_ERROR %s\\n", msg);
  throw StaticProcessExit{3};
#endif''')
    replace("platform.cpp", "#pragma clang diagnostic push\n#pragma clang diagnostic ignored",
            "#if !defined(POCKET_PROCESS_IOS)\n#pragma clang diagnostic push\n#pragma clang diagnostic ignored")
    replace("platform.cpp", "#pragma clang diagnostic pop", "#pragma clang diagnostic pop\n#endif")
    replace("pe_image.h", "#include \"runtime/guest_memory.h\"", """#include "runtime/guest_memory.h"
#if defined(POCKET_PROCESS_COMPACT)
#include "compact_layout.h"
#endif""")
    replace("pe_image.h", "inline constexpr gaddr kThunkBase64 = 0xFFF000000;", """#if defined(POCKET_PROCESS_COMPACT)
inline constexpr gaddr kThunkBase64 = kPocketThunkBase;
#else
inline constexpr gaddr kThunkBase64 = 0xFFF000000;
inline constexpr gaddr kPocketExeBase = 0;
inline constexpr gaddr kPocketDllBase = 0;
#endif""")
    replace("hle/hle.h", "inline constexpr gaddr kModuleRegion64 = 0xFFE000000;  // x64 (runtime.h)", """#if defined(POCKET_PROCESS_COMPACT)
inline constexpr gaddr kModuleRegion64 = kPocketModuleBase;
#else
inline constexpr gaddr kModuleRegion64 = 0xFFE000000;  // x64 (runtime.h)
#endif""")
    replace("runtime.h", """inline constexpr unsigned kArenaBits64 = 36;
inline constexpr gaddr kUserLo64 = 0x100000000;
inline constexpr gaddr kPebVa64 = 0xFFD000000;""", """#if defined(POCKET_PROCESS_COMPACT)
inline constexpr unsigned kArenaBits64 = kPocketArenaBits;
inline constexpr gaddr kUserLo64 = 0x10000;
inline constexpr gaddr kPebVa64 = kPocketPebBase;
#else
inline constexpr unsigned kArenaBits64 = 36;
inline constexpr gaddr kUserLo64 = 0x100000000;
inline constexpr gaddr kPebVa64 = 0xFFD000000;
#endif""")
    replace("guest_memory.cpp", "  const uint64_t span = bits > 32 ? 2 * size : size;  // with the guard", """  // The compact x64 layout also retains an inaccessible guard.
  const bool compact = bits < 32;
  const uint64_t span = bits == 32 ? size : 2 * size;""")
    replace("guest_memory.cpp", "#ifdef MAP_FIXED_NOREPLACE\n  void* p = mmap", """  void* p;
  if (compact) {
    p = mmap(nullptr, span, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  } else {
#ifdef MAP_FIXED_NOREPLACE
    p = mmap""")
    replace("guest_memory.cpp", """  if (p == MAP_FAILED) p = mmap(nullptr, span, PROT_NONE, kReserveFlags, -1, 0);
#else
  // Without MAP_FIXED_NOREPLACE the hint is advisory; take what we get.
  void* p = mmap(hint, span, PROT_NONE, kReserveFlags, -1, 0);
#endif""", """    if (p == MAP_FAILED) p = mmap(nullptr, span, PROT_NONE, kReserveFlags, -1, 0);
#else
    // Without MAP_FIXED_NOREPLACE the hint is advisory; take what we get.
    p = mmap(hint, span, PROT_NONE, kReserveFlags, -1, 0);
#endif
  }""")
    replace("dispatch.cpp", "void Dispatch(Ctx& c, uint64_t target, uint64_t va) {", """bool HasLinkedTarget(gaddr target) {
  if (target - g_exe.lo < g_exe.size)
    return g_exe.table[target - g_exe.lo] != nullptr;
  for (const CodeRange& dll : g_dlls)
    if (target - dll.lo < dll.size) return dll.table[target - dll.lo] != nullptr;
  return false;
}

void Dispatch(Ctx& c, uint64_t target, uint64_t va) {""")
    replace("process.cpp", "#include <map>", "#include <map>\n#include <cstdarg>\n#include <set>\n#include <stdexcept>")
    replace("process.cpp", "Thread* CreateGuestThread(uint64_t stack_size) {", """void StaticProcessLog(const char* fmt, ...) {
  char line[1024];
  va_list args;
  va_start(args, fmt);
  int count = std::vsnprintf(line, sizeof(line), fmt, args);
  va_end(args);
  if (count < 0) return;
  std::fputs(line, stderr);
  if (g_proc && Game().process_output)
    Game().process_output(Game().output_context, line, std::min<size_t>(count, sizeof(line) - 1));
}

Thread* CreateGuestThread(uint64_t stack_size) {""")
    replace("process.cpp", "    const uint64_t saved = c.rsp;", """    struct RestoreStack {
      Ctx& ctx;
      uint64_t saved;
      ~RestoreStack() { ctx.rsp = saved; }
    } restore{c, c.rsp};""")
    replace("process.cpp", "    c.rsp = saved;\n    return c.rax;", "    return c.rax;")
    replace("process.cpp", "  auto block = [&](const PeImage& img, int index) {", """  if (p.game.static_startup) t->startup_tls.push_back(tls_array);
  auto block = [&](const PeImage& img, int index) {""")
    replace("process.cpp", "    gaddr b = HeapAllocProcess(raw + tls.zero_fill + 16, true);", """    if (p.game.static_startup && (index < 0 || uint32_t(index) >= kTlsArraySlots ||
        tls.raw_end < tls.raw_start || raw > (1u << 20) ||
        tls.zero_fill > (1u << 20) ||
        (raw && (tls.raw_start < img.image_base || raw > img.image_size ||
                 tls.raw_start - img.image_base > img.image_size - raw))))
      FatalF("invalid TLS template or index in image at %llx", (unsigned long long)img.image_base);
    gaddr b = HeapAllocProcess(raw + tls.zero_fill + 16, true);
    if (p.game.static_startup) t->startup_tls.push_back(b);""")
    replace("process.cpp", "  if (img.has_tls && img.tls.callbacks && RdPtr(img.tls.callbacks))",
            "  if (!Game().static_startup && img.has_tls && img.tls.callbacks && RdPtr(img.tls.callbacks))")
    replace("process.cpp", "Thread* CreateGuestThread(uint64_t stack_size) {", """namespace {

std::recursive_mutex startup_mu;
std::vector<Module*> attached;
bool IsVirtualImageRange(const PeImage& img, gaddr address, uint64_t size) {
  return address >= img.image_base && size <= img.image_size &&
         address - img.image_base <= img.image_size - size;
}

std::vector<gaddr> StartupCallbacks(const PeImage& img, const char* name) {
  std::vector<gaddr> result;
  if (!img.has_tls) return result;
  if (!IsVirtualImageRange(img, img.tls.index_va, 4))
    FatalF("%s TLS index outside image", name);
  if (!img.tls.callbacks) return result;
  for (unsigned i = 0; i <= 64; ++i) {
    gaddr slot = img.tls.callbacks + i * 8;
    if (slot < img.tls.callbacks || (slot & 7) || !IsVirtualImageRange(img, slot, 8) ||
        !g_proc->mem.IsCommitted(slot))
      FatalF("%s TLS table outside image", name);
    gaddr target = Rd64(slot);
    if (!target) return result;
    if (i == 64 || !IsVirtualImageRange(img, target, 1) || !HasLinkedTarget(target))
      FatalF("%s TLS callback %llx has no linked entry", name, (unsigned long long)target);
    result.push_back(target);
  }
  return result;
}

void NotifyTls(Thread& t, const PeImage& img, const char* name, uint32_t reason) {
  for (gaddr target : StartupCallbacks(img, name)) {
    StaticProcessLog("PL_TLS %s %u %u %llx %llx 0\\n", name, reason, t.tid,
                 (unsigned long long)img.image_base, (unsigned long long)target);
    CallGuest(t.ctx, target, {img.image_base, reason, 0});
  }
}

bool NotifyModule(Thread& t, Module& m, uint32_t reason, gaddr reserved) {
  NotifyTls(t, m.img, m.name.c_str(), reason);
  if (!m.img.entry) return true;
  StaticProcessLog("PL_DLL %s %u %u %llx %llx %llx\\n", m.name.c_str(), reason, t.tid,
               (unsigned long long)m.img.image_base, (unsigned long long)m.img.entry,
               (unsigned long long)reserved);
  return CallGuest(t.ctx, m.img.entry, {m.img.image_base, reason, reserved}) != 0;
}

Module* StaticModule(const std::string& dll) {
  for (Module& m : g_proc->modules)
    if (m.name == hle::NormaliseDll(dll)) return &m;
  return nullptr;
}

void BindStaticImports(const PeImage& img) {
  for (const PeImport& imp : img.imports) {
    Module* module = StaticModule(imp.dll);
    if (!module) continue;  // remaining slots retain the upstream HLE binding
    for (const PeExport& exp : module->img.exports)
      if ((!exp.name.empty() && exp.name == imp.name) ||
          ("#" + std::to_string(exp.ordinal) == imp.name)) {
        if (!HasLinkedTarget(exp.va))
          FatalF("%s!%s guest address %llx is not linked", imp.dll.c_str(), imp.name.c_str(),
                 (unsigned long long)exp.va);
        Wr64(imp.iat_va, exp.va);
        module = nullptr;
        break;
      }
    if (module) FatalF("unresolved static import %s!%s", imp.dll.c_str(), imp.name.c_str());
  }
}

void AttachStatic(Thread& t, Module& m, std::set<Module*>& visiting, gaddr reserved) {
  if (m.refs) return;
  if (!visiting.insert(&m).second) FatalF("cyclic static imports at %s", m.name.c_str());
  for (const PeImport& imp : m.img.imports)
    if (Module* dependency = StaticModule(imp.dll)) AttachStatic(t, *dependency, visiting, reserved);
  visiting.erase(&m);
  m.refs = 1;
  if (!NotifyModule(t, m, 1, reserved)) {
    NotifyModule(t, m, 0, reserved);
    m.refs = 0;
    throw StaticProcessExit{1114};
  }
  attached.push_back(&m);
}

void ClearThreadTls(Thread& t) {
  for (auto block : t.startup_tls) HeapFreeProcess(block);
  t.startup_tls.clear();
  Wr64(t.teb + 0x58, 0);
}

}  // namespace

Thread* CreateGuestThread(uint64_t stack_size) {""")
    replace("process.cpp", """  uint32_t r;
  try {
    r = uint32_t(param ? CallGuest(t->ctx, entry, {*param}) : CallGuest(t->ctx, entry, {}));
  } catch (const GuestThreadExit& e) {
    r = e.code;
  }
  OnGuestThreadFinished(t->tid, r);""", """  uint32_t r;
  Process& p = *g_proc;
  bool main_thread = !param;
  bool exe_attached = false;
  try {
    if (p.game.static_startup) {
      std::lock_guard<std::recursive_mutex> lock(startup_mu);
      if (main_thread) {
        std::set<Module*> visiting;
        for (const PeImport& imp : p.img.imports)
          if (Module* m = StaticModule(imp.dll)) AttachStatic(*t, *m, visiting, 1);
        if (p.game.reject_initialization) throw StaticProcessExit{1114};
        NotifyTls(*t, p.img, p.game.exe_name.c_str(), 1);
        exe_attached = true;
      } else {
        for (Module* m : attached) NotifyModule(*t, *m, 2, 0);
        NotifyTls(*t, p.img, p.game.exe_name.c_str(), 2);
        StaticProcessLog("PL_THREAD enter %u %llx %llx\\n", t->tid,
                     (unsigned long long)entry, (unsigned long long)*param);
      }
    }
    if (p.game.static_startup && main_thread)
      StaticProcessLog("PL_ENTRY %u %llx\\n", t->tid, (unsigned long long)entry);
    r = uint32_t(param ? CallGuest(t->ctx, entry, {*param}) : CallGuest(t->ctx, entry, {}));
  } catch (const GuestThreadExit& e) {
    r = e.code;
  } catch (const StaticProcessExit& e) {
    r = e.code;
  }
  if (p.game.static_startup) {
    std::lock_guard<std::recursive_mutex> lock(startup_mu);
    const uint32_t reason = main_thread ? 0 : 3;
    const gaddr reserved = main_thread ? 1 : 0;
    for (auto it = attached.rbegin(); it != attached.rend(); ++it) {
      NotifyModule(*t, **it, reason, reserved);
      if (main_thread) (*it)->refs = 0;
    }
    if (!main_thread || exe_attached)
      NotifyTls(*t, p.img, p.game.exe_name.c_str(), reason);
    if (main_thread) attached.clear();
    ClearThreadTls(*t);
    StaticProcessLog("PL_THREAD exit %u %u\\n", t->tid, r);
  }
  OnGuestThreadFinished(t->tid, r);""")
    replace("process.cpp", "  InitDispatch();\n  InitKernel32State();", """  InitDispatch();
  if (game.static_startup) {
    if (!p.x64 || !HasLinkedTarget(p.img.entry)) FatalF("static profile requires a linked x64 PE entry");
    StartupCallbacks(p.img, game.exe_name.c_str());
    BindStaticImports(p.img);
    for (const Module& m : p.modules) {
      StartupCallbacks(m.img, m.name.c_str());
      BindStaticImports(m.img);
    }
  }
  InitKernel32State();""")
    replace("process.cpp", "    Wr32(m.img.tls.index_va, uint32_t(m.tls_index));", """    if (Game().static_startup && (m.tls_index >= int(kTlsArraySlots) ||
        !IsVirtualImageRange(m.img, m.img.tls.index_va, 4)))
      FatalF("invalid TLS index for %s", m.name.c_str());
    Wr32(m.img.tls.index_va, uint32_t(m.tls_index));""")
    replace("process.cpp", "    Wr32(p.img.tls.index_va, 0);", """    if (game.static_startup && !IsVirtualImageRange(p.img, p.img.tls.index_va, 4))
      FatalF("invalid TLS index for %s", game.exe_name.c_str());
    Wr32(p.img.tls.index_va, 0);""")
    replace("process.cpp", "  StartWatchdog();", """#if !defined(POCKET_PROCESS_IOS)
  StartWatchdog();
#endif""")
    replace("process.cpp", "  if (!p.mem.Reserve(p.x64 ? kArenaBits64 : 32)) FatalF(\"cannot reserve the guest arena\");",
            """  const unsigned arena_bits = p.x64 ? kArenaBits64 : 32;
  if (!p.mem.Reserve(arena_bits)) FatalF("cannot reserve the %u-bit guest arena", arena_bits);
  if (game.static_startup)
    StaticProcessLog("PL_ARENA %llu %zu\\n", (unsigned long long)p.mem.size(), p.mem.host_page_size());""")
    replace("process.cpp", "p.img.Load(exe_path, p.mem, &err, 0, hle::ImportThunk)",
            "p.img.Load(exe_path, p.mem, &err, game.exe_base, hle::ImportThunk)")
    replace("process.cpp", "  InstallSignalStack();\n  RegisterGuestHostThread(\"guest\", t->tid);",
            """#if !defined(POCKET_PROCESS_IOS)
  InstallSignalStack();
  RegisterGuestHostThread("guest", t->tid);
#endif""")
    replace("process.cpp", "namespace {\nThread* g_main_thread", "#if !defined(POCKET_PROCESS_IOS)\nnamespace {\nThread* g_main_thread")
    replace("process.cpp", "  return g_main_exit;\n}", "  return g_main_exit;\n}\n#endif")
    replace("process.cpp", "  return int(RunOnMainThread(main, p.img.entry));", """#if defined(POCKET_PROCESS_IOS)
  return int(RunGuestThread(main, p.img.entry, nullptr));
#else
  return int(RunOnMainThread(main, p.img.entry));
#endif""")
    replace("hle/kernel32_sync.cpp", """HLE("kernel32.dll", CreateThread, 6) {
  uint32_t tid;""", """HLE64("kernel32.dll", CreateThread, 6) {
  if (g_proc->x64 && (!HasLinkedTarget(Arg(c, 2)) || Game().reject_worker)) {
    StaticProcessLog("PL_THREAD rejected target %llx\\n", (unsigned long long)Arg(c, 2));
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  uint32_t tid;""")
    replace("hle/kernel32_sync.cpp", """HLE("kernel32.dll", ExitThread, 1) {""", """HLE64("kernel32.dll", GetExitCodeThread, 2) {
  GuestSyncPoint sync;
  auto thread = std::dynamic_pointer_cast<ThreadObject>(GetHandle(uint32_t(Arg(c, 0))));
  if (!thread) {
    SetLastError(kErrorInvalidHandle);
    return 0;
  }
  if (!Arg(c, 1)) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  std::lock_guard<std::mutex> lock(g_wait_mu);
  Wr32(Arg(c, 1), thread->finished ? thread->exit_code : 259);
  return 1;
}

HLE64("kernel32.dll", ExitThread, 1) {""")
    replace("hle/kernel32.cpp", 'HLE64("kernel32.dll", ExitProcess, 1) {\n  uint32_t code = uint32_t(Arg(c, 0));',
            'HLE64("kernel32.dll", ExitProcess, 1) {\n  uint32_t code = uint32_t(Arg(c, 0));\n  if (Game().static_startup) throw StaticProcessExit{code};')
    replace("hle/kernel32.cpp", '''HLE("kernel32.dll", VirtualProtect, 4) {
  uint32_t addr = Arg(c, 0), size = Arg(c, 1), prot = Arg(c, 2),
           old = Arg(c, 3);
  if (old) Wr32(old, ProtToWin(g_proc->mem.QueryProt(addr)));
  return g_proc->mem.Protect(addr, size, ProtFromWin(prot)) ? 1 : 0;
}''', '''HLE64("kernel32.dll", VirtualProtect, 4) {
  const gaddr addr = Arg(c, 0), old = Arg(c, 3);
  const uint64_t size = Arg(c, 1);
  const uint32_t prot = uint32_t(Arg(c, 2));
  const uint32_t previous = ProtToWin(g_proc->mem.QueryProt(addr));
  if (!old || !size || !g_proc->mem.Protect(addr, size, ProtFromWin(prot))) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  // Guest protection bookkeeping only. Guest memory remains non-executable on the host.
  Wr32(old, previous);
  return 1;
}''')
    replace("hle/kernel32.cpp", 'HLE("kernel32.dll", Sleep, 1)', 'HLE64("kernel32.dll", Sleep, 1)')
    replace("hle/kernel32.cpp", "std::chrono::milliseconds(Arg(c, 0))",
            "std::chrono::milliseconds(uint32_t(Arg(c, 0)))")
    replace("hle/ucrt.cpp", "[[noreturn]] void ExitNow(uint32_t code) {",
            "[[noreturn]] void ExitNow(uint32_t code) {\n  if (Game().static_startup) throw StaticProcessExit{code};")
    replace("hle/ucrt.cpp", 'HLE64("ucrtbase.dll", __p__commode, kCdecl) { return G().commode; }',
            '''HLE64("ucrtbase.dll", __p__commode, kCdecl) { return G().commode; }
HLE64("ucrtbase.dll", __p__fmode, kCdecl) { return G().fmode; }
HLE64("ucrtbase.dll", __p__environ, kCdecl) { return G().environ; }
HLE64("ucrtbase.dll", strlen, kCdecl) { return GStr(Arg(c, 0)).size(); }
HLE64("ucrtbase.dll", abort, kCdecl) { FatalF("guest CRT called abort"); }
HLE64("ucrtbase.dll", _set_invalid_parameter_handler, kCdecl) {
  static std::atomic<gaddr> previous{0};
  const gaddr handler = Arg(c, 0);
  if (handler && !HasLinkedTarget(handler))
    FatalF("invalid parameter handler %llx is not linked", (unsigned long long)handler);
  return previous.exchange(handler);
}''')
    replace("hle/ucrt_stdio.cpp", "#include <cstring>", """#include <cstring>
#include <cstdlib>
#if defined(POCKET_PROCESS_IOS)
#include <unistd.h>
#endif""")
    replace("hle/ucrt_stdio.cpp", '  Stream& st = Must(Arg(c, 1), "fprintf");\n'
            '  std::string s = Format(GStr(Arg(c, 2)), Args{Arg(c, 4)}, opt & kThreeDigitExponents);',
            '''  Stream& st = Must(Arg(c, 1), "fprintf");
  std::string s = Format(GStr(Arg(c, 2)), Args{Arg(c, 4)}, opt & kThreeDigitExponents);
  if ((st.f == stdout || st.f == stderr) && Game().process_output)
    Game().process_output(Game().output_context, s.data(), s.size());''')
    replace("hle/ucrt_stdio.cpp", 'HLE64("ucrtbase.dll", ferror, kCdecl)',
            '''HLE64("ucrtbase.dll", feof, kCdecl) {
  std::lock_guard<std::recursive_mutex> lock(g_streams_mu);
  return std::feof(Must(Arg(c, 0), "feof").f) != 0;
}

HLE64("ucrtbase.dll", ferror, kCdecl)''')
    replace("hle/ucrt_stdio.cpp", 'HLE64("ucrtbase.dll", fopen, kCdecl)',
            '''HLE64("ucrtbase.dll", tmpfile, kCdecl) {
#if defined(POCKET_PROCESS_IOS)
  const char* directory = std::getenv("TMPDIR");
  if (!directory || !*directory) FatalF("sandbox temporary directory is unavailable");
  std::string path = std::string(directory) + "/pocket-fixture-XXXXXX";
  int fd = mkstemp(path.data());
  if (fd < 0) return 0;
  if (unlink(path.c_str()) != 0) {
    close(fd);
    return 0;
  }
  FILE* file = fdopen(fd, "w+b");
  if (!file) close(fd);
#else
  FILE* file = std::tmpfile();
#endif
  return file ? NewStream(file, false, true) : 0;
}

HLE64("ucrtbase.dll", puts, kCdecl) {
  const std::string line = GStr(Arg(c, 0)) + "\\n";
  if (Game().process_output) Game().process_output(Game().output_context, line.data(), line.size());
  Stream& output = Must(StdStream(1), "puts");
  return Write(output, line.data(), line.size()) == line.size() ? 0 : uint32_t(-1);
}

HLE64("ucrtbase.dll", fopen, kCdecl)''')
    apply_restart(replace)
    apply_services(replace)
    apply_image(replace)
    apply_threads(replace)
    apply_diagnostics(replace)
    cmake = source / "CMakeLists.txt"
    text = cmake.read_text(encoding="utf-8")
    coremath = "include(cmake/coremath.cmake)  # defines target `coremath`"
    if text.count(coremath) != 1:
        raise ValueError("the upstream CORE-MATH build hook differs from the reviewed source")
    changes[cmake] = text.replace(coremath, "if(NOT TARGET coremath)\n  " + coremath + "\nendif()")
    for path, content in changes.items():
        path.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    apply(parser.parse_args().source.resolve())
