# reads JWST i2d files and creates greyscale images that are aligned to each other and placed in the correct locations
# This is intended to provide aligned images that can then be re-coloured, stacked/blended etc.

import sys
import os

from xgboost import DMatrix
from FitsUtils import data_to_image
import FitsUtils
import ImageUtils
from astropy.io import fits
from astropy.wcs import WCS
import numpy as np
import glob
import matplotlib.pyplot as plt
from PIL import Image

from astropy.visualization import ZScaleInterval
from reproject import reproject_interp
from reproject.mosaicking import find_optimal_celestial_wcs
from astropy.wcs.utils import skycoord_to_pixel
from astropy.coordinates import SkyCoord

from astropy.wcs.utils import proj_plane_pixel_scales
import astropy.units as u

from astropy.stats import sigma_clip
from astropy.visualization import simple_norm

from skimage import exposure  # scikit-image package

import FilterUtils


def print_header_info(hdr):
    print()
    print(f'file: {hdr["FILENAME"]}')
    print(f'  Target: {hdr["TARGNAME"]}')
    # print(f'  VISIT_ID: {hdr["VISIT_ID"]} PROGRAM: {hdr["PROGRAM"]} ')
    # print(f'  OBSERVTN: {hdr["OBSERVTN"]} VISIT: {hdr["VISIT"]} VISITGRP: {hdr["VISITGRP"]} ')
    # print(f'  SEQ_ID: {hdr["SEQ_ID"]} ACT_ID: {hdr["ACT_ID"]} EXPOSURE: {hdr["EXPOSURE"]} ')
    # print(f'  INSTRUME: {hdr["INSTRUME"]} DETECTOR: {hdr["DETECTOR"]} MODULE: {hdr["MODULE"]}')
    print(f'  Instrument: {hdr["INSTRUME"]}, Detector: {hdr["DETECTOR"]},  Filter: {hdr["FILTER"]}')
    # print(f'  CHANNEL: {hdr["CHANNEL"]} FILTER: {hdr["FILTER"]} PUPIL: {hdr["PUPIL"]}')
    print("")
    print(repr(hdr))


# Histogram equalization using scikit-image
def apply_hist_equalization(image):
    # Handle negative values
    offset = 0
    if np.min(image) < 0:
        offset = abs(np.min(image))
        image_positive = image + offset
    else:
        image_positive = image.copy()
    
    # Apply histogram equalization
    image_eq = exposure.equalize_hist(image_positive)
    
    '''
    # Display results
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6))
    
    # Original image (with simple normalization)
    vmin, vmax = np.percentile(image, [0.5, 99.5])
    im1 = ax1.imshow(image, origin='lower', cmap='viridis', vmin=vmin, vmax=vmax)
    ax1.set_title('Original with percentile normalization')
    plt.colorbar(im1, ax=ax1)
    
    # Histogram equalized image
    im2 = ax2.imshow(image_eq, origin='lower', cmap='viridis')
    ax2.set_title('Histogram equalized')
    plt.colorbar(im2, ax=ax2)
    
    plt.tight_layout()
    plt.show()
    
    '''
    return image_eq

def get_outlier_values(data, sigma=3.0):

    # use astropy routine to find clipped data
    clipped_data = sigma_clip(data, sigma=sigma, maxiters=5)
    
    # determine outlier boundaries
    if hasattr(clipped_data, 'mask') and not clipped_data.mask.all():
        # Use the non-clipped (non-outlier) data to determine bounds
        dmin = np.nanmin(clipped_data.compressed())
        dmax = np.nanmax(clipped_data.compressed())
        print(f' dmin:{dmin} dmax:{dmax}')
    else:
        # fallback to percentile values
        dmin, dmax = np.nanpercentile(data, [1.0, 99.0])
    
    return dmin, dmax

