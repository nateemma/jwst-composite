# shows the effect of using different colormaps on the supplied file

import sys
import numpy as np
import matplotlib.pyplot as plt
import FilterUtils
from PIL import Image
from matplotlib.colors import LinearSegmentedColormap
import FitsUtils
import ImageUtils

test_mode = True # set to True for testing, False for full image

def apply_colormaps(image_path):

    if test_mode:
        target_shape = (512, 512)
    else:
        target_shape = None # full size
    
    # Load and convert image to grayscale
    # img = FitsUtils.load_image_file(image_path, norm=False, stretch=False, target_shape=target_shape)
    img = FitsUtils.load_image(image_path, apply_norm=False, apply_color=False, 
                               apply_mask=True, target_shape=target_shape)
    img = ImageUtils.zscale_normalize(img)
    intensity = ImageUtils.get_luminance(img)
    
    # Define colormaps
    # colormaps = ['magma', 'inferno', 'plasma', 'viridis', 'CMRmap', 'afmhot', 'autumn']
    colormaps = ['afmhot', 'hot', 'custom_hot', 'custom_cool', 'miri']
    
    # my custom colormap:

    # Get afmhot colors
    afmhot = plt.colormaps['afmhot']

    custom_cmap_1 = FilterUtils.get_custom_hot_cmap()

    custom_cmap_2 = FilterUtils.get_custom_cool_cmap()

    # Calculate grid dimensions
    n_maps = len(colormaps)
    n_cols = 3
    n_rows = (n_maps + n_cols - 1) // n_cols
    
    # Create figure
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(12, 4 * n_rows))
    fig.suptitle('Different Colormaps', fontsize=16)
    
    # Flatten axes for easier iteration
    axes_flat = axes.flatten() if n_maps > 3 else [axes]
    
    # Apply each colormap
    for idx, cmap_name in enumerate(colormaps):
        ax = axes_flat[idx]
        if 'custom_hot' in cmap_name:
            cmap = custom_cmap_1
        elif 'custom_cool' in cmap_name:
            cmap = custom_cmap_2
        elif 'miri' in cmap_name:
            f_name = FitsUtils.extract_filter_name_from_filename(image_path)
            cmap = FilterUtils.get_miri_colormap(f_name)
        else:
            cmap = plt.colormaps[cmap_name]
        # c_img = cmap(intensity)
        # im = ax.imshow(c_img, cmap=cmap)
        im = ax.imshow(intensity, cmap=cmap)
        ax.set_title(cmap_name)
        ax.axis('off')
        plt.colorbar(im, ax=ax)
    
    # Hide empty subplots
    for idx in range(n_maps, len(axes_flat)):
        axes_flat[idx].axis('off')
    
    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python script.py <image_path>")
        sys.exit(1)
    
    apply_colormaps(sys.argv[1])