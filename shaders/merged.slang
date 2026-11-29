/**
 * @file merged.slang
 * @brief Measurement branch only: tone mapping, color grading and greyscale in one pass.
 *
 * The three steps are those of tonemap.slang, colorgrade.slang and greyscale.slang, so one dispatch of this shader
 * gives the result of the three effects in three passes, apart from rounding: the three passes store the color as
 * rgba16f between the steps. The benchmark compares the cost of both.
 *
 * Reads binding 0 and writes binding 1; Params matches vvppl::PostProcessing::MergedSettings in VVPPL.h.
 */

[[vk::binding(0, 0)]]
[[vk::image_format("rgba16f")]]
RWTexture2D<float4> inImage;

[[vk::binding(1, 0)]]
[[vk::image_format("rgba16f")]]
RWTexture2D<float4> outImage;

struct Params {
    // tone mapping
    float exposure;
    // color grading
    float saturation;
    float contrast;
    float liftR, liftG, liftB;
    float gammaR, gammaG, gammaB;
    float gainR, gainG, gainB;
    // greyscale
    float strength;
};
[[vk::push_constant]] Params params;

/// @brief ACES approximation by Narkowicz, as in tonemap.slang.
float3 acesFilmic(float3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return saturate((x * (a * x + b)) / (x * (c * x + d) + e));
}

[shader("compute")]
[numthreads(8, 8, 1)]
void main(uint3 id : SV_DispatchThreadID) {
    uint width, height;
    inImage.GetDimensions(width, height);

    if (id.x >= width || id.y >= height) return;

    float4 color = inImage[id.xy];

    // tone mapping: exposure scales the HDR color before the curve compresses it into 0..1
    float3 c = acesFilmic(color.rgb * params.exposure);

    // color grading: gain and lift per channel, gamma per channel, contrast around middle grey, saturation
    c = c * float3(params.gainR, params.gainG, params.gainB) + float3(params.liftR, params.liftG, params.liftB);
    c = pow(max(c, 0.0), 1.0 / float3(params.gammaR, params.gammaG, params.gammaB));
    c = (c - 0.5) * params.contrast + 0.5;
    float luma = dot(c, float3(0.2126, 0.7152, 0.0722));
    c = lerp(float3(luma), c, params.saturation);

    // greyscale: Rec. 709 luminance, strength blends from the color (0) to greyscale (1)
    float lum = dot(c, float3(0.2126, 0.7152, 0.0722));
    color.rgb = lerp(c, float3(lum, lum, lum), params.strength);
    outImage[id.xy] = color;
}
