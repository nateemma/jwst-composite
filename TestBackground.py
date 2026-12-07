# test program for debugging creation of background image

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
    target_shape = (512, 512)
else:
    target_shape = None # full size

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'

#----------------------------------


def main():

    global background_mode
    global mode_list
    global search_pattern
    global target_shape


    print('\nLoading base image')
    base_file = FitsUtils.get_base_image_filename(subdir)
    base_img = FitsUtils.load_image(base_file, apply_norm=True, apply_color=True, apply_mask=False, target_shape=target_shape)
 
    print('Loading segment image')
    mask_img = FitsUtils.get_segment_image(base_file, target_shape=target_shape)

    print('Creating background image')
    background_img = FitsUtils.get_background_image(subdir, apply_color=True, target_shape=target_shape)

    # Create the grid plot
    fig, axes = plt.subplots(1, 3, figsize=(10, 10))

    axes[0].imshow(base_img,)
    axes[0].axis("off")
    axes[0].set_title("Base Image", fontsize=10)

    axes[1].imshow(mask_img)
    axes[1].axis("off")
    axes[1].set_title("Segment Mask", fontsize=10)

    axes[2].imshow(background_img)
    axes[2].axis("off")
    axes[2].set_title("Background", fontsize=10)

    
    # Adjust layout
    plt.tight_layout()
    plt.show()


#-----------------------------

if __name__ == '__main__':
    main()
