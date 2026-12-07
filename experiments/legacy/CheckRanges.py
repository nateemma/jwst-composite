# reads JWST i2d files and assesses the dynamic range of each embedded image

import sys
import os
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

from tabulate import tabulate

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


#----------------------

# Load all FITS files

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'

# get the list of i2d.fits files, and sort based on filter type
# it is important to blend the higher filters over the lower filters

search_pattern = f"{subdir}/*_i2d.fits" # all i2d files
# search_pattern = f"{subdir}/*.fits" # all files (including segm)
# search_pattern = f"{subdir}/jw*_nircam*.fits" # only nircam files
# search_pattern = f"{subdir}/jw*_miri*.fits" # only miri files
# search_pattern = f"NGC7320/jw02732-o002_t001_miri_f770w_*.fits" # problem file for testing
# search_pattern = f"NGC7320/jw02732-o006_t001_miri_f1000w_*.fits"

i2d_list = sorted(glob.glob(search_pattern))
fits_files = sorted(i2d_list, key=FitsUtils.extract_filter_from_filename)

# Collect data and WCS
wcs_list = []
data_wcs_pairs = []
filter_list = []
layer_names = []
filtered_images = {}
clip_min:float = 0.05

global_min = 0.0
global_max = 0.0
max_median = 0.0
zscale = ZScaleInterval()

filter_median = {}
filter_min = {}
filter_max = {}
filter_factor = {}
filter_stretch = {}

# Placeholder for results to tabulate
file_results = []
filter_results = []
filter_rows = []

for file in fits_files:

    print('\n\n=============================================')
    print(f'{file}')
    print('=============================================\n')

    data, wcs = FitsUtils.read_data_wcs(file)
    data_wcs_pairs.append((data, wcs))
    wcs_list.append(wcs)
    filter_name = FitsUtils.extract_filter_name_from_filename(file)
    filter_list.append(filter_name)


    if '_i2d' in file:
        mmin = np.nanmin(data)
        mmax = np.nanmax(data)
        mmean = np.nanmean(data)
        mmed = np.nanmedian(data)
        zmin, zmax = zscale.get_limits(data)
        p1, p99 = np.nanpercentile(data, [1, 99])

        global_min = min(global_min, zmin)
        global_max = max(global_max, zmax)
        max_median = max(max_median, mmed)

        # Append results to the table
        file_results.append([file, mmin, mmax, mmean, mmed, zmin, zmax, p1, p99])

        if filter_name not in filter_median:
            filter_median[filter_name] = []
            filter_min[filter_name] = []
            filter_max[filter_name] = []

        filter_median[filter_name].append(mmed)
        filter_min[filter_name].append(p1)
        filter_max[filter_name].append(p99)

# calculate filter factors and create table
for f in filter_median:
    # med_scale = max_median / np.max(filter_median[f])
    filter_factor[f] = global_max / np.max(filter_max[f])
    # filter_factor[f] = med_scale * (np.max(filter_max[f]) - np.min(filter_min[f])) / (global_max-global_min)
    # # for log stretch:
    # filter_stretch[f] = np.log10((np.max(filter_max[f])-np.min(filter_min[f])) * filter_factor[f])
    # for asinh stretch:
    filter_stretch[f] = ((np.max(filter_max[f])-np.min(filter_min[f])) * filter_factor[f]) / 100.0

    # Prepare the rows for the filter table
    median = np.mean(filter_median[f])
    min_val = np.min(filter_min[f])
    max_val = np.max(filter_max[f])
    range_val = max_val - min_val
    filter_rows.append([filter_name, median, min_val, max_val, range_val, filter_factor[f], filter_stretch[f]])


print("-" * 85)

# Display the table with tabulate
table_headers = ["File", "Min", "Max", "Mean", "Median", "ZMin", "ZMax", "P1", "P99"]
print(tabulate(file_results, headers=table_headers, floatfmt=".4f"))

print("-" * 85)


# Define the headers for the table
filter_headers = ["Filter", "Median", "Min", "Max", "Range", "Factor", "Stretch"]

# Print the table
print(tabulate(filter_rows, headers=filter_headers, tablefmt="grid"))
# print(f'factors: {filter_factor}')
# print(f'stretch: {filter_stretch}')