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

test_mode = False # set to True for testing, False for full image

if test_mode:
    target_shape = (1024, 1024)
else:
    target_shape = None # full size

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'

max_opacity = 0.99

# it is important to blend the higher filters over the lower filters
search_pattern = f"{subdir}/jw*_img.png" # all image files (no segment files)
# search_pattern = f"{subdir}/jw*[_-]f*img.png"
# search_pattern = f"{subdir}/jw*_f1500*.png" # only a few files
# search_pattern = f"{subdir}/jw*_f10*.png" # only a few files
# search_pattern = f"{subdir}/jw*_nircam*_img.png" # only nircam files
# search_pattern = f"{subdir}/jw*_miri*img.png" # only miri files
# search_pattern = f"{subdir}/jw*_f1000w_segm.png" # problem file

background_mode = "custom_normal" # only 'normal' seems to produce decent results
nircam_mode = "color_mix"
miri_mode_list = [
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
    # "custom_normal",
    # "custom_color",
    # "custom_lighten",
    # "custom_soft",
    # "custom_overlay",
    # "lighten"
]

#---------------------------------------------

def set_filter_range():
    global subdir
    img_list = FitsUtils.get_image_list(f"{subdir}/jw*_img.png") # all image files
    lowest_filter = FitsUtils.extract_filter_name_from_filename(img_list[0])
    highest_filter = FitsUtils.extract_filter_name_from_filename(img_list[-1])
    FilterUtils.set_filter_range(lowest_filter, highest_filter)

#----------------------------------


def main():

    global background_mode
    global miri_mode_list
    global search_pattern
    global target_shape

    image_files = FitsUtils.get_image_list(search_pattern) # restricted list for DEBUG


    # set_filter_range()

    # background_img = None
    # background_img = get_background_image(subdir, apply_color=True, target_shape=target_shape)
    print('Creating background image')
    background_img = FitsUtils.get_background_image(subdir, 
                                                    apply_norm=False, apply_color=False, 
                                                    target_shape=target_shape)

    num_images = len(image_files)
    filtered_images = {}
    save_bmode = background_mode

    if num_images > 0:

        print(f'Processing {num_images} images')
        for i in range(num_images):

            print(f'\n({i+1}/{num_images}) {image_files[i]} ')
            if 'miri' in image_files[i]:
                apply_norm = True
            else: 
                apply_norm = False
            # img = FitsUtils.load_image(image_files[i], apply_norm=True, apply_color=True, 
            # img = FitsUtils.load_image(image_files[i], apply_norm=apply_norm, apply_color=True, 
            #                            apply_mask=True, target_shape=target_shape)
            img = FitsUtils.load_image(image_files[i], apply_norm=False, apply_color=True, 
                                       apply_mask=True, target_shape=target_shape)
            print()

            filter_name = FitsUtils.extract_filter_name_from_filename(image_files[i])
            if len(filter_name) == 0:
                opacity = 0.0
            else:
                opacity = FilterUtils.get_filter_alpha(filter_name)

            # opacity = 1.0 # DEBUG
            opacity = min(opacity, max_opacity)
                
            # loop through blend modes and blend with previous iteration
            if i == 0:

                # if first time through, overlay image onto pre-loaded or black background
                for j, mode in enumerate(miri_mode_list):

                    # if no background image, create a black one. Have to do it here so that we know size
                    if background_img is None:
                        background_img = np.zeros_like(img, dtype=np.float32)
                        background_img[:,:,3] = 1.0
                    else:
                        print(f'  Using preloaded background. mode:{background_mode} opacity:{opacity}')

                    if save_bmode is None:
                        background_mode = mode
                    # we already have a background image so blend first image onto that
                    filtered_images[mode] = ImageUtils.blend_images(background_img, img, 
                                                                    mode=background_mode, 
                                                                    opacity=opacity)
            else:
                for j, mode in enumerate(miri_mode_list):

                    # blend and update saved image
                    if "nircam" in image_files[i]:
                        b_mode = nircam_mode
                    else:
                        b_mode = mode
                    # b_mode = mode
                    print(f'  mode:{b_mode} opacity:{opacity}')
                    # filtered_images[mode] = ImageUtils.blend_images(filtered_images[mode], img, mode=mode, opacity=opacity)
                    filtered_images[mode] = ImageUtils.blend_images(filtered_images[mode], img, 
                                                                    mode=b_mode, 
                                                                    opacity=opacity)

        # Extract modes and mods
        # print(f'filtered_images.keys(): {filtered_images.keys()}')
        modes = list(filtered_images.keys())  # Outer keys (columns)

        if len(modes) == 1:
            # img = filtered_images[modes[0]]
            # img = ImageUtils.zscale_normalize(filtered_images[modes[0]])
            img = filtered_images[modes[0]]
            plt.figure(figsize=(10, 10))
            plt.imshow(img)
            plt.axis("off")
            save_file = f'{subdir}/{subdir}.png'
            ImageUtils.save_image(img, save_file)
        else:
            # Create the grid plot
            if background_img is None:
                fig, axes = plt.subplots(1, len(modes), figsize=(10, 12))

                for j, mode in enumerate(modes):  # Columns
                    ax = axes[j]
                    # ax.imshow(filtered_images[mode], cmap='viridis')  # Display the image

                    # img = ImageUtils.zscale_normalize(filtered_images[mode])
                    img = filtered_images[mode]
                    ax.imshow(img)  # Display the image
                    ax.axis("off")  # Turn off the axes
                    ax.set_title(f"{mode}", fontsize=10)  # Title for each image
            else:
                fig, axes = plt.subplots(2, len(modes), figsize=(10, 12))
                # display background image
                ax = axes[0,0]
                ax.imshow(background_img) 
                ax.set_title("background", fontsize=8)  

                for i in range(len(modes)):
                    axes[0,i].axis("off")

                # display blended images
                for j, mode in enumerate(modes):  # Columns
                    ax = axes[1,j]
                    # ax.imshow(filtered_images[mode], cmap='viridis')  # Display the image
                    # img = ImageUtils.zscale_normalize(filtered_images[mode])
                    img = filtered_images[mode]
                    ax.imshow(img)  # Display the image
                    ax.axis("off")  # Turn off the axes
                    ax.set_title(f"{mode}", fontsize=8)  # Title for each image

        # Adjust layout
        plt.tight_layout()
        plt.show()

    else:
        print('No matching files found')

#-----------------------------

main()
