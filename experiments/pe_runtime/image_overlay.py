"""Validate compact PE data before mapping or following guest table offsets."""


def apply_image(replace):
    replace("runtime.h", "bool FreeSignedModule(Module& module);", "bool FreeSignedModule(Module& module);\ngaddr ResolveAotExport(const Module& module, std::string symbol, bool loaded_only);")
    replace("process.cpp", """    for (const PeExport& exp : module->img.exports)
      if ((!exp.name.empty() && exp.name == imp.name) ||
          ("#" + std::to_string(exp.ordinal) == imp.name)) {
        if (!HasLinkedTarget(exp.va))
          FatalF("%s!%s guest address %llx is not linked", imp.dll.c_str(), imp.name.c_str(),
                 (unsigned long long)exp.va);
        Wr64(imp.iat_va, exp.va);
        module = nullptr;
        break;
      }
    if (module) FatalF("unresolved static import %s!%s", imp.dll.c_str(), imp.name.c_str());""", """    const gaddr target = ResolveAotExport(*module, imp.name, false);
    if (!target) FatalF("unresolved signed import %s!%s", imp.dll.c_str(), imp.name.c_str());
    Wr64(imp.iat_va, target);""")
    replace("process.cpp", """  if (!visiting.insert(&m).second) FatalF("cyclic static imports at %s", m.name.c_str());
  for (const PeImport& imp : m.img.imports)
    if (Module* dependency = StaticModule(imp.dll)) AttachStatic(t, *dependency, visiting, reserved);""", """  if (!visiting.insert(&m).second) return;  // All signed IATs are bound before attachment.
  for (const PeImport& imp : m.img.imports) {
    if (Module* dependency = StaticModule(imp.dll)) {
      AttachStatic(t, *dependency, visiting, reserved);
      const auto* target = ImageAt(Rd64(imp.iat_va));
      for (auto& provider : g_proc->modules)
        if (&provider.img == target && &provider != dependency) AttachStatic(t, provider, visiting, reserved);
    }
  }""")
    replace("process.cpp", "std::recursive_mutex& GuestLoaderMutex() { return startup_mu; }", """std::recursive_mutex& GuestLoaderMutex() { return startup_mu; }

gaddr ResolveAotExport(const Module& module, std::string symbol, bool loaded_only) {
  const Module* current = &module;
  std::set<std::pair<std::string, std::string>> visited;
  while (current && visited.size() < 32 && visited.emplace(current->name, symbol).second) {
    if (loaded_only && !current->refs) return 0;
    const auto& exports = current->img.exports;
    const auto match = std::find_if(exports.begin(), exports.end(), [&](const PeExport& entry) {
      return (!entry.name.empty() && entry.name == symbol) || "#" + std::to_string(entry.ordinal) == symbol;
    });
    if (match == exports.end()) return 0;
    if (match->forwarder.empty()) return HasLinkedTarget(match->va) ? match->va : 0;
    const auto dot = match->forwarder.rfind('.');
    if (dot == 0 || dot == std::string::npos || dot + 1 == match->forwarder.size()) return 0;
    current = StaticModule(match->forwarder.substr(0, dot));
    symbol = match->forwarder.substr(dot + 1);
  }
  return 0;
}""")
    replace("hle/kernel32.cpp", "      std::string n = name < 0x10000 ? std::string() : GStr(name);", """      if (Game().static_startup) {
        const auto symbol = name < 0x10000 ? "#" + std::to_string(name) : GStr(name);
        const auto target = ResolveAotExport(*m, symbol, true);
        if (!target) SetLastError(kErrorProcNotFound);
        return target;
      }
      std::string n = name < 0x10000 ? std::string() : GStr(name);""")
    replace("pe_image.cpp", "#include <cstdio>", "#include <algorithm>\n#include <cstdio>")
    replace("pe_image.cpp", '  if (off + sizeof(T) <= d.size())', '  if (off <= d.size() && sizeof(T) <= d.size() - off)')
    replace("pe_image.cpp", """std::string CStr(const GuestMemory& mem, gaddr va) {
  return std::string(mem.ptr<const char>(va));
}""", """bool ImageString(const GuestMemory& mem, gaddr base, uint64_t image_size, uint64_t offset, std::string& out) {
  if (offset >= image_size) return false;
  const char* text = mem.ptr<const char>(base + offset);
  const auto* end = static_cast<const char*>(std::memchr(text, 0, std::min<uint64_t>(image_size - offset, 4096)));
  if (!end || end == text) return false;
  out.assign(text, end);
  return true;
}""")
    replace("pe_image.cpp", "  uint32_t pe = Rd<uint32_t>(d, 0x3C);\n  uint16_t machine", """  const size_t pe = Rd<uint32_t>(d, 0x3C);
  if (pe > d.size() || 24 > d.size() - pe) { *err = "truncated PE header"; return false; }
  uint16_t machine""")
    replace("pe_image.cpp", "  size_t oh = pe + 24;", """  size_t oh = pe + 24;
  const size_t directory_offset = x64 ? 112 : 96;
  if (opt_size < directory_offset || opt_size > d.size() - oh || !nsec || nsec > 96 ||
      uint64_t(nsec) * 40 > d.size() - oh - opt_size) {
    *err = "invalid PE optional header or section table";
    return false;
  }""")
    replace("pe_image.cpp", "  if (entry) entry += image_base;  // DLLs may have no entry point", """  const auto in_image = [&](uint64_t offset, uint64_t count) {
    return offset <= image_size && count <= image_size - offset;
  };
  if (!image_size || !headers_size || !in_image(0, headers_size) || headers_size > d.size() ||
      (entry && !in_image(entry, 1))) { *err = "invalid PE image dimensions"; return false; }
  if (entry) entry += image_base;  // DLLs may have no entry point""")
    replace("pe_image.cpp", "  const size_t dirs = oh + (x64 ? 112 : 96);\n  auto dir = [&](int i) {", """  const size_t dirs = oh + directory_offset;
  const size_t directory_count = Rd<uint32_t>(d, dirs - 4);
  if (directory_count > (opt_size - directory_offset) / 8) { *err = "truncated PE data directories"; return false; }
  auto dir = [&](size_t i) {
    if (i >= directory_count) return std::pair<uint32_t, uint32_t>{};""")
    replace("pe_image.cpp", "  if (image_base + image_size > mem.size()) {", """  for (size_t i : {0, 1, 3, 5, 9, 13}) {
    const auto [offset, size] = dir(i);
    if (size && (!offset || !in_image(offset, size))) { *err = "PE data directory outside image"; return false; }
  }
  if (dir(13).second) { *err = "PE delay imports require a linked delay-import service"; return false; }
  if ((image_base & (GuestMemory::kPageSize - 1)) || image_base >= mem.size() || image_size > mem.size() - image_base) {""")
    replace("pe_image.cpp", "  std::memcpy(mem.ptr(image_base), d.data(),", """  struct MappingRollback {
    GuestMemory& memory;
    gaddr base;
    uint32_t size;
    bool keep = false;
    ~MappingRollback() { if (!keep) memory.Decommit(base, size); }
  } rollback{mem, image_base, image_size};
  std::memcpy(mem.ptr(image_base), d.data(),""")
    replace("pe_image.cpp", "  size_t sh = oh + opt_size;", """  size_t sh = oh + opt_size;
  std::vector<std::pair<uint64_t, uint64_t>> section_ranges;""")
    replace("pe_image.cpp", """    if (rptr + n > d.size()) {
      *err = std::string("section ") + name + " runs past end of file";
      return false;
    }
    std::memcpy(mem.ptr(image_base + va), d.data() + rptr, n);
    sections.push_back({name, image_base + va, vsize, ch});""", """    const uint64_t extent = vsize ? vsize : rsize;
    if ((extent && (va < headers_size || !in_image(va, extent))) ||
        (n && (rptr > d.size() || n > d.size() - rptr))) {
      *err = std::string("invalid PE section extent: ") + name;
      return false;
    }
    if (extent) {
      const uint64_t end = uint64_t(va) + extent;
      for (const auto& range : section_ranges) {
        if (range.first < end && va < range.second) { *err = "overlapping PE sections"; return false; }
      }
      section_ranges.emplace_back(va, end);
    }
    if (n) std::memcpy(mem.ptr(image_base + va), d.data() + rptr, n);
    sections.push_back({name, image_base + va, uint32_t(extent), ch});""")
    replace("pe_image.cpp", """    for (gaddr blk = image_base + rel_rva; blk < image_base + rel_rva + rel_size;) {
      uint32_t page = mem.read<uint32_t>(blk), size = mem.read<uint32_t>(blk + 4);
      if (size < 8) break;""", """    const gaddr end = image_base + rel_rva + rel_size;
    for (gaddr blk = image_base + rel_rva; blk < end;) {
      if (end - blk < 8) { *err = "truncated PE relocation block"; return false; }
      uint32_t page = mem.read<uint32_t>(blk), size = mem.read<uint32_t>(blk + 4);
      if (size < 8 || size % 2 || size > end - blk) { *err = "invalid PE relocation size"; return false; }""")
    replace("pe_image.cpp", "        gaddr at = image_base + page + (e & 0xFFF);", """        const uint64_t offset = uint64_t(page) + (e & 0xFFF);
        const unsigned kind = e >> 12;
        if (kind && !in_image(offset, kind == 10 ? 8 : 4)) { *err = "PE relocation outside image"; return false; }
        gaddr at = image_base + offset;""")
    replace("pe_image.cpp", "  for (gaddr desc = image_base + imp_rva; imp_size; desc += 20) {", """  bool import_end = !imp_size;
  for (uint64_t offset = 0; offset + 20 <= imp_size; offset += 20) {
    const gaddr desc = image_base + imp_rva + offset;""")
    replace("pe_image.cpp", """    if (!name_rva) break;
    std::string dll = CStr(mem, image_base + name_rva);
    gaddr lookup = image_base + (ilt ? ilt : iat);
    for (gaddr slot = image_base + iat;; slot += ptr_size, lookup += ptr_size) {
      uint64_t v = rd_ptr(lookup);""", """    if (!name_rva) { import_end = true; break; }
    std::string dll;
    if (!iat || !ImageString(mem, image_base, image_size, name_rva, dll)) { *err = "invalid PE import DLL"; return false; }
    gaddr lookup = image_base + (ilt ? ilt : iat);
    for (gaddr slot = image_base + iat;; slot += ptr_size, lookup += ptr_size) {
      if (!in_image(slot - image_base, ptr_size) || !in_image(lookup - image_base, ptr_size)) {
        *err = "PE import table lacks an in-image terminator";
        return false;
      }
      uint64_t v = rd_ptr(lookup);""")
    replace("pe_image.cpp", """      std::string sym = (v & by_ordinal)
                            ? "#" + std::to_string(v & 0xFFFF)
                            : CStr(mem, image_base + uint32_t(v) + 2);""", """      std::string sym;
      if (v & by_ordinal) sym = "#" + std::to_string(v & 0xFFFF);
      else if (!in_image(v, 2) || !ImageString(mem, image_base, image_size, v + 2, sym)) {
        *err = "invalid PE import name";
        return false;
      }""")
    replace("pe_image.cpp", "  auto [exp_rva, exp_size] = dir(0);", "  if (!import_end) { *err = \"PE import descriptors lack a terminator\"; return false; }\n\n  auto [exp_rva, exp_size] = dir(0);")
    replace("pe_image.cpp", "  if (exp_size) {\n    gaddr e", "  if (exp_size) {\n    if (exp_size < 40) { *err = \"truncated PE export header\"; return false; }\n    gaddr e")
    replace("pe_image.cpp", "    std::vector<std::string> by_index(nfuncs);", """    if (!in_image(funcs - image_base, uint64_t(nfuncs) * 4) ||
        !in_image(names - image_base, uint64_t(nnames) * 4) ||
        !in_image(ords - image_base, uint64_t(nnames) * 2) || nfuncs > 65536 || nnames > 65536 ||
        uint64_t(ord_base) + nfuncs > 0x10000) { *err = "invalid PE export arrays"; return false; }
    std::vector<std::vector<std::string>> by_index(nfuncs);""")
    replace("pe_image.cpp", """      if (idx < nfuncs)
        by_index[idx] = CStr(mem, image_base + mem.read<uint32_t>(names + 4 * i));""", """      std::string name;
      if (idx >= nfuncs || !ImageString(mem, image_base, image_size, mem.read<uint32_t>(names + 4 * i), name)) {
        *err = "invalid PE export name or ordinal index";
        return false;
      }
      by_index[idx].push_back(std::move(name));""")
    replace("pe_image.cpp", """      if (!rva || (rva >= exp_rva && rva < exp_rva + exp_size))
        continue;  // unused slot, or a forwarder string
      exports.push_back({by_index[i], ord_base + i, image_base + rva});""", """      if (!rva) continue;
      if (!in_image(rva, 1)) { *err = "PE export address outside image"; return false; }
      std::string forwarder;
      const uint64_t export_end = uint64_t(exp_rva) + exp_size;
      if (rva >= exp_rva && rva < export_end && !ImageString(mem, image_base, export_end, rva, forwarder)) {
        *err = "invalid PE export forwarder";
        return false;
      }
      const gaddr address = forwarder.empty() ? image_base + rva : 0;
      if (by_index[i].empty()) exports.push_back({{}, ord_base + i, address, forwarder});
      for (auto& name : by_index[i]) exports.push_back({std::move(name), ord_base + i, address, forwarder});""")
    replace("pe_image.h", "  gaddr va;\n};\n\nstruct PeTls", "  gaddr va;\n  std::string forwarder;\n};\n\nstruct PeTls")
    replace("pe_image.h", "  std::vector<PeExport> exports;  // forwarded exports are left out", "  std::vector<PeExport> exports;")
    replace("pe_image.cpp", "  if (tls_size) {", "  if (tls_size) {\n    if (tls_size < 4 * ptr_size + 8) { *err = \"truncated PE TLS directory\"; return false; }")
    replace("pe_image.cpp", "  if (x64)\n    for (uint32_t o = 0; o + 12 <= exc_size; o += 12)", "  if (x64 && exc_size % 12) { *err = \"misaligned PE exception directory\"; return false; }\n  if (x64)\n    for (uint64_t o = 0; o + 12 <= exc_size; o += 12)")
    replace("pe_image.cpp", "      if (!b) continue;\n      uint8_t fl", """      if (!b) continue;
      if (en <= b || !in_image(b, en - b) || !(u & ~1u) || !in_image(u & ~1u, (u & 1) ? 12 : 4)) {
        *err = "PE runtime function or unwind record outside image";
        return false;
      }
      uint8_t fl""")
    replace("pe_image.cpp", "  return true;\n}\n\nbool PeImage::IsX64File", "  rollback.keep = true;\n  return true;\n}\n\nbool PeImage::IsX64File")
