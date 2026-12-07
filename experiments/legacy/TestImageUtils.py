import os
import sys
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image, ImageChops
from astropy.visualization import ZScaleInterval
import ImageUtils
import FilterUtils

test_mode = True

def load_image(filepath, adjust=True):
    Image.MAX_IMAGE_PIXELS = None # no limit on size

    pil_img = Image.open(filepath).convert('RGBA') # this returns integers 0-255

    feather = 30
    if test_mode:
        # for speed of testing, reduce the image size
        new_size = (512, 512)  # Replace with your desired width and height
        pil_img = pil_img.resize(new_size, Image.Resampling.LANCZOS)
        feather = 6

    img = np.array(pil_img, dtype=np.float32) / 255.0

    if adjust:
        f_name = extract_filter_name_from_filename(filepath)
        f_color = FilterUtils.get_filter_color(f_name)
        # img = FilterUtils.filter_image(img, f_name)
        # img = ImageUtils.colorize_array(img, f_color)
        img = ImageUtils.colorize_hsv(img, f_color)
        img = ImageUtils.make_black_transparent(img)
        img = ImageUtils.feather_edges(img, feather)


    # Normalise and stretch
    f_zscale = ZScaleInterval()
    n_img = f_zscale(img)
    n_img= np.arcsinh(n_img)

    return n_img


def extract_filter_name_from_filename(filename):
    # Extract filter name (e.g., f090w, f1130w)
    base = os.path.basename(filename)
    if "_img" in filename:
        f_idx = -2
    else:
        f_idx = -1
    f_split = base.upper().split('_')[f_idx].split('-')
    # print(f'f_split: {f_split}')
    
    f_name = f_split[-1].split(".")[0].split("_")[0]
    # print(f'filter_name:{f_name}')
    
    if f_name[0] != 'F':

        print(f'ERROR: unknown file: {filename}')
        return "" 
    
    return f_name
    
def extract_filter_from_filename(filename):

    f_name = extract_filter_name_from_filename(filename)
    if len(f_name) == 0:
        return 0
    else:
        filter_number = int(''.join(c for c in f_name if c.isdigit()))
    return filter_number

#-------------------------------------


# load images from generated results
base = load_image("NGC7320/jw02732-o001_t001_nircam_clear-f090w_img.png", adjust=False)
blend1 = load_image("NGC7320/jw02732-o002_t001_miri_f1500w_img.png", adjust=True)

single_image = False

if not single_image:
    blend2 = load_image("NGC7320/jw02732-o006_t001_miri_f1500w_img.png", adjust=True)


# Debug prints
print("Base image:")
print(" - Blue channel (min, max):", np.min(base[..., 2]), np.max(base[..., 2]))
print(" - Alpha channel (min, max):", np.min(base[..., 3]), np.max(base[..., 3]))

print("\nBlend1 image:")
print(" - Green channel (min, max):", np.min(blend1[..., 1]), np.max(blend1[..., 1]))
print(" - Alpha channel (min, max):", np.min(blend1[..., 3]), np.max(blend1[..., 3]))

if not single_image:
    print("\nBlend2 image:")
    print(" - Red channel (min, max):", np.min(blend2[..., 0]), np.max(blend2[..., 0]))
    print(" - Alpha channel (min, max):", np.min(blend2[..., 3]), np.max(blend2[..., 3]))

# Test different blend modes
modes = [
    # "multiply",
    # "screen",
    "overlay",
    # "darken",
    # "lighten",
    # "color_dodge",
    # "color_burn",
    # "hard_light",
    "soft_light",
    # "difference",
    # "exclusion",
    # "linear_dodge",
    # "linear_burn",
    # "linear_light",
    # "vivid_light",
    # "pin_light",
    # "hard_mix",
    # "divide",
    # "subtract",
    # "hue",
    # "saturation",
    "color",
    # "luminosity",
]
results = []

for mode in modes:
    print(f"\nMode: {mode}")

    # First blend base with blend1
    intermediate = ImageUtils.blend_images(base, blend1, mode=mode, opacity=0.9)

    if not single_image:
        # Then blend the result with blend2
        final = ImageUtils.blend_images(intermediate, blend2, mode=mode, opacity=0.9)
    else:
        final = intermediate
    results.append(final)
    
    print(" - Red channel (min, max):", np.min(final[..., 0]), np.max(final[..., 0]))
    print(" - Green channel (min, max):", np.min(final[..., 1]), np.max(final[..., 1]))
    print(" - Blue channel (min, max):", np.min(final[..., 2]), np.max(final[..., 2]))
    print(" - Alpha channel (min, max):", np.min(final[..., 3]), np.max(final[..., 3]))

# Create a figure with enough columns for all images
n_modes = len(modes)
if len(modes) > 6:
    n_rows = int(n_modes/6) + 2
    n_cols = 6
else:
    n_rows = 2
    n_cols = max(3, n_modes)  # At least 3 for input images

fig, axes = plt.subplots(n_rows, n_cols, figsize=(4*n_cols, n_rows*4))

# First row: input images
axes[0, 0].imshow(base)
axes[0, 0].set_title('Base')
axes[0, 0].axis('off')

axes[0, 1].imshow(blend1)
axes[0, 1].set_title('Blend1')
axes[0, 1].axis('off')

if not single_image:
    axes[0, 2].imshow(blend2)
    axes[0, 2].set_title('Blend2')
    axes[0, 2].axis('off')

# Clear any unused cells in the first row
for j in range(3, n_cols):
    axes[0, j].axis('off')

# Second row: results
for i, (result, mode) in enumerate(zip(results, modes)):
    axes[1, i].imshow(result)
    axes[1, i].set_title(f'{mode}')
    axes[1, i].axis('off')

# Clear any unused cells in the second row
for j in range(n_modes, n_cols):
    axes[1, j].axis('off')

plt.tight_layout()
plt.show()

# # Optional: Save individual results
# for mode, result in zip(modes, results):
#     plt.imsave(f'blend_result_{mode}.png', result)
