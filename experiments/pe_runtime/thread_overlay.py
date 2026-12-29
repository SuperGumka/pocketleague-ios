"""Extend synchronization and bound the table-based unwind API inputs."""


def apply_threads(replace):
    replace("hle/kernel32_sync.cpp", 'HLE("kernel32.dll", CreateMutexA, 3) {', 'uint64_t CreateGuestMutex(const Ctx& c, bool wide) {')
    replace("hle/kernel32_sync.cpp", "  uint32_t h = CreateNamed(NameOf(Arg(c, 2)), [] {\n    return std::make_shared<MutexObject>();", "  uint32_t h = CreateNamed(NameOf(Arg(c, 2), wide), [] {\n    return std::make_shared<MutexObject>();")
    replace("hle/kernel32_sync.cpp", "  if (own) {\n    auto m = std::dynamic_pointer_cast<MutexObject>(GetHandle(h));", "  if (h && own) {\n    auto m = std::dynamic_pointer_cast<MutexObject>(GetHandle(h));")
    replace("hle/kernel32_sync.cpp", "// OpenMutexA/OpenFileMappingA(access, inherit, name)", """HLE64("kernel32.dll", CreateMutexA, 3) { return CreateGuestMutex(c, false); }
HLE64("kernel32.dll", CreateMutexW, 3) { return CreateGuestMutex(c, true); }

// OpenMutexA/OpenFileMappingA(access, inherit, name)""")
    replace("hle/kernel32_sync.cpp", 'HLE("kernel32.dll", ReleaseMutex, 1) {', 'HLE64("kernel32.dll", ReleaseMutex, 1) {')
    replace("hle/kernel32_sync.cpp", """  if (!m) return 0;
  {
    std::lock_guard<std::mutex> l(g_wait_mu);
    if (m->owner != CurrentThread()->tid) return 0;""", """  if (!m) { SetLastError(kErrorInvalidHandle); return 0; }
  {
    std::lock_guard<std::mutex> l(g_wait_mu);
    if (m->owner != CurrentThread()->tid) { SetLastError(288); return 0; }  // ERROR_NOT_OWNER""")
    replace("hle/kernel32_sync.cpp", "// ---- mutexes ----------------------------------------------------------------", """HLE64("kernel32.dll", InitOnceExecuteOnce, 4) {
  GuestSyncPoint sync;
  const gaddr once = Arg(c, 0), callback = Arg(c, 1), parameter = Arg(c, 2), output = Arg(c, 3);
  if ((once & 7) || !GuestRange(once, 8, Prot::RW) || !HasLinkedTarget(callback) ||
      (output && !GuestRange(output, 8, Prot::W))) { SetLastError(kErrorInvalidParameter); return 0; }
  std::unique_lock<std::mutex> lock(g_wait_mu);
  g_wait_cv.wait(lock, [&] { return Rd64(once) != 1; });
  const gaddr state = Rd64(once);
  if ((state & 3) == 2) {
    if (output) Wr64(output, state & ~3ull);
    return 1;
  }
  if (state) { SetLastError(kErrorInvalidParameter); return 0; }
  Wr64(once, 1);
  lock.unlock();
  gaddr completed = 0;
  struct Publish {
    gaddr once;
    gaddr& completed;
    ~Publish() {
      std::lock_guard<std::mutex> guard(g_wait_mu);
      Wr64(once, completed);
      g_wait_cv.notify_all();
    }
  } publish{once, completed};
  const gaddr context = HeapAllocProcess(8, true);
  if (!context) { SetLastError(kErrorNotEnoughMemory); return 0; }
  struct FreeContext { gaddr address; ~FreeContext() { HeapFreeProcess(address); } } free_context{context};
  if (!CallGuest(c, callback, {once, parameter, context})) return 0;
  const gaddr value = Rd64(context);
  if (value & 3) { SetLastError(kErrorInvalidParameter); return 0; }
  if (output) Wr64(output, value);
  completed = value | 2;
  return 1;
}

// ---- mutexes ----------------------------------------------------------------""")
    replace("hle/seh64.cpp", "  WriteContext(Arg(c, 0), AtReturn(c), c);", """  if (!GuestRange(Arg(c, 0), kContextSize, Prot::W)) FatalF("RtlCaptureContext requires a writable guest CONTEXT");
  WriteContext(Arg(c, 0), AtReturn(c), c);""")
    replace("hle/seh64.cpp", "  if (fn && Arg(c, 1)) Wr64(Arg(c, 1), img->image_base);", """  if (fn && Arg(c, 1)) {
    if (!GuestRange(Arg(c, 1), 8, Prot::W)) FatalF("RtlLookupFunctionEntry requires a writable image-base output");
    Wr64(Arg(c, 1), img->image_base);
  }""")
    replace("hle/seh64.cpp", "  unwind::Regs r = ReadContext(ctx);\n  r.rip = Arg(c, 2);", """  const auto* owner = ImageAt(Arg(c, 2));
  if (Arg(c, 0) > 2 || !owner || image != owner->image_base || !fn || unwind::Lookup(*owner, Arg(c, 2)) != fn ||
      !GuestRange(ctx, kContextSize, Prot::RW) || (Arg(c, 5) && !GuestRange(Arg(c, 5), 8, Prot::W)) ||
      (Arg(c, 6) && !GuestRange(Arg(c, 6), 8, Prot::W)) || Arg(c, 7))
    FatalF("RtlVirtualUnwind arguments fall outside the linked guest unwind profile");
  unwind::Regs r = ReadContext(ctx);
  r.rip = Arg(c, 2);""")
    replace("hle/kernel32_seh.cpp", "    uint64_t params[15] = {};\n    for (uint32_t i = 0; i < std::min<uint32_t>(n, 15); i++)", """    uint64_t params[15] = {};
    n = std::min<uint32_t>(n, 15);
    if (n && !GuestRange(args, 8u * n, Prot::R)) FatalF("RaiseException argument array is inaccessible");
    for (uint32_t i = 0; i < n; i++)""")
    replace("hle/hle.cpp", "  if (gaddr data = DataAddress(n, name)) return data;", """  if (n == "ntdll.dll" && (name == "RtlCaptureContext" || name == "RtlLookupFunctionEntry" || name == "RtlVirtualUnwind"))
    n = "kernel32.dll";
  if ((n == "ntdll.dll" || n == "ucrtbase.dll") && name == "__C_specific_handler") n = "vcruntime140.dll";
  if (gaddr data = DataAddress(n, name)) return data;""")
    replace("hle/ucrt.cpp", 'HLE64("ucrtbase.dll", iscntrl, kCdecl)', """HLE64("ucrtbase.dll", wcscmp, kCdecl) {
  gaddr left = Arg(c, 0), right = Arg(c, 1);
  for (;;) {
    if (!GuestRange(left, 2, Prot::R) || !GuestRange(right, 2, Prot::R))
      FatalF("wcscmp reached an inaccessible Win64 UTF-16 string");
    const uint16_t a = Rd16(left), b = Rd16(right);
    if (a != b) return uint32_t(a < b ? -1 : 1);
    if (!a) return 0;
    left += 2;
    right += 2;
  }
}

HLE64("ucrtbase.dll", iscntrl, kCdecl)""")