def clean_data(data):
    data_clean = data.copy()
    dmin = np.nanmin(data)
    dmax = np.nanmax(data)
    dmean = np.nanmedian(data)
    # data_clean = np.nan_to_num(data, nan=dmean, posinf=dmax, neginf=dmin)
    data_clean = np.nan_to_num(data, nan=dmin, posinf=dmax, neginf=dmax)

    # First apply sigma clipping to identify reasonable range
    # sigma = 3.2
    sigma = 3.0
    clipped_data = sigma_clip(data_clean, sigma=sigma, maxiters=5)
    
    # Clip outliers
    if clipped_data.mask.any():  # Check if we have any clipped values
        dmin = np.nanmin(clipped_data.compressed())
        dmax = np.nanmax(clipped_data.compressed())
        
        # Clip the extreme values in the copy
        data_clean[data_clean < dmin] = dmin
        data_clean[data_clean > dmax] = dmax

    return data_clean


def scale_segment_data(data):
    # scaled = data.copy()
    scaled = data.astype(np.float32)
    dmin = np.nanmin(scaled)
    # dmax = np.nanmax(scaled)

    _, dmax = np.nanpercentile(scaled, [0.5, 99.5])

    print(f'    dmin:{dmin} dmax:{dmax}')
    scaled = np.nan_to_num(scaled, nan=0.0, posinf=dmax, neginf=dmax)

    # Check if max_val is valid and non-zero
    if np.isfinite(dmax) and (dmax > dmin):
        scaled = (scaled - dmin) / (dmax - dmin)
        
    scaled = np.clip(scaled, 0.0, 1.0)
    return scaled


def scale_data(data, vmin, vmax, factor=1.0):
    scaled = data.astype(np.float32)
    # scaled = np.clip(scaled, vmin, vmax) # astro data, so just clip dark/bright objects
    scaled *= factor # filter-specific scaling


    minval = np.nanmin(scaled)
    maxval = np.nanmax(scaled)

    # scaled = clean_data(scaled)
    # Clip the extreme values 
    scaled[scaled < vmin] = vmin
    scaled[scaled > vmax] = vmax

    # if vmax > vmin:
    #     scaled = (scaled - vmin) / (vmax - vmin)
    # else:
    #     scaled = scaled / maxval
    scaled = (scaled - vmin) / vmax

    print(f'    vmin:{vmin} vmax:{vmax} factor:{factor} minval:{minval} maxval:{maxval}')
    # scaled = np.nan_to_num(scaled, nan=1.0, posinf=1.0, neginf=1.0)
    # scaled = np.clip(scaled, 0.0, 1.0)
    return scaled


def adjust_orientation(image, wcs):
    """Correct image orientation based on WCS CDELT values."""
    if wcs.wcs.has_cd():
        cd_matrix = wcs.wcs.cd
    else:
        cd_matrix = np.outer(wcs.wcs.cdelt, wcs.wcs.pc)  # Use PC and CDELT if CD is missing

    # Extract CDELT values
    cdelt1, cdelt2 = wcs.wcs.cdelt

    # Determine flipping based on CDELT
    flip_horizontal = cdelt1 > 0  # If RA increases to the right, we need to flip
    flip_vertical = cdelt2 < 0  # If DEC decreases downward, we need to flip

    if flip_horizontal:
        print("Flipping image horizontally to match astronomical conventions.")
        image = np.fliplr(image)
    if flip_vertical:
        print("Flipping image vertically to match astronomical conventions.")
        image = np.flipud(image)

    return image

#----------------------

