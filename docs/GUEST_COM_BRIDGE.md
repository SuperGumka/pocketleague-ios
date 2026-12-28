# Guest D3D11 and DXGI COM

The restart path drains the Metal backend and retires the bridge before unmapping its guest arena. [Resource lifetime](GUEST_RESOURCE_LIFETIME.md)

Each exposed interface is an eight-byte guest heap object pointing to a guest vtable. Its slots hold x86recomp HLE thunk addresses. The guest dispatches through the existing static call tables into compiled host adapters. A process-local registry holds the native DXMT pointer, interface type, and reference count for each handle. Repeat acquisitions of the same native interface reuse the existing guest identity. `QueryInterface` supports `IUnknown` and the exposed interface for each object. `Release` frees the guest handle and native reference when the count reaches zero.

| Interface | Implemented methods beyond `IUnknown` |
| --- | --- |
| `ID3D11Device` | `CreateBuffer`, `CreateTexture2D`, `CreateShaderResourceView`, `CreateRenderTargetView`, `CreateDepthStencilView`, `CreateInputLayout`, `CreateVertexShader`, `CreatePixelShader`, `CreateBlendState`, `CreateSamplerState` |
| `ID3D11DeviceContext` | `IASetInputLayout`, `IASetVertexBuffers`, `IASetIndexBuffer`, `IASetPrimitiveTopology`, `VSSetShader`, `VSSetConstantBuffers`, `PSSetShader`, `PSSetConstantBuffers`, `PSSetShaderResources`, `PSSetSamplers`, `OMSetRenderTargets`, `OMSetBlendState`, `RSSetViewports`, `ClearRenderTargetView`, `ClearDepthStencilView`, `UpdateSubresource`, `DrawIndexed`, `CopyResource`, read-only staging `Map` and `Unmap`, `ClearState` |
| `IDXGISwapChain` | `GetBuffer`, `Present` |

Unimplemented vtable slots raise an HLE error with the interface, slot, and guest caller address. Extended interfaces, general resource arrays, write mapping, rasterizer state creation, and swap-chain resize are outside the current fixture profile. Readback copies the staging rows to guest RAM while the native resource is mapped. The guest owns that copy until `Unmap` and never receives a native pointer. Compile-time checks enforce Windows x64 descriptor size and member offsets both against Win64 headers and against the native DXMT headers in the iPhone build.
