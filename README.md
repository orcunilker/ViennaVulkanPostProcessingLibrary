# Vienna Vulkan Post-Processing Library (VVPPL)

VVPPL is a small C++ library that applies a chain of post-processing effects to a Vulkan image.
It records its work into a command buffer of the host application, so it needs no queue, command
pool, fence or render pass of its own. Every effect is a compute shader written in Slang.

The library was written for the master's thesis *Post-processing library for Vulkan game engines*
at the University of Vienna (2026).

## Requirements

- Vulkan 1.1 or higher
- The Vulkan SDK with `slangc`, which compiles the shaders during the build, and the validation
  layer for the tests
- CMake 3.15 or higher and a C++20 compiler

The library is developed on macOS with MoltenVK. Version 1.0.1 was also built with MSVC and tested on Windows 11
with an NVIDIA and an Intel GPU and their own Vulkan drivers.

## Building and testing

```sh
cmake -S . -B build
cmake --build build
ctest --test-dir build
```

All three tests run with the validation layer enabled and fail if it reports an error:

- `tests/testlib.cpp` creates a device, clears a 256×256 image to red, applies all effects and
  writes the result to `build/tests/output.ppm`.
- `tests/pixeltest.cpp` applies six chains to a 2×2 sRGB image and compares every pixel with the
  value calculated on the CPU: no effect, invert alone and greyscale with invert check the format
  conversions of both blits and both internal images, which hold the result after an even and
  after an odd number of effects. Tone mapping, color grading and the vignette check the shaders
  of three pointwise effects against their formulas.
- `tests/cleanuptest.cpp` lets each image allocation of the constructor and the creation of its
  pipeline layout fail once. When the test destroys the device, the validation layer reports every
  object that the failed constructor left behind.

## Adding the library to a project

With CMake's `FetchContent`:

```cmake
include(FetchContent)
FetchContent_Declare(vvppl
  GIT_REPOSITORY https://github.com/orcunilker/ViennaVulkanPostProcessingLibrary.git
  GIT_TAG v1.1)
FetchContent_MakeAvailable(vvppl)

target_link_libraries(my_app PRIVATE vvppl)
```

`add_subdirectory` on a copy of the repository works the same way. The tests are only built when the
library is the top-level project.

