"""Expand the audited compact runtime's module, memory, and environment APIs."""


def apply_services(replace):
    replace("runtime.h", "void StaticProcessLog(const char* fmt, ...);", """void StaticProcessLog(const char* fmt, ...);
bool GuestRange(gaddr address, uint64_t size, Prot required);
gaddr LoadSignedModule(Module& module);
bool FreeSignedModule(Module& module);
std::recursive_mutex& GuestLoaderMutex();""")
    replace("runtime.h", "#include <functional>", "#include <functional>\n#include <mutex>")
    replace("runtime.h", "  bool stale = false;", "  bool pinned = false, startup_reference = false;\n  bool stale = false;")
    replace("process.cpp", "void StaticProcessLog(const char* fmt, ...)", """bool GuestRange(gaddr address, uint64_t size, Prot required) {
  if (!g_proc || !address || !size || address >= g_proc->mem.size() || size > g_proc->mem.size() - address)
    return false;
  constexpr auto page = GuestMemory::kPageSize;
  for (gaddr at = address & ~(page - 1ull); at < address + size; at += page) {
    if ((unsigned(g_proc->mem.QueryProt(at)) & unsigned(required)) != unsigned(required)) return false;
  }
  return true;
}

void StaticProcessLog(const char* fmt, ...)""")
    replace("process.cpp", "  attached.push_back(&m);", "  m.startup_reference = true;\n  attached.push_back(&m);")
    replace("process.cpp", "Thread* CreateGuestThread(uint64_t stack_size) {", """std::recursive_mutex& GuestLoaderMutex() { return startup_mu; }

gaddr LoadSignedModule(Module& module) {
  if (module.refs == INT32_MAX) { hle::SetLastError(8); return 0; }
  if (module.refs) { ++module.refs; return module.img.image_base; }
  // Late attach is allowed for independent, prelinked modules without a TLS template.
  // The EXE and its startup dependencies retain their existing static TLS path.
  if (module.img.has_tls) {
    StaticProcessLog("PL_UNSUPPORTED loader %s late_static_tls\\n", module.name.c_str());
    hle::SetLastError(50);
    return 0;
  }
  for (const auto& imp : module.img.imports) {
    if (StaticModule(imp.dll)) {
      StaticProcessLog("PL_UNSUPPORTED loader %s late_packaged_dependency\\n", module.name.c_str());
      hle::SetLastError(50);
      return 0;
    }
  }
  if (module.stale) MapModule(module);
  module.refs = 1;
  module.stale = true;
  if (!NotifyModule(*CurrentThread(), module, 1, 0)) {
    NotifyModule(*CurrentThread(), module, 0, 0);
    module.refs = 0;
    hle::SetLastError(1114);
    return 0;
  }
  attached.push_back(&module);
  return module.img.image_base;
}

bool FreeSignedModule(Module& module) {
  if (module.refs <= int(module.startup_reference)) return true;
  if (--module.refs == 0) {
    if (module.pinned) { module.refs = 1; return true; }
    NotifyModule(*CurrentThread(), module, 0, 0);
    std::erase(attached, &module);
  }
  return true;
}

Thread* CreateGuestThread(uint64_t stack_size) {""")
    replace("hle/kernel32.cpp", "std::recursive_mutex g_loader_mu;", "std::recursive_mutex& g_loader_mu = GuestLoaderMutex();")
    replace("hle/kernel32.cpp", "  if (Module* m = LiftedDll(n)) {\n    std::lock_guard<std::recursive_mutex> l(g_loader_mu);\n    if (m->refs++)", """  if (Module* m = LiftedDll(n)) {
    std::lock_guard<std::recursive_mutex> l(g_loader_mu);
    if (Game().static_startup) return LoadSignedModule(*m);
    if (m->refs++)""")
    replace("hle/kernel32.cpp", '  return LoadModule(c, "LoadLibraryExW", Narrow(GWStr(Arg(c, 0))));', """  if (Game().static_startup && (Arg(c, 1) || Arg(c, 2))) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  return LoadModule(c, "LoadLibraryExW", Narrow(GWStr(Arg(c, 0))));""")
    replace("hle/kernel32.cpp", '  if (Module* m = LoadedDllAt(Arg(c, 0)); m && --m->refs == 0)', """  if (Game().static_startup) {
    if (Module* m = LoadedDllAt(Arg(c, 0))) return FreeSignedModule(*m);
    if (IsModuleHandle(Arg(c, 0)) || Arg(c, 0) == g_proc->img.image_base) return 1;
    SetLastError(kErrorInvalidHandle);
    return 0;
  }
  if (Module* m = LoadedDllAt(Arg(c, 0)); m && --m->refs == 0)""")
    replace("hle/kernel32.cpp", 'HLE64("kernel32.dll", GetModuleFileNameA, 3) {', """HLE64("kernel32.dll", GetModuleHandleExW, 3) {
  constexpr uint32_t pin = 1, unchanged = 2, from_address = 4;
  const uint32_t flags = Arg(c, 0);
  const gaddr selector = Arg(c, 1), out = Arg(c, 2);
  if (!GuestRange(out, 8, Prot::W)) { SetLastError(kErrorInvalidParameter); return 0; }
  Wr64(out, 0);
  if ((flags & ~(pin | unchanged | from_address)) || ((flags & pin) && (flags & unchanged))) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  std::lock_guard<std::recursive_mutex> lock(g_loader_mu);
  gaddr base = 0;
  if (flags & from_address) {
    if (const auto* image = ImageAt(selector)) base = image->image_base;
    if (base != g_proc->img.image_base && !LoadedDllAt(base)) base = 0;
  } else base = ModuleHandleOf(selector, true);
  if (!base) { SetLastError(kErrorModNotFound); return 0; }
  if (Module* m = LoadedDllAt(base); m && !(flags & unchanged)) {
    if (flags & pin) m->pinned = true;
    else {
      if (m->refs == INT32_MAX) { SetLastError(kErrorNotEnoughMemory); return 0; }
      ++m->refs;
    }
  }
  Wr64(out, base);
  return 1;
}

std::string ModuleGuestPath(gaddr module) {
  if (!module || module == g_proc->img.image_base) return GuestExePath();
  std::lock_guard<std::recursive_mutex> lock(g_loader_mu);
  if (Module* m = LoadedDllAt(module))
    return GuestGameDir() + "\\\\" + Game().lifted_dlls[size_t(m - g_proc->modules.data())].name;
  return {};
}

HLE64("kernel32.dll", GetModuleFileNameW, 3) {
  const gaddr buffer = Arg(c, 1);
  const uint32_t capacity = Arg(c, 2);
  if (!capacity) { SetLastError(kErrorInsufficientBuffer); return 0; }
  const auto path = Widen(ModuleGuestPath(Arg(c, 0)));
  if (path.empty()) { SetLastError(kErrorModNotFound); return 0; }
  const size_t count = std::min<size_t>(path.size(), capacity - 1);
  if (!GuestRange(buffer, (count + 1) * 2, Prot::W)) { SetLastError(kErrorInvalidParameter); return 0; }
  std::memcpy(GPtr(buffer), path.data(), count * 2);
  Wr16(buffer + count * 2, 0);
  if (count < path.size()) { SetLastError(kErrorInsufficientBuffer); return capacity; }
  return count;
}

HLE64("kernel32.dll", GetModuleFileNameA, 3) {""")
    replace("hle/kernel32.cpp", "        if (name < 0x10000 ? e.ordinal == name : e.name == n) return e.va;", """        if (name < 0x10000 ? e.ordinal == name : e.name == n) {
          if (!Game().static_startup || HasLinkedTarget(e.va)) return e.va;
          break;
        }""")
    replace("hle/kernel32.cpp", '  return Rd32(CurrentThread()->teb + 0x34);', '  return Rd32(CurrentThread()->teb + (g_proc->x64 ? 0x68 : 0x34));')
    replace("hle/hle.h", 'gaddr ModuleHandle(const std::string& dll);', 'gaddr ModuleHandle(const std::string& dll);\nbool IsModuleHandle(gaddr handle);')
    replace("hle/hle.cpp", 'gaddr ProcAddress(gaddr hmodule, const std::string& name) {', """bool IsModuleHandle(gaddr handle) {
  if (handle < ModuleRegion() || (handle - ModuleRegion()) % 0x10000) return false;
  const auto index = (handle - ModuleRegion()) / 0x10000;
  const auto& names = KnownDlls();
  return index < names.size() && ModuleHandle(names[index]) == handle;
}

gaddr ProcAddress(gaddr hmodule, const std::string& name) {""")
    replace("hle/hle.cpp", '  if (hmodule < ModuleRegion() || idx >= k.size()) return 0;', '  if (!IsModuleHandle(hmodule) || idx >= k.size()) return 0;')
    replace("hle/hle.cpp", '    if (ex != DeclaredExports().end() && ex->second.count(name))', '    if (!Game().static_startup && ex != DeclaredExports().end() && ex->second.count(name))')
    replace("hle/hle.cpp", '  if (it == k.end()) return 0;\n  return ModuleRegion()', """  if (it == k.end()) return 0;
  if (Game().static_startup) {
    const auto first = Registry().lower_bound({n, ""});
    if (first == Registry().end() || first->first.first != n) return 0;
  }
  return ModuleRegion()""")
    replace("hle/kernel32.cpp", 'HLE("kernel32.dll", GetEnvironmentStringsW, 0)', 'HLE64("kernel32.dll", GetEnvironmentStringsW, 0)')
    replace("hle/kernel32.cpp", 'HLE("kernel32.dll", FreeEnvironmentStringsW, 1) { return 1; }', """HLE64("kernel32.dll", FreeEnvironmentStringsW, 1) {
  // The compact process owns its environment snapshots until reclaim.
  if (!Arg(c, 0)) { SetLastError(kErrorInvalidParameter); return 0; }
  return 1;
}""")
    replace("hle/kernel32.cpp", 'HLE("kernel32.dll", GetEnvironmentVariableA, 3) {', 'HLE64("kernel32.dll", GetEnvironmentVariableA, 3) {')
    replace("hle/kernel32.cpp", '  uint32_t buf = Arg(c, 1), size = Arg(c, 2);\n  const char* env', '  const gaddr buf = Arg(c, 1);\n  const uint32_t size = Arg(c, 2);\n  const char* env')
    replace("hle/kernel32.cpp", '      return CopyOut(buf, size, kv.substr(key.size()));', """      {
        const auto value = kv.substr(key.size());
        if (size <= value.size()) return value.size() + 1;
        if (!GuestRange(buf, value.size() + 1, Prot::W)) { SetLastError(kErrorInvalidParameter); return 0; }
        PutStr(buf, value);
        if (value.empty()) SetLastError(0);
        return value.size();
      }""")
    replace("hle/kernel32.cpp", '// value null: delete the variable.', """HLE64("kernel32.dll", GetEnvironmentVariableW, 3) {
  const auto key = Lower(Narrow(GWStr(Arg(c, 0)))) + "=";
  const gaddr buffer = Arg(c, 1);
  const uint32_t capacity = Arg(c, 2);
  for (const auto& variable : EnvironmentVars()) {
    if (Lower(variable.substr(0, key.size())) != key) continue;
    const auto value = Widen(variable.substr(key.size()));
    if (capacity <= value.size()) return value.size() + 1;
    if (!GuestRange(buffer, (value.size() + 1) * 2, Prot::W)) { SetLastError(kErrorInvalidParameter); return 0; }
    std::memcpy(GPtr(buffer), value.data(), value.size() * 2);
    Wr16(buffer + value.size() * 2, 0);
    if (value.empty()) SetLastError(0);
    return value.size();
  }
  SetLastError(kErrorEnvVarNotFound);
  return 0;
}

// value null: delete the variable.""")
    for api in ("SetEnvironmentVariableA", "SetEnvironmentVariableW", "HeapCreate", "HeapDestroy", "HeapSize"):
        replace("hle/kernel32.cpp", f'HLE("kernel32.dll", {api},', f'HLE64("kernel32.dll", {api},')
    replace("hle/kernel32.cpp", '  return g_heaps.erase(Arg(c, 0)) ? 1 : 0;', """  if (g_process_heap && Arg(c, 0) == g_process_heap->handle()) { SetLastError(kErrorInvalidHandle); return 0; }
  if (!g_heaps.erase(Arg(c, 0))) { SetLastError(kErrorInvalidHandle); return 0; }
  return 1;""")
    replace("hle/kernel32.cpp", '  return h ? h->Size(Arg(c, 2)) : 0xFFFFFFFF;', '  return h ? h->Size(Arg(c, 2)) : HandleRet(0xFFFFFFFF);')
    replace("hle/kernel32.cpp", 'HLE("kernel32.dll", GetTickCount, 0) { return TickCount(); }', """HLE64("kernel32.dll", GetTickCount, 0) { return TickCount(); }
HLE64("kernel32.dll", GetTickCount64, 0) { return PerfCounter() / 10000; }""")
    replace("hle/kernel32_file.cpp", 'HLE("kernel32.dll", GetCurrentDirectoryA, 2) {', """uint64_t CopyPathW(const std::u16string& path, gaddr buffer, uint32_t capacity) {
  if (capacity <= path.size()) return path.size() + 1;
  const size_t bytes = path.size() * 2;
  if (!GuestRange(buffer, bytes + 2, Prot::W)) { SetLastError(kErrorInvalidParameter); return 0; }
  std::memcpy(GPtr(buffer), path.data(), bytes);
  Wr16(buffer + bytes, 0);
  return path.size();
}

HLE64("kernel32.dll", GetCurrentDirectoryW, 2) {
  return CopyPathW(Widen(GuestCurrentDir()), Arg(c, 1), Arg(c, 0));
}

HLE64("kernel32.dll", SetCurrentDirectoryW, 1) {
  if (!Arg(c, 0)) { SetLastError(kErrorInvalidParameter); return 0; }
  const auto name = WidePath(Arg(c, 0));
  if (name.empty()) { SetLastError(kErrorPathNotFound); return 0; }
  const auto guest = AbsGuest(name);
  struct stat info{};
  if (stat(HostPath(guest).c_str(), &info) != 0 || !S_ISDIR(info.st_mode)) {
    SetLastError(kErrorPathNotFound);
    return 0;
  }
  std::lock_guard<std::mutex> lock(g_cwd_mu);
  g_cwd = guest;
  return 1;
}

HLE64("kernel32.dll", GetFullPathNameW, 4) {
  const gaddr buffer = Arg(c, 2), file_part = Arg(c, 3);
  if (!Arg(c, 0) || (file_part && !GuestRange(file_part, 8, Prot::W))) { SetLastError(kErrorInvalidParameter); return 0; }
  const auto name = WidePath(Arg(c, 0));
  if (name.empty()) { SetLastError(kErrorInvalidParameter); return 0; }
  auto full = Widen(AbsGuest(name));
  if (!full.empty() && (name.back() == '/' || name.back() == '\\\\') && full.back() != u'\\\\') full.push_back(u'\\\\');
  const auto count = CopyPathW(full, buffer, Arg(c, 1));
  if (count && count == full.size() && file_part) {
    const auto slash = full.find_last_of(u'\\\\');
    Wr64(file_part, slash == std::u16string::npos || slash + 1 == full.size() ? 0 : buffer + 2 * (slash + 1));
  }
  return count;
}

HLE64("kernel32.dll", GetTempPathW, 2) {
  MakeDirs(UserDataRoot() + "/TEMP");
  return CopyPathW(u"C:\\\\TEMP\\\\", Arg(c, 1), Arg(c, 0));
}

HLE("kernel32.dll", GetCurrentDirectoryA, 2) {""")
    apply_virtual_memory(replace)


