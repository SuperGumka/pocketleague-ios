#define COBJMACROS
#include <d3d11.h>
#include <d3dcompiler.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static const char shader[] =
    "struct Vertex { float2 position : POSITION; };"
    "float4 vs(Vertex v) : SV_Position {"
    "    return float4(v.position, 0, 1);"
    "}"
    "float4 ps() : SV_Target { return float4(0, 1, 0, 1); }";

static HRESULT compile(const char *entry, const char *profile, ID3DBlob **out) {
    ID3DBlob *error = NULL;
    HRESULT hr = D3DCompile(shader, sizeof shader - 1, "triangle.hlsl", NULL, NULL,
                            entry, profile, D3DCOMPILE_ENABLE_STRICTNESS, 0, out, &error);
    if (error) {
        if (FAILED(hr)) {
            fprintf(stderr, "%s\n", (const char *)ID3D10Blob_GetBufferPointer(error));
        }
        ID3D10Blob_Release(error);
    }
    return hr;
}

static int save_blob(const char *path, ID3DBlob *blob) {
    FILE *file;
    if (fopen_s(&file, path, "wb")) return 0;
    const size_t size = ID3D10Blob_GetBufferSize(blob);
    const size_t written = fwrite(ID3D10Blob_GetBufferPointer(blob), 1, size, file);
    return fclose(file) == 0 && written == size;
}