Hosts that load Vulkan with [volk](https://github.com/zeux/volk) set `VVPPL_USE_VOLK` to `ON`
before `FetchContent_MakeAvailable`. The library then calls the host's function pointers instead
of linking the Vulkan loader.

## Usage

```cpp
#include "VVPPL.h"

// once, after the device exists
vvppl::PostProcessing pp(device, physicalDevice, width, height, framesInFlight);
pp.addTonemap().exposure = 1.2f;
auto& vignette = pp.addVignette();

// any time between two frames
vignette.intensity = 0.8f;

// every frame, after rendering into image, with image in VK_IMAGE_LAYOUT_GENERAL
pp.apply(cmd, image, image, frameIndex);

// or, since version 1.1, with the layouts before and after the call, here for a swapchain image
// that the host rendered into and presents afterwards; apply then records the barriers itself
pp.apply(cmd, image, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, image,
         VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, frameIndex);

// after the window size changed and vkDeviceWaitIdle
pp.resize(newWidth, newHeight);
```

`apply` reads `src` and writes `dst`; both can be the same image, for example a swapchain image.
The host is responsible for the following:

- The command buffer is recording, outside of a render pass or dynamic rendering, and its queue
  family supports graphics and compute.
- `src` and `dst` have the size given to the constructor or `resize`, are in
  `VK_IMAGE_LAYOUT_GENERAL`, are single-sampled and have a color format that supports blits.
  sRGB formats are fine. The `apply` that takes the layouts changes both images into
  `VK_IMAGE_LAYOUT_GENERAL` and `dst` afterwards into the final layout itself; `src` stays in
  `VK_IMAGE_LAYOUT_GENERAL` unless it is also `dst`.
- `src` has `VK_IMAGE_USAGE_TRANSFER_SRC_BIT`, `dst` has `VK_IMAGE_USAGE_TRANSFER_DST_BIT`.
- After the `apply` without layouts, `dst` was last written by a transfer. The next use of `dst`
  needs a barrier from `VK_PIPELINE_STAGE_TRANSFER_BIT` and `VK_ACCESS_TRANSFER_WRITE_BIT`.
- `frameIndex` is less than `framesInFlight`, and frames in flight at the same time use different
  indices.
- The GPU no longer uses the library when `resize` is called or the instance is destroyed.

`include/VVPPL.h` documents the whole interface. Running `doxygen` in the repository root turns it
into an HTML reference in `build/doxygen/html`.

## Effects

Each `add` method returns a reference to the settings of its effect. The chain always runs in the
order of this table, no matter in which order the effects were added. Removing an effect keeps its
settings, and adding it again returns them.

| Order | Effect | Method | What it does |
|---:|---|---|---|
| 1 | Chromatic aberration | `addChromatic` | Splits red and blue apart towards the border |
| 2 | Vignette | `addVignette` | Darkens the image towards the corners |
| 3 | Tone mapping | `addTonemap` | Maps HDR colors to 0..1 with an ACES curve |
| 4 | Color grading | `addColorGrade` | Gain, lift, gamma, contrast and saturation |
| 5 | Sharpening | `addSharpen` | Contrast-adaptive sharpening after AMD FidelityFX CAS (since 1.1) |
| 6 | Hue segmentation | `addSegmentation` | Replaces every color by the nearest of a few hues |
| 7 | Color highlight | `addHighlight` | Keeps colors close to a key color, desaturates the rest |
| 8 | Greyscale | `addGreyscale` | Replaces the color by its luminance |
| 9 | Invert | `addInvert` | Inverts every color channel |
| 10 | Solarization | `addSolarize` | Inverts every channel above a threshold |
| 11 | Sabattier effect | `addSabattier` | Mirrors every channel above a threshold |
| 12 | Emboss | `addEmboss` | 3×3 relief filter |
| 13 | Sobel | `addSobel` | Edge detection on the luminance |
| 14 | Speed lines | `addSpeedLines` | Radial white lines around the center |
| 15 | Film grain | `addFilmGrain` | Random noise that changes with time |
| 16 | Dithering | `addDither` | Ordered 4×4 pattern against banding in 8-bit output |

Each screenshot shows one of the first 15 effects alone on the same scene, rendered with version 3
of the Vienna Vulkan Engine at 960 × 540 and with settings chosen per effect. The dithering image
uses strength 32 instead of 1, so that the pattern becomes visible.

| ![No effect](docs/images/baseline.png) | ![Chromatic aberration](docs/images/chromatic.png) | ![Vignette](docs/images/vignette.png) | ![Tone mapping](docs/images/tonemap.png) |
|:-:|:-:|:-:|:-:|
| No effect | Chromatic aberration | Vignette | Tone mapping |
| ![Color grading](docs/images/colorgrade.png) | ![Hue segmentation](docs/images/segmentation.png) | ![Color highlight](docs/images/highlight.png) | ![Greyscale](docs/images/greyscale.png) |
| Color grading | Hue segmentation | Color highlight | Greyscale |
| ![Invert](docs/images/invert.png) | ![Solarization](docs/images/solarize.png) | ![Sabattier effect](docs/images/sabattier.png) | ![Emboss](docs/images/emboss.png) |
| Invert | Solarization | Sabattier effect | Emboss |
| ![Sobel](docs/images/sobel.png) | ![Speed lines](docs/images/speedlines.png) | ![Film grain](docs/images/filmgrain.png) | ![Dithering, strength 32](docs/images/dither_amplified.png) |
| Sobel | Speed lines | Film grain | Dithering (strength 32) |

## How it works

`apply` copies `src` with a blit into an internal `rgba16f` image. Each effect is one compute
dispatch that reads one internal image and writes the other. A final blit copies the result into
`dst`. The internal format lets the shaders work on HDR values and on sRGB swapchain images, which
cannot be storage images. Each frame in flight has its own pair of internal images. An effect's
pipeline is created the first time the effect is added. Its settings are recorded as push
constants. If the constructor cannot create a Vulkan object, it destroys the objects it has already
created and throws `std::runtime_error`.

## Adding an effect

1. Write `shaders/<name>.slang` like the existing shaders. The input image is at binding 0, the
   output image at binding 1, both `rgba16f`. The shader checks the image bounds, and its `Params`
   struct holds the push constants.
2. Add `<name>` to `SHADERS` in `CMakeLists.txt`. The build generates `<name>_spv.h`.
3. In `include/VVPPL.h`, add a settings struct with the same layout as `Params` (only `float`s,
   at most 128 bytes). Also add an `EffectType` entry at the effect's place in the chain, the
   `add`/`remove` declarations and a settings member.
4. In `src/VVPPL.cpp`, include `<name>_spv.h` and implement `add`/`remove` with `addEffect` and
   `removeEffect`.

## License

MIT, see [LICENSE](LICENSE). `shaders/sharpen.slang` follows the sharpen-only path of AMD FidelityFX CAS,
which is also MIT licensed; its copyright and permission notice are at the top of that file.
