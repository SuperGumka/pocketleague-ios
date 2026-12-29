"""Emit bounded failure evidence without copying raw executable bytes."""


def apply_diagnostics(replace):
    replace("runtime.h", "void StaticProcessLog(const char* fmt, ...);", """void StaticProcessLog(const char* fmt, ...);
void RuntimeDiagnostic(const char* subsystem, const char* dll, const char* name, gaddr guest_pc,
                       const char* error);""")
    replace("process.cpp", "void StaticProcessLog(const char* fmt, ...)", """void RuntimeDiagnostic(const char* subsystem, const char* dll, const char* name, gaddr guest_pc,
                       const char* error) {
  if (!g_proc || !g_proc->game.static_startup) return;
  const auto token = [](const char* text) {
    std::string value;
    for (unsigned index = 0; text && text[index] && index < 112; ++index) {
      const auto ch = static_cast<unsigned char>(text[index]);
      value.push_back(ch >= 32 && ch < 127 && ch != '\"' && ch != '\\\\' ? char(ch) : '_');
    }
    return value;
  };
  const char* module = "";
  if (const auto* image = ImageAt(guest_pc)) {
    if (image == &g_proc->img) module = Game().exe_name.c_str();
    for (const auto& m : g_proc->modules) if (image == &m.img) module = m.name.c_str();
  }
  StaticProcessLog("PL_DIAG {\\\"subsystem\\\":\\\"%s\\\",\\\"dll\\\":\\\"%s\\\",\\\"export\\\":\\\"%s\\\","
                   "\\\"module\\\":\\\"%s\\\",\\\"guest_pc\\\":\\\"%llx\\\",\\\"thread\\\":%u,\\\"reason\\\":\\\"%s\\\"}\\n",
                   token(subsystem).c_str(), token(dll).c_str(), token(name).c_str(), token(module).c_str(),
                   (unsigned long long)guest_pc, CurrentThread() ? CurrentThread()->tid : 0, token(error).c_str());
}

void StaticProcessLog(const char* fmt, ...)""")
    replace("hle/hle.cpp", """  if (!s->def)
    FatalF("unimplemented import %s!%s called (return address %08llX)",
           s->dll.c_str(), s->name.c_str(), ret);""", """  if (!s->def) {
    RuntimeDiagnostic(s->dll == "pocketscene.dll" ? "guest_com" : "win32_import",
                      s->dll.c_str(), s->name.c_str(), ret, "unimplemented_import");
    FatalF("unimplemented import %s!%s called (return address %08llX)",
           s->dll.c_str(), s->name.c_str(), ret);
  }""")
    replace("hle/hle.cpp", """  if (x64 && !s->def->x64)
    FatalF("import %s!%s called from x64 code: its handler is not audited for "
           "x64 guests (HLE64) (return address %08llX)",
           s->dll.c_str(), s->name.c_str(), ret);""", """  if (x64 && !s->def->x64) {
    RuntimeDiagnostic("win32_import", s->dll.c_str(), s->name.c_str(), ret, "x86_only_handler");
    FatalF("import %s!%s called from x64 code: its handler is not audited for "
           "x64 guests (HLE64) (return address %08llX)",
           s->dll.c_str(), s->name.c_str(), ret);
  }""")
    replace("dispatch.cpp", "  FatalF(\"unimplemented instruction at %08llX: %s\", (unsigned long long)va, what);", """  RuntimeDiagnostic("instruction", "", what, va, "unimplemented_instruction");
  FatalF("unimplemented instruction at %08llX: %s", (unsigned long long)va, what);""")
