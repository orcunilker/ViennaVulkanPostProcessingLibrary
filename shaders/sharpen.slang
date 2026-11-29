/**
 * @file sharpen.slang
 * @brief Contrast-adaptive sharpening: sharpens less where the neighborhood already has high contrast.
 *
 * Reads binding 0 and writes binding 1; Params matches vvppl::SharpenSettings in VVPPL.h.
 *
 * The filter follows the sharpen-only path of AMD FidelityFX CAS (ffx_cas.h, version 1.20190610, without the
 * optional diagonal taps), rewritten in Slang with exact instead of approximated reciprocals and square roots.
 * ffx_cas.h is licensed as follows:
 *
 * Copyright (c) 2017-2019 Advanced Micro Devices, Inc. All rights reserved.
 * Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 * documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
 * rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to the following conditions:
 * The above copyright notice and this permission notice shall be included in all copies or substantial portions of
 * the Software.
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
 * WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS
 * OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
 * OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 */

[[vk::binding(0, 0)]]
[[vk::image_format("rgba16f")]]
RWTexture2D<float4> inImage;

[[vk::binding(1, 0)]]
[[vk::image_format("rgba16f")]]
RWTexture2D<float4> outImage;

struct Params {
    float sharpness;
};
[[vk::push_constant]] Params params;

[shader("compute")]
[numthreads(8, 8, 1)]
void main(uint3 id : SV_DispatchThreadID) {
    uint width, height;
    inImage.GetDimensions(width, height);

    if (id.x >= width || id.y >= height) return;

    // read the center pixel before its neighbors, as emboss and Sobel do for KosmicKrisp; its alpha is kept
    float4 color = inImage[id.xy];

    // the four direct neighbors, neighbors outside the image are clamped to the border
    int2 size = int2(width, height);
    float3 up = inImage[clamp(int2(id.xy) + int2(0, -1), int2(0, 0), size - 1)].rgb;
    float3 left = inImage[clamp(int2(id.xy) + int2(-1, 0), int2(0, 0), size - 1)].rgb;
    float3 right = inImage[clamp(int2(id.xy) + int2(1, 0), int2(0, 0), size - 1)].rgb;
    float3 down = inImage[clamp(int2(id.xy) + int2(0, 1), int2(0, 0), size - 1)].rgb;

    // per channel: the distance of the darkest and brightest of the five values to the limits 0 and 1, relative to
    // the brightest; large where the neighborhood is flat, small where it already has high contrast. In a black
    // neighborhood the division would be 0 / 0, the lower bound makes the amount 0 there
    float3 darkest = min(min(min(left, color.rgb), right), min(up, down));
    float3 brightest = max(max(max(left, color.rgb), right), max(up, down));
    float3 amount = sqrt(saturate(min(darkest, 1.0 - brightest) / max(brightest, 1e-5)));

    // negative weight of the four neighbors: -1/8 at sharpness 0, -1/5 at sharpness 1; like CAS, the green channel
    // decides the weight for all three channels
    float peak = -1.0 / lerp(8.0, 5.0, saturate(params.sharpness));
    float weight = amount.g * peak;

    // the center minus the weighted neighbors, normalized so that a flat area keeps its color; values above 1, as
    // before tone mapping, are clipped
    color.rgb = saturate(((up + left + right + down) * weight + color.rgb) / (1.0 + 4.0 * weight));
    outImage[id.xy] = color;
}