int main(int argc, char **argv) {
    const int emit = argc == 2 && !strcmp(argv[1], "--emit-dxbc");
    const int hardware = argc == 2 && !strcmp(argv[1], "--hardware");
    if (argc > 2 || (argc == 2 && !emit && !hardware)) {
        fputs("Usage: triangle.exe [--hardware|--emit-dxbc]\n", stderr);
        return 2;
    }
    const D3D_DRIVER_TYPE driver = hardware ? D3D_DRIVER_TYPE_HARDWARE : D3D_DRIVER_TYPE_WARP;
    const UINT side = 64;
    const float clear[4] = {0, 0, 1, 1};
    const uint8_t background[4] = {0, 0, 255, 255};
    const uint8_t triangle[4] = {0, 255, 0, 255};
    const D3D_FEATURE_LEVEL desired = D3D_FEATURE_LEVEL_11_0;
    D3D11_TEXTURE2D_DESC desc = {0};
    D3D11_RASTERIZER_DESC raster_desc = {0};
    D3D11_VIEWPORT viewport = {0, 0, 64, 64, 0, 1};
    D3D11_MAPPED_SUBRESOURCE mapped = {0};
    ID3D11Device *device = NULL;
    ID3D11DeviceContext *context = NULL;
    ID3D11Texture2D *target = NULL, *staging = NULL;
    ID3D11RenderTargetView *view = NULL;
    ID3D11RasterizerState *raster = NULL;
    ID3D11InputLayout *layout = NULL;
    ID3D11Buffer *vertices = NULL;
    ID3D11VertexShader *vs = NULL;
    ID3D11PixelShader *ps = NULL;
    ID3DBlob *vs_blob = NULL, *ps_blob = NULL;
    HRESULT hr = S_OK;
    int status = 1;
    const char *stage = "create D3D11 device";

    /* Explicit WARP makes the Windows reference independent of a hardware GPU. */
#define CHECK(label, call) do { stage = label; hr = (call); if (FAILED(hr)) goto cleanup; } while (0)
    CHECK("create D3D11 device", D3D11CreateDevice(NULL, driver, NULL, 0, &desired, 1,
                                                D3D11_SDK_VERSION, &device, NULL, &context));
    CHECK("compile VS to DXBC", compile("vs", "vs_5_0", &vs_blob));
    CHECK("compile PS to DXBC", compile("ps", "ps_5_0", &ps_blob));
    CHECK("create vertex shader", ID3D11Device_CreateVertexShader(
        device, ID3D10Blob_GetBufferPointer(vs_blob), ID3D10Blob_GetBufferSize(vs_blob), NULL, &vs));
    CHECK("create pixel shader", ID3D11Device_CreatePixelShader(
        device, ID3D10Blob_GetBufferPointer(ps_blob), ID3D10Blob_GetBufferSize(ps_blob), NULL, &ps));
    const float vertex_data[6] = {-0.75f, -0.75f, 0.0f, 0.75f, 0.75f, -0.75f};
    const D3D11_INPUT_ELEMENT_DESC element = {"POSITION", 0, DXGI_FORMAT_R32G32_FLOAT,
        0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0};
    CHECK("create vertex input layout", ID3D11Device_CreateInputLayout(device, &element, 1,
        ID3D10Blob_GetBufferPointer(vs_blob), ID3D10Blob_GetBufferSize(vs_blob), &layout));
    D3D11_BUFFER_DESC vertex_desc = {0};
    vertex_desc.ByteWidth = sizeof vertex_data;
    vertex_desc.Usage = D3D11_USAGE_DEFAULT;
    vertex_desc.BindFlags = D3D11_BIND_VERTEX_BUFFER;
    D3D11_SUBRESOURCE_DATA vertex_upload = {vertex_data, 0, 0};
    CHECK("create and upload vertex buffer", ID3D11Device_CreateBuffer(device, &vertex_desc,
        &vertex_upload, &vertices));
    desc.Width = side;
    desc.Height = side;
    desc.MipLevels = 1;
    desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET;
    CHECK("create target", ID3D11Device_CreateTexture2D(device, &desc, NULL, &target));
    CHECK("create target view", ID3D11Device_CreateRenderTargetView(device, (ID3D11Resource *)target, NULL, &view));
    desc.Usage = D3D11_USAGE_STAGING;
    desc.BindFlags = 0;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    CHECK("create staging texture", ID3D11Device_CreateTexture2D(device, &desc, NULL, &staging));
    raster_desc.FillMode = D3D11_FILL_SOLID;
    raster_desc.CullMode = D3D11_CULL_NONE;
    raster_desc.DepthClipEnable = TRUE;
    CHECK("create rasterizer", ID3D11Device_CreateRasterizerState(device, &raster_desc, &raster));

    ID3D11DeviceContext_OMSetRenderTargets(context, 1, &view, NULL);
    ID3D11DeviceContext_ClearRenderTargetView(context, view, clear);
    ID3D11DeviceContext_RSSetViewports(context, 1, &viewport);
    ID3D11DeviceContext_RSSetState(context, raster);
    ID3D11DeviceContext_IASetPrimitiveTopology(context, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ID3D11DeviceContext_IASetInputLayout(context, layout);
    const UINT stride = 2 * sizeof(float), offset = 0;
    ID3D11DeviceContext_IASetVertexBuffers(context, 0, 1, &vertices, &stride, &offset);
    ID3D11DeviceContext_VSSetShader(context, vs, NULL, 0);
    ID3D11DeviceContext_PSSetShader(context, ps, NULL, 0);
    ID3D11DeviceContext_Draw(context, 3, 0);
    ID3D11DeviceContext_CopyResource(context, (ID3D11Resource *)staging, (ID3D11Resource *)target);
    CHECK("map readback", ID3D11DeviceContext_Map(context, (ID3D11Resource *)staging, 0,
                                                D3D11_MAP_READ, 0, &mapped));
    const uint8_t *pixels = (const uint8_t *)mapped.pData;
    const uint8_t *center = pixels + 32 * (size_t)mapped.RowPitch + 32 * 4;
    if (!memcmp(pixels, background, 4) && !memcmp(center, triangle, 4)) {
        printf("D3D11 %s triangle readback passed\n", hardware ? "hardware" : "WARP");
        status = 0;
    } else {
        fputs("D3D11 triangle pixel mismatch\n", stderr);
    }
    ID3D11DeviceContext_Unmap(context, (ID3D11Resource *)staging, 0);
    if (status == 0 && emit && (!save_blob("triangle.vs.dxbc", vs_blob) || !save_blob("triangle.ps.dxbc", ps_blob))) {
        fputs("Could not export triangle DXBC\n", stderr);
        status = 1;
    }

cleanup:
    if (FAILED(hr)) fprintf(stderr, "%s failed (0x%08lx)\n", stage, (unsigned long)hr);
    if (raster) ID3D11RasterizerState_Release(raster);
    if (vertices) ID3D11Buffer_Release(vertices);
    if (layout) ID3D11InputLayout_Release(layout);
    if (vs) ID3D11VertexShader_Release(vs);
    if (ps) ID3D11PixelShader_Release(ps);
    if (vs_blob) ID3D10Blob_Release(vs_blob);
    if (ps_blob) ID3D10Blob_Release(ps_blob);
    if (view) ID3D11RenderTargetView_Release(view);
    if (staging) ID3D11Texture2D_Release(staging);
    if (target) ID3D11Texture2D_Release(target);
    if (context) ID3D11DeviceContext_Release(context);
    if (device) ID3D11Device_Release(device);
    return status;
}
