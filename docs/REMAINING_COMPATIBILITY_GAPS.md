# Runtime compatibility gaps

Physical iPhone evidence covers the original fixtures. Continue using the [executable audit](EXECUTABLE_AUDIT.md) to prioritize reached dependencies from authorized metadata. The title's actual startup path is unverified.

| Area | Evidence level | Remaining gap |
| --- | --- | --- |
| x64 translation, ABI, TLS, worker threads | Physically verified on original fixtures | Broader instructions, dynamically discovered call targets, exception dispatch and external thread behavior |
| EXE/DLL startup | Physically verified on statically linked original EXE/DLL | General delayed imports, dynamically loaded modules, and services beyond the observed fixture |
| Guest memory and files | Host checks plus physically verified compact fixture | Broad Win32 semantics, larger usable compact arenas, asynchronous file I/O and title-specific streaming |
| D3D11 and DXGI | Physically verified on original graphical PE | Additional methods, COM interfaces, resource formats, swap-chain resizing and reached title requirements |
| Controller and audio | Physically verified together during original fixture rendering, including same-run controller reconnect | Remaining exposed controls, broader WinMM behavior and APIs reached by authorized workloads |
| Sustained operation and relaunch | Ten graphical restarts physically verified | Lifecycle recovery, 100 graphical restarts, and physical 20-minute timing, thermal and memory evidence |

Prioritize evidence of the first reached unsupported dependency or call. Validate the required API and failure behavior with original code before expanding the compatibility claim. Authentication, DRM, and anti-cheat remain out of scope.
