"""Reset the bounded static profile's process-owned state after workers finish."""


def apply_restart(replace):
    replace("hle/kernel32.cpp", 'HLE("kernel32.dll", HeapReAlloc, 4)', 'HLE64("kernel32.dll", HeapReAlloc, 4)')
    replace("runtime.h", "  bool reject_worker = false;", """  bool reject_worker = false;
  bool restartable = false;""")
    replace("runtime.h", "  std::atomic<uint32_t> next_tid{0x100};", """  std::atomic<uint32_t> next_tid{0x100};
  gaddr crt_argv_block = 0, crt_atexit = 0, crt_locale = 0;
  std::atomic<gaddr> crt_invalid_parameter{0};""")
    replace("runtime.h", "  std::vector<gaddr> startup_tls;", """  std::vector<gaddr> startup_tls;
  gaddr crt_errno = 0, crt_tm = 0, crt_time_text = 0, crt_token = 0, crt_eh_slots = 0;
  uint32_t crt_rand_seed = 1;""")
    replace("runtime.h", "bool HasLinkedTarget(gaddr target);", """bool HasLinkedTarget(gaddr target);
struct ProcessCleanup {
  uint64_t reserved_bytes{}, guard_bytes{}, committed_bytes{};
  size_t retired_threads{}, retired_modules{}, handles{}, files{}, streams{}, thunks{};
  bool released{};
};
bool WaitForProcessWorkers(unsigned milliseconds);
ProcessCleanup ReclaimProcess();""")
    replace("guest_memory.h", "  bool Reserve(unsigned bits = 32);", """  bool Reserve(unsigned bits = 32);
  uint64_t committed_bytes() const;
  uint64_t mapped_bytes() const { return span_; }
  bool Release();""")
    replace("guest_memory.h", "  uint64_t size_ = 0;", "  uint64_t size_ = 0, span_ = 0;")
    replace("guest_memory.cpp", "  size_ = size;", "  size_ = size;\n  span_ = span;")
    replace("guest_memory.cpp", "void GuestMemory::HostRange(", """uint64_t GuestMemory::committed_bytes() const {
  uint64_t count = 0;
  for (uint8_t page : pages_) if (page & kCommitted) ++count;
  return count * kPageSize;
}

bool GuestMemory::Release() {
  if (base_ && munmap(base_, span_) != 0) return false;
  base_ = nullptr;
  size_ = span_ = 0;
  pages_.clear();
  return true;
}

void GuestMemory::HostRange(""")
    replace("process.cpp", "#include <functional>", "#include <functional>\n#include <chrono>\n#include <condition_variable>")
    replace("process.cpp", "void InitDispatch();", """void InitDispatch();
void ResetDispatch();
void ResetKernel32Heaps();
void ResetKernel32Waits();
void ResetKernel32Handles(size_t& handles, size_t& files);
namespace hle {
size_t ResetProcessThunks();
size_t ResetCrtStreams();
}""")
    replace("process.cpp", "std::mutex g_threads_mu;", """std::mutex g_threads_mu;
std::mutex g_lifecycle_mu;
std::mutex g_workers_mu;
std::condition_variable g_workers_done;
size_t g_host_workers = 0;

struct HostWorkerDone {
  ~HostWorkerDone() {
    std::lock_guard<std::mutex> lock(g_workers_mu);
    --g_host_workers;
    g_workers_done.notify_all();
  }
};""")
    replace("process.cpp", "  if (pthread_create(&th, &attr, fn, arg) != 0) FatalF(\"pthread_create failed\");", """  std::lock_guard<std::mutex> lock(g_workers_mu);
  const int result = pthread_create(&th, &attr, fn, arg);
  if (result != 0) {
    pthread_attr_destroy(&attr);
    FatalF("pthread_create failed");
  }
  ++g_host_workers;""")
    replace("process.cpp", "static void* GuestThreadMain(void* arg) {", "static void* GuestThreadMain(void* arg) {\n  HostWorkerDone finished;")
    replace("process.cpp", "static void* ServiceThreadMain(void* arg) {", "static void* ServiceThreadMain(void* arg) {\n  HostWorkerDone finished;")
    replace("process.cpp", "  g_proc = new Process;", """  {
    std::lock_guard<std::mutex> lock(g_lifecycle_mu);
    if (g_proc) throw std::runtime_error("previous guest process has not been reclaimed");
    g_proc = new Process;
  }""")
    replace("process.cpp", "  StartWatchdog();", "  if (!game.restartable) StartWatchdog();")
    replace("process.cpp", "const PeImage* ImageAt(gaddr va) {", """bool WaitForProcessWorkers(unsigned milliseconds) {
  std::unique_lock<std::mutex> lock(g_workers_mu);
  return g_workers_done.wait_for(lock, std::chrono::milliseconds(milliseconds), [] { return g_host_workers == 0; });
}

ProcessCleanup ReclaimProcess() {
  std::lock_guard<std::mutex> lifecycle(g_lifecycle_mu);
  ProcessCleanup result;
  if (!g_proc || !g_proc->game.restartable || !WaitForProcessWorkers(0)) return result;
  result.reserved_bytes = g_proc->mem.size();
  result.guard_bytes = g_proc->mem.mapped_bytes() - result.reserved_bytes;
  result.committed_bytes = g_proc->mem.committed_bytes();
  result.retired_modules = g_proc->modules.size();
  result.retired_threads = g_threads.size();
  result.streams = hle::ResetCrtStreams();
  ResetKernel32Waits();
  ResetKernel32Handles(result.handles, result.files);
  ResetKernel32Heaps();
  attached.clear();
  g_threads.clear();
  g_next_teb = 0;
  t_current = nullptr;
  result.thunks = hle::ResetProcessThunks();
  ResetDispatch();
  if (!g_proc->mem.Release()) return result;
  delete g_proc;
  g_proc = nullptr;
  g_guest_base = nullptr;
  result.released = true;
  return result;
}

const PeImage* ImageAt(gaddr va) {""")
    replace("dispatch.cpp", "void InitDispatch() {", """void ResetDispatch() {
  g_exe = {};
  g_dlls.clear();
}

void InitDispatch() {""")
    replace("hle/hle.cpp", "gaddr DataAddress(const std::string& dll, const std::string& name) {\n  static std::mutex mu;\n  static std::map<std::pair<std::string, std::string>, gaddr> placed;\n  static gaddr next = 0;", """std::mutex g_data_mu;
std::map<std::pair<std::string, std::string>, gaddr> g_data_placed;
gaddr g_data_next = 0;
gaddr DataAddress(const std::string& dll, const std::string& name) {""")
    replace("hle/hle.cpp", """  std::lock_guard<std::mutex> l(mu);
  gaddr& a = placed[{dll, name}];
  if (a) return a;
  if (!next) next = ThunkBase() + kDataExportOffset;
  a = next;
  next = (next + it->second.size + 15) & ~15ull;
  if (next > ThunkBase() + kThunkRegionSize - 0x1000) FatalF("data export region exhausted");""", """  std::lock_guard<std::mutex> l(g_data_mu);
  gaddr& a = g_data_placed[{dll, name}];
  if (a) return a;
  if (!g_data_next) g_data_next = ThunkBase() + kDataExportOffset;
  a = g_data_next;
  g_data_next = (g_data_next + it->second.size + 15) & ~15ull;
  if (g_data_next > ThunkBase() + kThunkRegionSize - 0x1000) FatalF("data export region exhausted");""")
    replace("hle/hle.cpp", "Registrar::Registrar(", """size_t ResetProcessThunks() {
  std::scoped_lock lock(g_slots_mu, g_data_mu);
  const size_t count = g_slots.size();
  for (size_t idx = 0; idx < count; ++idx) g_slot_table[idx].store(nullptr, std::memory_order_release);
  g_slots.clear();
  g_data_placed.clear();
  g_data_next = 0;
  t_hle_depth = 0;
  return count;
}

Registrar::Registrar(""")
    replace("hle/kernel32.cpp", "}  // namespace hle\n}  // namespace recomp", """}  // namespace hle

void ResetKernel32Heaps() {
  hle::g_tls_used = 0;
  hle::g_cs.clear();
  g_process_heap = nullptr;
  g_heaps.clear();
}

}  // namespace recomp""")
    replace("hle/kernel32_file.cpp", "bool CloseHandleValue(uint32_t h) {", """void ResetKernel32Handles(size_t& handles, size_t& files) {
  handles = g_handles.size();
  for (const auto& entry : g_handles) if (entry.second->type == KObject::Type::File) ++files;
  g_handles.clear();
  g_next_handle = 0x100;
  for (auto& handle : g_std_handles) handle = 0;
  g_cwd.clear();
}

bool CloseHandleValue(uint32_t h) {""")
    replace("hle/kernel32_sync.cpp", """template <typename T>
T& ObjectAt(gaddr va) {
  static std::mutex mu;
  static std::map<gaddr, std::unique_ptr<T>> objs;
  std::lock_guard<std::mutex> l(mu);
  auto& o = objs[va];""", """template <typename T>
struct InstanceObjects {
  inline static std::mutex mutex;
  inline static std::map<gaddr, std::unique_ptr<T>> values;
};

template <typename T>
T& ObjectAt(gaddr va) {
  std::lock_guard<std::mutex> l(InstanceObjects<T>::mutex);
  auto& o = InstanceObjects<T>::values[va];""")
    replace("hle/kernel32_sync.cpp", "void OnGuestThreadFinished(uint32_t tid, uint32_t exit_code) {", """void ResetKernel32Waits() {
  g_named.clear();
  g_thread_objs.clear();
  hle::InstanceObjects<hle::SrwLock>::values.clear();
  hle::InstanceObjects<hle::CondVar>::values.clear();
  hle::g_process_affinity = 0;
  hle::g_views.clear();
}

void OnGuestThreadFinished(uint32_t tid, uint32_t exit_code) {""")
    replace("hle/ucrt_stdio.cpp", "std::map<gaddr, Stream> g_streams;  // by guest FILE*", """std::map<gaddr, Stream> g_streams;  // by guest FILE*
gaddr g_standard_streams[3]{};""")
    replace("hle/ucrt_stdio.cpp", """  static gaddr s[3] = {NewStream(stdin, true, false), NewStream(stdout, true, false),
                       NewStream(stderr, true, false)};
  return i < 3 ? s[i] : 0;""", """  if (i >= 3) return 0;
  std::lock_guard<std::recursive_mutex> lock(g_streams_mu);
  FILE* files[] = {stdin, stdout, stderr};
  if (!g_standard_streams[i]) g_standard_streams[i] = NewStream(files[i], true, false);
  return g_standard_streams[i];""")
    replace("hle/ucrt_stdio.cpp", "}  // namespace recomp::hle", """size_t ResetCrtStreams() {
  std::lock_guard<std::recursive_mutex> lock(g_streams_mu);
  size_t owned = 0;
  for (auto& entry : g_streams) {
    if (entry.second.owned && entry.second.f) {
      ++owned;
      std::fclose(entry.second.f);
    }
  }
  g_streams.clear();
  for (auto& stream : g_standard_streams) stream = 0;
  return owned;
}

}  // namespace recomp::hle""")
    replace("hle/ucrt.cpp", """Globals& G() {
  static Globals g = [] {
    Globals r;
    gaddr b = HeapAllocProcess(0x40, true);
    r.argc = b;            // int
    r.argv = b + 0x08;     // char**
    r.environ = b + 0x10;  // char**
    r.fmode = b + 0x18;    // int
    r.commode = b + 0x1C;  // int
    r.app_type = b + 0x20;  // int
    return r;
  }();
  return g;
}""", """std::mutex g_crt_mu;
Globals G() {
  std::lock_guard<std::mutex> lock(g_crt_mu);
  gaddr& b = g_proc->crt_argv_block;
  if (!b) b = HeapAllocProcess(0x40, true);
  return {b, b + 0x08, b + 0x10, b + 0x18, b + 0x1C, b + 0x20};
}""")
    replace("hle/ucrt.cpp", "  static gaddr t = HeapAllocProcess(24, true);\n  return t;", """  std::lock_guard<std::mutex> lock(g_crt_mu);
  gaddr& t = g_proc->crt_atexit;
  if (!t) t = HeapAllocProcess(24, true);
  return t;""")
    replace("hle/ucrt.cpp", """  static std::mutex mu;
  static std::unordered_map<uint32_t, gaddr> slots;
  std::lock_guard<std::mutex> l(mu);
  gaddr& s = slots[CurrentThread()->tid];""", "  gaddr& s = CurrentThread()->crt_errno;")
    replace("hle/ucrt.cpp", "  static gaddr lc = [] {", """  std::lock_guard<std::mutex> lock(g_crt_mu);
  gaddr& lc = g_proc->crt_locale;
  if (!lc) lc = [] {""")
    replace("hle/ucrt.cpp", "  static thread_local gaddr next = 0;", "  auto& next = CurrentThread()->crt_token;")
    replace("hle/ucrt.cpp", "  static thread_local uint32_t seed = 1;", "  auto& seed = CurrentThread()->crt_rand_seed;")
    replace("hle/ucrt.cpp", "  static std::atomic<gaddr> previous{0};", "  auto& previous = g_proc->crt_invalid_parameter;")
    replace("hle/ucrt_time.cpp", "  static thread_local gaddr p = 0;\n  if (!p) p = HeapAllocProcess(kTmSize", "  auto& p = CurrentThread()->crt_tm;\n  if (!p) p = HeapAllocProcess(kTmSize")
    replace("hle/ucrt_time.cpp", "  static thread_local gaddr p = 0;\n  if (!p) p = HeapAllocProcess(26", "  auto& p = CurrentThread()->crt_time_text;\n  if (!p) p = HeapAllocProcess(26")
    replace("hle/vcruntime_eh.cpp", "  static thread_local gaddr slots = 0;", "  auto& slots = CurrentThread()->crt_eh_slots;")
