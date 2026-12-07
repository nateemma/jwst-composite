# test program for debugging masking using segment images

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


    print('\nLoading base image')
    # base_file = "NGC628/jw02107-c1019_t018_miri_f2100w_img.png"
    # base_file = "NGC628/jw01783-o908_t016_miri_f770w_img.png"
    # base_file = "NGC7320/jw02732-o002_t001_miri_f770w_img.png"
    # base_file = "NGC7320/jw03445-o001_t001_miri_f1000w_img.png"
    # base_file = "NGC628/jw01783-o908_t016_miri_f560w_img.png"
    # base_file = "NGC7320//jw02732-o006_t001_miri_f1000w_img.png"
    # base_file = "NGC628/jw01783-o908_t016_miri_f770w_img.png"
    # base_file = "NGC628/jw01783-o908_t016_miri_f770w_img.png"
    # base_file = "NGC2207/jw06553-o001_t001_miri_f1130w_img.png"
    # base_file = "CrabNebula/jw01714-o006_t005_nircam_f150w2-f162m_img.png"
    # base_file = "CrabNebula/jw01714-o006_t005_nircam_clear-f480m_img.png"
    # base_file = "CassiopeiaA/jw01947-o004_t002_miri_f560w_img.png"
    # base_file = "NGC7320/jw02732-o002_t001_miri_f770w_img.png"
    base_file = "NGC7320/jw02732-o001_t001_nircam_clear-f090w_img.png"

    base_img = FitsUtils.load_image(base_file, apply_norm=False, apply_color=True, 
                                    apply_mask=False, target_shape=target_shape)
 
    print('Loading segment image')
    segm_img = FitsUtils.get_segment_image(base_file, target_shape=target_shape)

    print('Creating masked image')
    # mask_img = FitsUtils.apply_segment_mask(base_img, base_file, mask_opacity=0.7)
    mask_img = FitsUtils.apply_segment_mask(base_img, base_file, mask_opacity=1.0)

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
