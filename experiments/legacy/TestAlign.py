# test script for aligning NIRCam files

import sys
import os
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

def extract_filter_from_filename(filename):
    # Extract filter name (e.g., f090w, f1130w)
    filter_name = filename.split('_')[-2].split('-')[-1].upper()
    filter_number = int(''.join(c for c in filter_name if c.isdigit()))
    return filter_number


#----------------------

# Load all FITS files

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'

# get the list of i2d.fits files, and sort based on filter type
# it is important to blend the higher filters over the lower filters
i2d_list = glob.glob(f"{subdir}/*_i2d.fits")
fits_files = sorted(i2d_list, key=extract_filter_from_filename)

# Collect data and WCS
wcs_list = []
data_wcs_pairs = []
filter_list = []
layer_names = []
filtered_images = {}

for file in fits_files:
    with fits.open(file) as hdul:
        data = hdul[1].data
        wcs = WCS(hdul[1].header)
        data_wcs_pairs.append((data, wcs))
        wcs_list.append(wcs)
        filter_list.append(hdul[0].header["FILTER"])
        print()
        print(f"file: {file}")
        print(f"Data shape: {data.shape}")
        print(f"Pixel scale: {proj_plane_pixel_scales(wcs)}")
        print_header_info(hdul[0].header)

# For NIRCam short-wavelength channels, use their native pixel scale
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

# Initialize an array for the mosaic
mosaic = np.zeros(mosaic_shape)
mosaic_img = np.zeros((mosaic_shape[0], mosaic_shape[1], 4)) # RGBA
mosaic_img[:, :, 3] = 0.5
# mosaic_img = np.zeros((mosaic_shape[0], mosaic_shape[1], 3)) # RGB
first_run = True
num_files = len(fits_files)

# re-project the images onto the mosaic
for i, filename in enumerate(fits_files):
    # if i > 1: # DEBUG
    #     break

    data_wcs = data_wcs_pairs[i]
    filename = fits_files[i]
    fname = filter_list[i]

    data = data_wcs[0]  # Image data
    wcs = data_wcs[1]  # WCS of the source image

    print()
    print("-----------------------")
    print(f'{filename} ({i}/{num_files})')
    print("-----------------------")
    # print(data_wcs[1])

    # re-project the data into the mosaic space
    print('Re-projecting into mosaic space. This is   s l  o   w    ...')
    reprojected_data, _ = reproject_interp((data, wcs), mosaic_wcs, shape_out=mosaic_shape)

    colored_img = FilterUtils.filter_image(reprojected_data, fname)

    print(f'mosaic_img:{mosaic_img.shape} reprojected_data:{reprojected_data.shape} colored_img:{colored_img.shape}')

    #DEBUG: save intermediate files
    basename = os.path.basename(filename) 
    layer_name = basename.replace('_i2d', '_img').replace('.fits', '.png')
    # if layer_name in filtered_images:
    #     i = 0
    #     while layer_name in filtered_images:
    #         i = i + 1
    #         layer_name = f'{layer_name}_{i}'
    # save_file = f'{subdir}_{layer_name}.png'
    save_file = f'{subdir}{layer_name}'

    # Ensure values are in the range [0, 255] and convert to uint8
    if colored_img.dtype == np.float64:
        c_img = (colored_img * 255).astype(np.uint8)
    else:
        c_img = colored_img
    save_image = Image.fromarray(c_img)

    # # save int-based image for later use
    # filtered_images[layer_name] = c_img

    # Save the image to a file
    print(f'Saving image for {fname} to {save_file}...')
    save_image.save(save_file)

    if first_run:
        first_run = False
        mosaic_img = colored_img
    else:
        mosaic_img = FilterUtils.blend_images(mosaic_img, colored_img, mode="screen")
        # mosaic_img = FilterUtils.blend_images(mosaic_img, colored_img, mode="soft_light")
        # mosaic_img = FilterUtils.blend_images(mosaic_img, colored_img, mode="overlay")

    '''
    # create a photoshop file with each image being a layer
    #layer_names = np.array(sorted(filtered_images.keys()))
    layer_images = np.array([filtered_images[k] for k in layer_names], dtype=object)
    psd_file = f"{subdir}.psd"
    print(f'Saving all filtered images to photoshop file: {psd_file}')
    FilterUtils.create_overlay_psd(layer_images, psd_file, layer_names)

    '''

# Display the results

# TODO: flip image?

zscale = ZScaleInterval()
z1, z2 = zscale.get_limits(mosaic_img)
plt.figure(figsize=(10, 10))
plt.imshow(mosaic_img, cmap="viridis", vmin=z1, vmax=z2)
plt.axis("off")
plt.show()

save_name = f'{subdir}.png'
print(f'saving image to: {save_name}')
plt.imsave(save_name, mosaic_img)
