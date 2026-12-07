# test program for evaluating stretch factor on images contained in FITS file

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
def scale_data(data, vmin, vmax, factor=1.0):
    scaled = data.astype(np.float32)
    scaled = np.clip(scaled, vmin, vmax) # astro data, so just clip dark/bright objects
    scaled *= factor # filter-specific scaling

    if vmax > vmin:
        scaled = (scaled - vmin) / (vmax - vmin)
    minval = np.nanmin(scaled)
    maxval = np.nanmax(scaled)

    print(f'    vmin:{vmin} vmax:{vmax} factor:{factor} minval:{minval} maxval:{maxval}')
    np.nan_to_num(scaled, nan=0.95, posinf=1.0, neginf=1.0)
    scaled = np.clip(scaled, 0.0, 1.0)
    return scaled


def main():

    global mode_list
    global subdir
    global target_shape


    print('\nLoading base image')
    # base_file = "NGC628/jw02107-c1019_t018_miri_f2100w_i2d.fits"
    # base_file = "NGC628/jw01783-o908_t016_miri_f770w_i2d.fits"
    # base_file = "NGC7320/jw02732-o002_t001_miri_f770w_i2d.fits"
    # base_file = "NGC7320/jw03445-o001_t001_miri_f1000w_i2d.fits"
    # base_file = "NGC7320/jw02732-o001_t001_nircam_clear-f090w_i2d.fits"
    # base_file = "NGC7320/jw02732-o002_t001_miri_f1500w_i2d.fits"
    base_file = "NGC7320/jw03445-o001_t001_miri_f1000w_i2d.fits"

    fits_data, _ = FitsUtils.read_fits(base_file)

    # zscale = ZScaleInterval()
    # vmin, vmax = zscale.get_limits(fits_data)
    vmin, vmax = np.nanpercentile(fits_data, [1, 99])
    # vmin = 0.0
    data = scale_data(fits_data, vmin, vmax, 1.0)
    data = np.nan_to_num(data, nan=0.001, posinf=0.9, neginf=0.9)
    image = np.stack([data] * 3 + [np.full_like(data, 1.0)], axis=-1)

    asinh_values = [0.5, 1.0, 1.5]
    log_values = [0.25, 0.5, 1.0]
    # mid_values = [0.05, 0.08, 0.1]
    mid_values = [0.5, 1.0, 1.5]

    asinh_images = []
    log_images = []
    mid_images = []

    for i, scale in enumerate(asinh_values):
        print(f"arcsinh stretch={scale}")
        img = np.arcsinh(scale * image) # stretch
        # img = img / np.nanmax(img) # rescale to [0..1]
        asinh_images.append(img.copy())

    for i, scale in enumerate(log_values):
        print(f"log stretch={scale}")
        img = ImageUtils.log_stretch(img, scale) # stretch
        # img = img / np.nanmax(img) # rescale to [0..1]
        log_images.append(img)
 
    # for i, scale in enumerate(mid_values):
    #     print(f"mid stretch={scale}")
    #     img = ImageUtils.enhance_midtones(img, shadow_threshold=0.1, shadow_strength=0.7, 
    #                                       highlight_threshold=0.9, highlight_strength=scale)
    #     img = img / np.nanmax(img) # rescale to [0..1]
    #     mid_images.append(img.copy())
 

    # Create the grid plot
    # ncols = max(len(asinh_images), len(log_images))
    ncols = max(len(asinh_images), len(mid_images))
    nrows = 2
    fig, axes = plt.subplots(nrows, ncols, figsize=(10, 8))

    # turn of axes for all cells
    for i in range(nrows):
        for j in range(ncols):
            axes[i,j].axis("off")

    for j, stretch in enumerate(asinh_values): 
        ax = axes[0, j]
        img = asinh_images[j]
        ax.imshow(img)  # Display the image
        ax.set_title(f"asinh:{stretch}", fontsize=8)  # Title for each image

    for j, stretch in enumerate(log_values): 
        ax = axes[1, j]
        img = log_images[j]
        ax.imshow(img)  # Display the image
        ax.set_title(f"log:{stretch}", fontsize=8)  # Title for each image

    
    # Adjust layout
    plt.tight_layout()
    plt.show()


#-----------------------------

if __name__ == '__main__':
    main()
