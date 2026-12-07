# Combines the available images as layers (over the generated background, if present)

import sys
import os
import numpy as np
import glob
from astropy.io import fits
from astropy.visualization import simple_norm
import matplotlib.pyplot as plt
from skimage.transform import resize
from astropy.visualization import ZScaleInterval
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops
import ImageUtils
import FilterUtils
import FitsUtils


#---------------------------------------------

test_mode = True # set to True for testing, False for full image

if test_mode:
    target_shape = (1024, 1024)
else:
    target_shape = None # full size


max_opacity = 1.0

# file to be used as overlay
subdir = 'NGC628'
blend_file = f"{subdir}/jw02107-o039_t018_miri_f1130w_img.png"

# subdir = 'NGC7320'
# blend_file = f"{subdir}/jw02732-o006_t001_miri_f770w_img.png"
# blend_file = f"{subdir}/jw02732-o002_t001_miri_f770w_img.png"
# blend_file = f"{subdir}/jw02732-o002_t001_miri_f1000w_img.png"

blend_mode_list = [
    # "normal",
    # "multiply",
    # "screen",
    # "overlay",
    # "darken",
    # "soft_light",
    # "soft_dark",
    # "dark_normal",
    # "dark_overlay",
    # "dark_multiply",
    # "dark_soft",
    # "color",
    # "hue",
    "color_mix",
    "custom_normal",
    # "custom_lighten",
    # "custom_soft",
    "custom_overlay",
    # "lighten"
]


#----------------------------------


def main():

    global blend_mode_list
    global blend_file
    global target_shape

    print('\nGetting background image')
    background_img = FitsUtils.get_background_image(subdir, 
                                                    apply_norm=False, apply_color=True, 
                                                    target_shape=target_shape)

    print(f'\nLoading blend image: {blend_file}')
    blend_img = FitsUtils.load_image(blend_file, apply_norm=False, apply_color=True,
                                     apply_mask=False, target_shape=target_shape)
    
    print(f'\nLoading masked image: {blend_file}')
    masked_img = FitsUtils.load_image(blend_file, apply_norm=False, apply_color=True,
                                     apply_mask=True, target_shape=target_shape)

    filtered_images = {}
    num_modes = len(blend_mode_list)

    filter_name = FitsUtils.extract_filter_name_from_filename(blend_file)
    opacity = FilterUtils.get_filter_alpha(filter_name)
    # opacity = max(0.7, opacity)
    # opacity = 1.0 # DEBUG

    print(f'\nfilter: {filter_name} opacity: {opacity}\n')


    for i, mode in enumerate(blend_mode_list):

        print(f'({i+1}/{num_modes}) mode: {mode}')
        filtered_images[mode] = ImageUtils.blend_images(background_img, masked_img, 
                                                        mode=mode, 
                                                        opacity=opacity)

    # Extract modes and mods
    # print(f'filtered_images.keys(): {filtered_images.keys()}')
    modes = list(filtered_images.keys())  # Outer keys (columns)

    # Create the grid plot

    ncols = max(3, len(modes))
    nrows = 2
    fig, axes = plt.subplots(nrows, ncols, figsize=(10, 8))

    # turn of axes for all cells
    for i in range(nrows):
        for j in range(ncols):
            axes[i,j].axis("off")

    # display background image
    ax = axes[0,0]
    ax.imshow(background_img) 
    ax.set_title("background", fontsize=8)  

    # display blend image
    ax = axes[0,1]
    ax.imshow(blend_img) 
    ax.set_title("blend", fontsize=8)  

    # display masked image
    ax = axes[0,2]
    ax.imshow(masked_img) 
    ax.set_title("masked", fontsize=8)  


    # display blended images
    for j, mode in enumerate(modes): 
        ax = axes[1,j]
        # img = ImageUtils.zscale_normalize(filtered_images[mode])
        img = filtered_images[mode]
        ax.imshow(img)  # Display the image
        ax.axis("off")  # Turn off the axes
        ax.set_title(f"{mode}", fontsize=8)  # Title for each image

    # Adjust layout
    plt.tight_layout()
    plt.show()

#-----------------------------

main()
