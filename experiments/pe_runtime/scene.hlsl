cbuffer Scene : register(b0) {
    float4 pose;
    float4 material;
    float4 camera;
};
Texture2D surface : register(t0);
SamplerState filtering : register(s0);

struct Vertex {
    float3 position : POSITION;
    float3 normal : NORMAL;
    float2 uv : TEXCOORD;
};
struct Pixel {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float light : TEXCOORD1;
};

Pixel vs(Vertex v) {
    float2x2 rotate = float2x2(pose.x, pose.y, -pose.y, pose.x);
    float3 p = v.position;
    p.xz = mul(rotate, p.xz);
    float3 n = v.normal;
    n.xz = mul(rotate, n.xz);
    p.xy += pose.zw - camera.xy;
    p.z += 4.5;
    Pixel result;
    result.position = float4(p.x * camera.z, p.y * 1.65, (p.z - 0.1) * 1.002, p.z);
    result.uv = v.uv;
    result.light = 0.35 + 0.65 * saturate(dot(n, float3(-0.4, 0.6, -0.69)));
    return result;
}

float4 ps(Pixel p) : SV_Target {
    return float4(surface.Sample(filtering, p.uv).rgb * material.rgb * p.light, material.a);
}