def apply_virtual_memory(replace):
    replace("guest_alloc.h", "#include <mutex>", "#include <mutex>\n#include <set>")
    replace("guest_alloc.h", "  mutable std::recursive_mutex mu_;", "  std::set<uint64_t> pinned_;\n  mutable std::recursive_mutex mu_;")
    replace("guest_alloc.cpp", "  regions_[va] = size;\n}", "  regions_[va] = size;\n  pinned_.insert(va);\n}")
    replace("guest_alloc.cpp", "  if (!size) return 0;\n  size = RoundUp(size, kPage);", "  if (!size || hi_ <= lo_ || size > hi_ - lo_) return 0;\n  size = RoundUp(size, kPage);")
    replace("guest_alloc.cpp", "    if (base < lo_ || uint64_t(base) + size > hi_) return false;", "    if (base < lo_ || base >= hi_ || size > hi_ - base) return false;")
    replace("guest_alloc.cpp", "  if (!FindLocked(va, &r) || uint64_t(va) + size > uint64_t(r.base) + r.size)", "  if (!size || !FindLocked(va, &r) || pinned_.contains(r.base) || size > r.size - (va - r.base))")
    replace("guest_alloc.cpp", "    if (mem_->IsCommitted(p))\n      mem_->Protect(p, kPage, prot);\n    else\n      mem_->Commit(p, kPage, prot);", "    if (!mem_->IsCommitted(p) && !mem_->Commit(p, kPage, prot)) return false;")
    replace("guest_alloc.cpp", "  if (!FindLocked(va, &r)) return false;\n  mem_->Decommit(va, size);", """  if (!FindLocked(va, &r) || pinned_.contains(r.base)) return false;
  if (!size && va == r.base) size = r.size;
  if (!size || size > r.size - (va - r.base)) return false;
  mem_->Decommit(va, size);""")
    replace("guest_alloc.cpp", "  if (it == regions_.end()) return false;", "  if (it == regions_.end() || pinned_.contains(base)) return false;")
    replace("hle/kernel32.cpp", 'HLE64("kernel32.dll", VirtualAlloc, 4) {', """bool PrivatePageProtection(uint32_t value) {
  return value == 1 || value == 2 || value == 4 || value == 0x10 || value == 0x20 || value == 0x40;
}

HLE64("kernel32.dll", VirtualAlloc, 4) {""")
    replace("hle/kernel32.cpp", "  GuestAllocator& vm = g_proc->vm;\n  // MEM_COMMIT", """  GuestAllocator& vm = g_proc->vm;
  if (!size || (type & ~(kMemCommit | kMemReserve | kMemTopDown)) || !PrivatePageProtection(prot)) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  if (size > g_proc->mem.size() || addr >= g_proc->mem.size()) {
    SetLastError(addr ? kErrorInvalidAddress : kErrorNotEnoughMemory);
    return 0;
  }
  // MEM_COMMIT""")
    replace("hle/kernel32.cpp", "    if (type & kMemCommit) vm.Commit(base, size, ProtFromWin(prot));\n    return addr ? addr & ~gaddr(0xFFF) : base;", """    if ((type & kMemCommit) && !vm.Commit(base, size + (addr ? addr - base : 0), ProtFromWin(prot))) {
      vm.Release(base);
      SetLastError(kErrorNotEnoughMemory);
      return 0;
    }
    return base;""")
    replace("hle/kernel32.cpp", "  if (type & kMemRelease) return g_proc->vm.Release(addr) ? 1 : 0;\n  if (type & kMemDecommit) return g_proc->vm.Decommit(addr, size) ? 1 : 0;\n  return 0;", """  if ((type != kMemRelease && type != kMemDecommit) || (type == kMemRelease && size)) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  const bool freed = type == kMemRelease ? g_proc->vm.Release(addr) : g_proc->vm.Decommit(addr, size);
  if (!freed) SetLastError(kErrorInvalidAddress);
  return freed;""")
    replace("hle/kernel32.cpp", "  if (!old || !size || !g_proc->mem.Protect(addr, size, ProtFromWin(prot))) {", """  if (!GuestRange(old, 4, Prot::W) || !size || !PrivatePageProtection(prot)) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  GuestAllocator::Region region{};
  if (!g_proc->vm.Find(addr, &region) || size > region.size - (addr - region.base) ||
      !g_proc->mem.Protect(addr, size, ProtFromWin(prot))) {""")
    replace("hle/kernel32.cpp", '  uint32_t r = QueryMemory(Arg(c, 0), Arg(c, 1));', """  if (Arg(c, 0) >= g_proc->mem.size() || !GuestRange(Arg(c, 1), g_proc->x64 ? 48 : 28, Prot::W)) {
    SetLastError(kErrorInvalidParameter);
    return 0;
  }
  uint32_t r = QueryMemory(Arg(c, 0), Arg(c, 1));""")
