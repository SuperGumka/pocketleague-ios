# Runtime compatibility gaps

| Boundary | Verified evidence | Open work |
| --- | --- | --- |
| Compact PE startup | Original EXE and DLL returned sum 94 and matched 24 Windows loader events on iPhone 13 | In-app restart and bounded allocation growth |
| Windows scene | Native WARP rendered indexed textured geometry, read back a selected pixel and loaded external assets on a worker | Compare execution of its linked translation and the iPhone output |
| Win32 window and DXGI | The existing iPhone presentation fixture drives DXMT through a linked synthetic call | Translate guest window handles, DXGI descriptors and display events |
| D3D11 COM | Pinned DXMT creates native devices, views and shaders for prior iPhone diagnostics | Provide typed guest interface tables, validate guest pointers, translate reference counts and forward reached resource and drawing methods |
| Controller and audio | Separate iPhone diagnostics verified guest input and PCM playback | Route the scene's XInput sampling and WinMM buffer lifetime to those adapters |
| Filesystem | The compact fixture verified temporary-file I/O | Exercise named asset I/O, missing files and bounded streaming through the scene |

The experimental backend uses x86recomp `1c90fe3a5dad37d0cca551fc9c8ab66a106ede1e` under MIT. The separate DXMT path uses `894091fc2525a7f3efb711a8f49a7ba0529c0d03` with the pinned Madeira build and packaged third-party notices. The archived Rocket League metadata remains a list of candidate requirements. Startup reachability, general exception handling and support for its reached graphics, file and platform interfaces remain open. [Third-party notices](../THIRD_PARTY_NOTICES.md), [Executable audit](EXECUTABLE_AUDIT.md)
