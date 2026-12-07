import numpy as np
import matplotlib.pyplot as plt
import ImageUtils

# Create test images
h, w = 100, 100

# Base image - black background with blue square
base = np.ones((h, w, 4)) * 0.05  # almost black
base[20:80, 20:80, 2] = 1.0  # blue channel in square
base[:, :, 3] = 1.0  # Alpha channel

# First blend - circle with green tint
blend1 = np.ones((h, w, 4)) * 0.05  # almost black
y, x = np.ogrid[-h/2:h/2, -w/2:w/2]
mask1 = x*x + y*y <= (h/3)*(w/3)
blend1[mask1, 0] = 0.4  # R
blend1[mask1, 1] = 0.8  # G
blend1[mask1, 2] = 0.4  # B
blend1[:, :, 3] = 0.9   # Alpha

# Second blend - diagonal pattern with red tint
blend2 = np.ones((h, w, 4)) * 0.05  # almost black
for i in range(h):
    for j in range(w):
        if abs(i - j) < 10:  # diagonal stripe
            blend2[i, j, 0] = 0.8  # R
            blend2[i, j, 1] = 0.4  # G
            blend2[i, j, 2] = 0.4  # B
blend2[:, :, 3] = 0.7  # Alpha

# Debug prints
print("Base image:")
print(" - Blue channel (min, max):", np.min(base[..., 2]), np.max(base[..., 2]))
print(" - Alpha channel (min, max):", np.min(base[..., 3]), np.max(base[..., 3]))

print("\nBlend1 image:")
print(" - Green channel (min, max):", np.min(blend1[..., 1]), np.max(blend1[..., 1]))
print(" - Alpha channel (min, max):", np.min(blend1[..., 3]), np.max(blend1[..., 3]))

print("\nBlend2 image:")
print(" - Red channel (min, max):", np.min(blend2[..., 0]), np.max(blend2[..., 0]))
print(" - Alpha channel (min, max):", np.min(blend2[..., 3]), np.max(blend2[..., 3]))

# Test different blend modes
modes = ["overlay", "screen", "soft_light", "color", "saturation"]
results = []

for mode in modes:
    # First blend base with blend1
    intermediate = ImageUtils.blend_images(base, blend1, mode=mode)
    # Then blend the result with blend2
    final = ImageUtils.blend_images(intermediate, blend2, mode=mode)
    results.append(final)
    
    print(f"\nMode: {mode}")
    print(" - Red channel (min, max):", np.min(final[..., 0]), np.max(final[..., 0]))
    print(" - Green channel (min, max):", np.min(final[..., 1]), np.max(final[..., 1]))
    print(" - Blue channel (min, max):", np.min(final[..., 2]), np.max(final[..., 2]))
    print(" - Alpha channel (min, max):", np.min(final[..., 3]), np.max(final[..., 3]))

# Create a figure with enough columns for all images
n_cols = max(3, len(modes))  # At least 3 for input images
fig, axes = plt.subplots(2, n_cols, figsize=(4*n_cols, 8))

# First row: input images
axes[0, 0].imshow(base)
axes[0, 0].set_title('Base\n(Blue Square)')
axes[0, 0].axis('off')

axes[0, 1].imshow(blend1)
axes[0, 1].set_title('Blend1\n(Green Circle)')
axes[0, 1].axis('off')

axes[0, 2].imshow(blend2)
axes[0, 2].set_title('Blend2\n(Red Diagonal)')
axes[0, 2].axis('off')

# Clear any unused cells in the first row
for j in range(3, n_cols):
    axes[0, j].axis('off')

# Second row: results
for i, (result, mode) in enumerate(zip(results, modes)):
    axes[1, i].imshow(result)
    axes[1, i].set_title(f'Mode: {mode}')
    axes[1, i].axis('off')

# Clear any unused cells in the second row
for j in range(len(modes), n_cols):
    axes[1, j].axis('off')

plt.tight_layout()
plt.show()

# # Optional: Save individual results
# for mode, result in zip(modes, results):
#     plt.imsave(f'blend_result_{mode}.png', result)