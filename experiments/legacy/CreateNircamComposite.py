# Create composite image from NIRCam files, suitable for backgrounds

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

test_mode = False # set to True for testing, False for full image

if test_mode:
    target_shape = (1024, 1024)
else:
    target_shape = None # full size

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'

mode_list = [
    # "normal",
    # "multiply",
    "screen",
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
    # "color_mix",
    # "hue_mix",
    # "color_ave",
    # "custom_normal",
    # "custom_color",
    # "custom_lighten",
    # "custom_soft",
    # "custom_overlay",
    # "lighten"
]

#---------------------------------------------

def main():

    global mode_list
    global target_shape

    mask_opacity = 0.0 # don't mask for the background
    image = FitsUtils.create_nircam_composite(subdir, apply_color=True, mask_opacity=mask_opacity, 
                                              target_shape=target_shape)

    save_file = f'{subdir}/nircam.png'
    ImageUtils.save_image(image, save_file)

    '''
    # if running from a shell script, just return (i.e. don't display image)
    if not sys.stdin.isatty():
        return

    # Extract modes and mods
    # print(f'image_list.keys(): {image_list.keys()}')
    modes = list(image_list.keys())  # Outer keys (columns)

    zscale = ZScaleInterval()

    if len(modes) == 1:
        #TODO: stretch & norm?!
        img = image_list[modes[0]]
        plt.figure(figsize=(10, 10))
        # vmin, vmax = zscale.get_limits(img)
        # plt.imshow(img, vmin=vmin, vmax=vmax)
        plt.imshow(img)
        plt.axis("off")
        save_file = f'{subdir}/nircam.png'
        ImageUtils.save_image(img, save_file)
    else:
        # Create the grid plot
        fig, axes = plt.subplots(1, len(modes), figsize=(10, 12))

        for j, mode in enumerate(modes):  # Columns
            ax = axes[j]
            img = image_list[mode]
            # vmin, vmax = zscale.get_limits(img)
            # ax.imshow(img, vmin=vmin, vmax=vmax)  # Display the image
            ax.imshow(img)  # Display the image
            ax.axis("off")  # Turn off the axes
            ax.set_title(f"{mode}", fontsize=10)  # Title for each image

            save_file = f'{subdir}/nircam_{mode}.png'
            ImageUtils.save_image(img, save_file)
        

    # Adjust layout
    plt.tight_layout()
    plt.show()

    '''

#-----------------------------

main()