def main():
    # Load all FITS files

    if len(sys.argv) > 1:
        subdir = sys.argv[1]
    else:
        subdir = 'NGC7320'

    # get the list of i2d.fits files, and sort based on filter type
    # it is important to blend the higher filters over the lower filters

    search_pattern = f"{subdir}/*.fits" # all files (including segm)

    # only the files matching process_pattern will be (re=)generated
    process_pattern = f"{subdir}/*.fits" # all files (including segm)
    # process_pattern = f"{subdir}/jw*_nircam*.fits" # only nircam files
    # process_pattern = f"{subdir}/jw*_miri*.fits" # only miri files
    # process_pattern = f"NGC7320/jw02732-o002_t001_miri_f770w_*.fits" # problem file for testing
    # process_pattern = f"NGC7320/jw02732-o006_t001_miri_f1000w_*.fits"

    # NOTE: we need to scan all files, even if we don't process them
    fits_list = sorted(glob.glob(search_pattern))
    fits_files = sorted(fits_list, key=FitsUtils.extract_filter_from_filename)

    process_list = sorted(glob.glob(process_pattern))
    process_files = sorted(process_list, key=FitsUtils.extract_filter_from_filename)

    # Collect data and WCS
    wcs_list = []
    data_wcs_pairs = []
    filter_list = []
    layer_names = []
    filtered_images = {}
    clip_min:float = 0.05

    global_min = 1000.0
    global_max = 0.0
    max_median = 0.0
    filter_median = {}
    filter_min = {}
    filter_max = {}
    filter_factor = {}
    filter_stretch = {}
    zscale = ZScaleInterval()

    for file in fits_files:

        print('\n\n=============================================')
        print(f'{file}')
        print('=============================================\n')

        data, wcs = FitsUtils.read_data_wcs(file)
        # if '_i2d' in file:
        #     data = clean_data(data)
        data_wcs_pairs.append((data, wcs))
        wcs_list.append(wcs)
        filter_name = FitsUtils.extract_filter_name_from_filename(file)
        filter_list.append(filter_name)


        # we collect stats on each file so that we can do a global adjustment later
        if '_i2d' in file:

            zmin, zmax = zscale.get_limits(data)

            # p1, p99 = np.nanpercentile(data, [1, 99])
            p1, p99 = np.nanpercentile(data, [0.5, 99.5])

            outmin, outmax = get_outlier_values(data, sigma=3.0)

            # update the min/max
            # data_min = zmin
            # data_max = zmax
            data_min = p1
            data_max = p99
            global_min = min(global_min, data_min)
            global_max = max(global_max, data_max)

            mmed = np.nanmedian(data)
            max_median = max(max_median, mmed)

            print(f'    zmin:{zmin} zmax:{zmax} p1:{p1} p99:{p99} outmin:{outmin} outmax:{outmax} mmed:{mmed}')

            if filter_name not in filter_median:
                filter_median[filter_name] = []
                filter_min[filter_name] = []
                filter_max[filter_name] = []

            filter_median[filter_name].append(mmed)
            filter_min[filter_name].append(data_min)
            filter_max[filter_name].append(data_max)

    # calculate filter factorsa nd stretch factors, relative to the 'brightest' filter
    for f in filter_median:
        # filter_factor[f] = max_median / np.max(filter_median[f])
        filter_factor[f] = global_max / np.max(filter_max[f])
        # # for log stretch:
        # filter_stretch[f] = np.log10((np.max(filter_max[f])-np.min(filter_min[f])) * filter_factor[f])
        # for asinh stretch:
        filter_stretch[f] = ((np.max(filter_max[f])-np.min(filter_min[f])) * filter_factor[f]) / 100.0
    #------------------------------

    # Get the smallest pixel scale from all images (excluding long-wavelength channels)
    pixel_scales = [proj_plane_pixel_scales(wcs) for wcs in wcs_list]
    pixel_scales_array = np.array(pixel_scales)
    optimal_pixel_scale = np.min(pixel_scales_array) * u.deg  # Convert to Astropy quantity with degrees unit

    # Find optimal WCS for mosaic
    mosaic_wcs, mosaic_shape = find_optimal_celestial_wcs(data_wcs_pairs, resolution=optimal_pixel_scale)

    print()
    print(f"mosaic_shape:{mosaic_shape}")
    print("mosaic_wcs:")
    print(f"{mosaic_wcs}")
    print()
    print(f'global_min:{global_min} global_max:{global_max}')
    print(f'filter factors: {filter_factor}')
    print(f'stretch factors: {filter_stretch}')
    print()

    # Initialize an array for the mosaic
    mosaic = np.zeros(mosaic_shape)
    mosaic_img = np.zeros((mosaic_shape[0], mosaic_shape[1], 4)) # RGBA
    mosaic_img[:, :, 3] = 1.0
    # mosaic_img = np.zeros((mosaic_shape[0], mosaic_shape[1], 3)) # RGB
    first_run = True
    num_files = len(fits_files)

    # re-project each image and save
    for i, filename in enumerate(fits_files):
        # if i > 1: # DEBUG
        #     break

        # if file is not in the process list then skip it
        if filename not in process_files:
            print(f'    Skipping {filename}')
            continue

        data_wcs = data_wcs_pairs[i]
        filename = fits_files[i]
        fname = filter_list[i]

        data = data_wcs[0]  # Image data
        wcs = data_wcs[1]  # WCS of the source image

        print()
        print("-----------------------")
        print(f'{filename} ({i+1}/{num_files})')
        print("-----------------------")

        # data = scale_data(data, global_min, global_max, filter_factor[fname])
        print(f'    file:{filename}')
        if 'segm' in filename:
            vmin = 0.0
            vmax = 1.0
            data = scale_segment_data(data)
        else:
            vmin = min(filter_min[fname])
            vmax = max(filter_max[fname])
            factor = 1.0
            # data = scale_data(data, min(filter_min[fname]), max(filter_max[fname]), factor)
            data = scale_data(data, vmin, vmax, factor)

        # print(data_wcs[1])

        # re-project the data into the mosaic space
        print('Re-projecting into mosaic space. This is s l o w ...')
        reproj_data, reproj_footprint = reproject_interp((data, wcs), mosaic_wcs, shape_out=mosaic_shape)


        if 'i2d' in filename:
            # Find the maximum value in the reprojected data
            max_value = np.nanmax(reproj_data)

            # Create a mask for all NaN values
            nan_mask = np.isnan(reproj_data)

            # Label connected NaN regions
            from scipy.ndimage import label
            labeled_nans, num_features = label(nan_mask)

            # Count the number of pixels in each labeled region
            from scipy.ndimage import sum as ndimage_sum
            region_sizes = ndimage_sum(np.ones_like(labeled_nans), labeled_nans, range(1, num_features + 1))

            # Find the largest region (likely the "outside" region)
            largest_region = np.argmax(region_sizes) + 1  # +1 because labels start at 1

            # Create mask for the largest NaN region (outside) and all other NaN regions (inside)
            outside_nans = labeled_nans == largest_region
            inside_nans = nan_mask & ~outside_nans

            # Fill the inside NaNs with the maximum value
            reproj_data[inside_nans] = max_value

            # Fill the outside NaNs with zero
            reproj_data[outside_nans] = 0.0

        reprojected_data = adjust_orientation(reproj_data, wcs)

        if 'segm' in filename:
            apply_cap = False
        else:
            apply_cap = True
        reprojected_img = data_to_image(reprojected_data, apply_norm=True, scale=1.0, apply_cap=apply_cap)

        print(f'mosaic_img:{mosaic_img.shape} reprojected_img:{reprojected_img.shape}')


        # create output name (similar to input file, in same directory)
        basename = os.path.basename(filename) 
        layer_name = basename.replace('_i2d', '_img').replace('.fits', '.png')
        save_file = f'{subdir}/{layer_name}'

        # Ensure values are in the range [0, 255] and convert to uint8
        if (reprojected_img.dtype == np.float64) or (reprojected_img.dtype == np.float32):
            c_img = (reprojected_img * 255).astype(np.uint8)
        else:
            c_img = reprojected_img
        save_image = Image.fromarray(c_img)


        # Save the image to a file
        print(f'Saving image for {fname} to {save_file}...')
        save_image.save(save_file)
        # plt.imsave(save_file, c_img, cmap="gray")

#-------------------------------------

main()

