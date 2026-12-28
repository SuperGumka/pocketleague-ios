# Guest resource lifetime

The host registry retains real DXMT COM interfaces behind typed guest handles. The fixture queries `IUnknown` and the original device interface, checks identity, balances `AddRef` and `Release`, and checks that an unknown IID returns `E_NOINTERFACE` with a cleared output slot. Unsupported slots produce the interface, slot, and guest return address. [COM bridge](GUEST_COM_BRIDGE.md)

The DXMT session drains pending GPU work before its retained context, device, swap chain, and view go away. Shutdown counts guest interfaces that required forced release. The report separates accepted Presents, acquired drawables, positive display callbacks and zero-timestamp callbacks. The difference between Present and display callbacks is insufficient to identify dropped frames.

Native playback owns the PCM copy submitted by the guest. Callback tickets cannot write into a reclaimed arena. The next graphics launch installs a presentation callback with a new run ID so late callbacks retain their original identity.

After the guest worker finishes, reclaim closes process-owned CRT streams and file handles, removes synchronization objects, clears dispatch slots and module references, and unmaps the guest arena and its guard. Live workers prevent reclaim. The reported guest commitment is sampled at shutdown. Physical footprint and Metal numbers are sampled separately and cannot attribute growth to any specific allocator or driver cache.
