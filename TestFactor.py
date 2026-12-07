# test program for evaluating scale factor on images contained in FITS file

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
    scaled *= factor # filter-specific scaling
    if vmax > vmin:
        scaled = (scaled - vmin) / (vmax - vmin)
    minval = np.nanmin(scaled)
    maxval = np.nanmax(scaled)
    np.nan_to_num(scaled, nan=0.0, posinf=1.0, neginf=0.0)
    scaled = np.clip(scaled, 0.0, 1.0)
    return scaled


def main():

    global mode_list
    global subdir
    global target_shape


    print('\nLoading base image')
    base_file = "NGC7320/jw02732-o001_t001_nircam_clear-f090w_i2d.fits"

    fits_data, _ = FitsUtils.read_fits(base_file)

    factor_values = [0.3, 0.4, 0.5]
    stretch_factor = 1.5

    images = []


    # zscale = ZScaleInterval()
    # vmin, vmax = zscale.get_limits(fits_data)
    vmin, vmax = np.nanpercentile(fits_data, [1, 99])


    print('Creating images...')
    for i, factor in enumerate(factor_values):
        print(f"  factor={factor}")
        data = scale_data(fits_data, vmin, vmax, factor)
        data = np.nan_to_num(data, nan=0.001, posinf=0.9, neginf=0.9)
        image = np.stack([data] * 3 + [np.full_like(data, 1.0)], axis=-1)
        img = np.arcsinh(stretch_factor * image) # stretch
        img = img / np.nanmax(img) # rescale to [0..1]
        images.append(img.copy())
 

    # Create the grid plot
    # ncols = max(len(asinh_images), len(log_images))
    ncols = len(images)
    nrows = 1
    fig, axes = plt.subplots(nrows, ncols, figsize=(10, 8))

    print('Plotting images...')
    for i, factor in enumerate(factor_values): 
        ax = axes[i]
        ax.axis("off")
        img = images[i]
        ax.imshow(img)  # Display the image
        ax.set_title(f"{factor}", fontsize=8)  # Title for each image
    
    # Adjust layout
    plt.tight_layout()
    plt.show()


#-----------------------------

if __name__ == '__main__':
    main()
