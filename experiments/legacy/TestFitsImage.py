# test program for looking at images contained in FITS file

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

    global mode_list
    global subdir
    global target_shape


    def data_to_image(data):

        print(f'    data:{np.shape(data)} dtype:{data.dtype}')


        data_cleaned = data.astype(np.float32) / 255.0
        minval = np.nanmin(data)
        data_cleaned = np.nan_to_num(data_cleaned, nan=minval, posinf=minval, neginf=minval)

        # Convert to RGBA
        print(f'    {data_cleaned[0, 0]} dtype:{data_cleaned.dtype}')
        image = np.stack([data_cleaned] * 3 + [np.full_like(data_cleaned, 1.0)], axis=-1)
        print(f'    image:{np.shape(image)}')

        zscale = ZScaleInterval()
        vmin, vmax = zscale.get_limits(image)
        print(f'  vmin:{vmin} vmax:{vmax}')
        print("  Min:", np.min(image), " Max:", np.max(image))

        image = ImageUtils.zscale_normalize(image)
        return image


    print('\nLoading base image')
    # base_file = "NGC628/jw02107-c1019_t018_miri_f2100w_i2d.fits"
    # base_file = "NGC628/jw01783-o908_t016_miri_f770w_i2d.fits"
    base_file = "NGC7320/jw02732-o002_t001_miri_f770w_i2d.fits"
    # base_file = "NGC7320/jw03445-o001_t001_miri_f1000w_i2d.fits"

    base_data, _ = FitsUtils.read_fits(base_file)
    base_img = data_to_image(base_data)
    # base_img = ImageUtils.log_stretch(base_img)
    base_img = np.arcsinh(base_img)
 
    print('\nLoading segment image')
    segm_file = base_file.replace("_i2d", "_segm")
    segm_data, _ = FitsUtils.read_fits(segm_file)
    segm_img = data_to_image(segm_data)
    # segm_img = ImageUtils.log_stretch(segm_img)


    print('Creating masked image')
    mask_img = ImageUtils.mask_image(base_img, segm_img)

    # Create the grid plot
    fig, axes = plt.subplots(1, 3, figsize=(10, 10))

    zscale = ZScaleInterval()
    bmin, bmax = zscale.get_limits(base_img)
    smin, smax = zscale.get_limits(segm_img)
    mmin, mmax = zscale.get_limits(mask_img)
    axes[0].imshow(base_img, cmap='gray', vmin=bmin, vmax=bmax)
    axes[0].axis("off")
    axes[0].set_title("Base Image", fontsize=10)

    axes[1].imshow(segm_img, cmap='gray', vmin=smin, vmax=smax)
    axes[1].axis("off")
    axes[1].set_title("Segment Mask", fontsize=10)

    axes[2].imshow(mask_img, cmap='gray', vmin=mmin, vmax=mmax)
    axes[2].axis("off")
    axes[2].set_title("Masked Image", fontsize=10)

    
    # Adjust layout
    plt.tight_layout()
    plt.show()


#-----------------------------

if __name__ == '__main__':
    main()
