#pragma once

#include <cstddef>

static_assert(sizeof(DXGI_SWAP_CHAIN_DESC) == 72 && offsetof(DXGI_SWAP_CHAIN_DESC, OutputWindow) == 48);
static_assert(sizeof(D3D11_SUBRESOURCE_DATA) == 16 && offsetof(D3D11_SUBRESOURCE_DATA, SysMemPitch) == 8);
static_assert(sizeof(D3D11_INPUT_ELEMENT_DESC) == 32 && offsetof(D3D11_INPUT_ELEMENT_DESC, Format) == 12);
static_assert(sizeof(D3D11_MAPPED_SUBRESOURCE) == 16 && offsetof(D3D11_MAPPED_SUBRESOURCE, RowPitch) == 8);
static_assert(sizeof(D3D11_BUFFER_DESC) == 24 && sizeof(D3D11_TEXTURE2D_DESC) == 44);
static_assert(sizeof(D3D11_BLEND_DESC) == 264 && sizeof(D3D11_SAMPLER_DESC) == 52);
static_assert(sizeof(D3D11_VIEWPORT) == 24);
