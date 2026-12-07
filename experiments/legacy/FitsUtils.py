# Utilities for dealing with .fits files

import sys
import os
import numpy as np
import glob
import re
import LayerUtils
from astropy.io import fits
from astropy.wcs import WCS
from astropy.visualization import simple_norm
import matplotlib.pyplot as plt
from skimage.transform import resize
from scipy.ndimage import binary_fill_holes
from astropy.visualization import ZScaleInterval
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops
import ImageUtils
import FilterUtils

#----------------------------------------------------------

# file naming

def extract_filter_name_from_filename(filename):
    # Extract filter name (e.g., f090w, f1130w)
    base = os.path.basename(filename)

    # Regex to match filter names with a number directly after "f" and either _ or - on either side
    match = re.search(r'[_-](f\d\w*)[_-]', base)
    if match:
        return match.group(1).upper()
    else:
        print(f'  *** WARNING: Unknown filter: {filename}')
        return ""
    
    '''
    if ("_img" in filename) or ("_segm" in filename) or ("_i2d" in filename):
        f_idx = -2
    else:
        f_idx = -1

    base = re.sub(r"_sub\d{3}", "", base) # remove _subNNN
    base = re.sub(r"-sub\d{3}", "", base) # remove -subNNN
    # print(f'base: {base}')

    f_split = base.upper().split('_')[f_idx].split('-')
    # print(f'f_split: {f_split}')
    
    f_name = f_split[-1].split(".")[0].split("_")[0]
    # print(f'filter_name:{f_name}')
    
    if f_name[0] != 'F':
        print(f'  *** ERROR: unknown filter: {filename}')
        return "" 
    
    return f_name

    '''
    
def extract_filter_from_filename(filename):

    filter_number = 0
    f_name = extract_filter_name_from_filename(filename)
    if len(f_name) > 0:
        # Regex to capture the numeric portion directly after 'F'
        match = re.search(r'F(\d+)', f_name, re.IGNORECASE)
        if match:
            filter_number = int(match.group(1))
    # print(f'filter_number:{filter_number}')
    return filter_number

def extract_bw_from_filename(filename):
    f_name = extract_filter_name_from_filename(filename)
    if len(f_name) == 0:
        return 0
    else:
        return FilterUtils.get_filter_bandwidth(f_name.upper())

def get_image_list(search_pattern):
    img_list = glob.glob(search_pattern) # restricted list for DEBUG
    img_list = sorted(img_list, key=extract_filter_from_filename, reverse=False)
    # img_list = sorted(img_list, key=extract_bw_from_filename, reverse=True)
    return img_list

#----------------------------------------------------------

# JWST FITS files

def read_fits(filename):
    with fits.open(filename) as hdul:
        data = hdul['SCI'].data
        data = data.astype(np.float32)
        # header = hdul['SCI'].header
        header = hdul[0].header
        print_header_info(header)
        # filtered_data = FilterUtils.filter_image(data, header['FILTER'])
    # return filtered_data, header
    return data, header

def read_data_wcs(filename):
    with fits.open(filename) as hdul:
        data = hdul['SCI'].data
        data = data.astype(np.float32)
        # data = np.nan_to_num(data, nan=np.nanmin(data), posinf=np.nanmax(data), neginf=np.nanmin(data))
        # data = np.clip(data, 0.0, None)
        wcs = WCS(hdul['SCI'].header)
        # header = hdul['SCI'].header
        header = hdul[0].header
        # print_header_info(header)

    # return filtered_data, header
    return data, wcs


def get_image(filepath):
    data, _ = read_fits(filepath)
    # fname = hdr["FILTER"]
    # wmin, _, _ = FilterUtils.get_filter_wavelengths(fname)
    # # DEBUG: only use similar filters (because images should align)
    # # if (wmin > 0) and (wmin < 2400): # shortwave nircam
    # # if (wmin > 2400) and (wmin < 5200): # longwave nircam
    # if (wmin > 5200): # miri
    #     return data
    # else:
    #     print(f'Ignoring filter: {fname}')
    #     print()
    #     return None
    return data

def data_to_image(data, apply_norm=False, scale=1.0, apply_cap=True):

    '''
    # print(f'    data:{np.shape(data)} dtype:{data.dtype}')

    # data_cleaned = data.astype(np.float32) / 255.0
    maxval = np.nanmax(data)
    data_cleaned = np.nan_to_num(data, nan=0.0, posinf=maxval, neginf=maxval)

    # Convert to RGBA
    # print(f'    {data_cleaned[0, 0]} dtype:{data_cleaned.dtype}')
    image = np.stack([data_cleaned] * 3 + [np.full_like(data_cleaned, 1.0)], axis=-1)

    '''

    # Store a mask of NaN values before cleaning data
    nan_mask = np.isnan(data)
    
    # Clean data
    maxval = np.nanmax(data)
    data_cleaned = np.nan_to_num(data, nan=0.0, posinf=maxval, neginf=maxval)
    
    
    # Create alpha channel: 1.0 for normal values, 0.0 for NaN values
    alpha = np.ones_like(data_cleaned)
    alpha[nan_mask] = 0.0

    # Fill any holes inside the mask to create a contiguous mask area
    inside_mask = ~binary_fill_holes(nan_mask)

    '''
    # Set all RGBA channels to 0.95 inside the mask
    hole_mask = (alpha[inside_mask] < 0.1)
    alpha[hole_mask] = 0.95  
    data_cleaned[hole_mask] = 0.95 
    ''' 

    # Create RGB channels
    rgb = np.stack([data_cleaned] * 3, axis=-1)
    
    # Combine RGB and alpha
    image = np.concatenate([rgb, alpha[..., np.newaxis]], axis=-1)

    # print(f'    image:{np.shape(image)}')

    if apply_norm:

        # print(f"Applying log stretch={scale}")
        # image = ImageUtils.log_stretch(image, scale=scale)

        print(f"Applying arcsinh stretch={scale}")
        # image = np.arcsinh(scale * image) # reduce highlights
        image = ImageUtils.asinh_stretch(image, scale)

        # print("Applying minmax normalisation")
        # image = ImageUtils.minmax_normalize(image)

        # print("Rescaling/Normalising")
        # # image = ImageUtils.rescale_image(image)
        # if apply_cap:
        #     image = ImageUtils.capped_normalize(image, cap=0.95)
        # else:
        #     image = ImageUtils.capped_normalize(image, cap=1.0)

        # zscale = ZScaleInterval()
        # vmin, vmax = zscale.get_limits(image)
        # print(f'  vmin:{vmin} vmax:{vmax}')
        # print("  Min:", np.min(image), " Max:", np.max(image))

        # image = ImageUtils.zscale_normalize(image)


    return image


def print_header_info(hdr):
    print(f'file: {hdr["FILENAME"]}')
    print(f'  TARGNAME: {hdr["TARGNAME"]}')
    print(f'  VISIT_ID: {hdr["VISIT_ID"]} PROGRAM: {hdr["PROGRAM"]} ')
    print(f'  OBSERVTN: {hdr["OBSERVTN"]} VISIT: {hdr["VISIT"]} VISITGRP: {hdr["VISITGRP"]} ')
    print(f'  SEQ_ID: {hdr["SEQ_ID"]} ACT_ID: {hdr["ACT_ID"]} EXPOSURE: {hdr["EXPOSURE"]} ')    # print(f'  INSTRUME: {hdr["INSTRUME"]} DETECTOR: {hdr["DETECTOR"]} MODULE: {hdr["MODULE"]}')
    print(f'  INSTRUME: {hdr["INSTRUME"]} DETECTOR: {hdr["DETECTOR"]}  FILTER: {hdr["FILTER"]}')
    # print(f'  CHANNEL: {hdr["CHANNEL"]} FILTER: {hdr["FILTER"]} PUPIL: {hdr["PUPIL"]}')
    print('')

def print_hdul_info(hdul):
    print('\n\n--------------------------')
    print('HDU List info:')
    print(hdul.info())
    print('\n\n--------------------------')
    print("HDU List 'PRIMARY'].header:")
    print(repr(hdul['PRIMARY'].header))
    print('\n\n--------------------------')
    # print("HDU List 'SCI'].header:")
    # print(repr(hdul['SCI'].header))
    print('\n\n')

#----------------------------------------------------------

# image files


def calculate_dimensions(original_shape: tuple, target_len=512) -> tuple:
    """
    Calculate new dimensions where the shortest spatial dimension (height/width) is target_len pixels
    while maintaining aspect ratio. Handles both 2D and 3D arrays.
    
    Parameters:
        original_shape (tuple): Original dimensions as either:
            - (height, width) for 2D arrays
            - (height, width, channels) for 3D arrays
        target length for shortest side
        
    Returns:
        tuple: New dimensions (height, width)
    """
    # Extract spatial dimensions (height, width), ignoring channels if present
    if len(original_shape) == 3:
        height, width = original_shape[:2]
    else:
        height, width = original_shape
    
    # Calculate aspect ratio
    aspect_ratio = width / height
    
    if height <= width:
        # Height is shortest dimension
        new_height = target_len
        new_width = int(round(target_len * aspect_ratio))
    else:
        # Width is shortest dimension
        new_width = target_len
        new_height = int(round(target_len / aspect_ratio))
    
    return (new_height, new_width)


def load_image_file(file_path, norm=False, stretch=False, target_shape=None):

    print(f'  Loading image file: {file_path}')
    Image.MAX_IMAGE_PIXELS = None # no limit on size
    
    if os.path.exists(file_path):
        img = Image.open(file_path).convert('RGBA')
        data = np.array(img, dtype=np.float32) / 255.0

        # Handle NaN and inf values
        data = np.nan_to_num(data, nan=1.0, posinf=1.0, neginf=1.0)
    
        # if stretch:
        #     # stretch data a little to reduce highlights (do not use for masks)
        #     data = np.arcsinh(data)
        #     # data = ImageUtils.log_stretch(data, scale=1.5)

        # # Normalise
        # if norm:
        #     # data = ImageUtils.zscale_normalize(data)
        #     data = ImageUtils.minmax_normalize(data)

        if norm or stretch:
            image = ImageUtils.asinh_stretch(image, 1.0)

        # if no target shape supplied, or image is already the same size, then don't resize:
        if (target_shape is not None) and (not np.array_equal(np.array(target_shape), np.array(data.shape))):
            # Resize image

            # Create PIL image for resizing
            img = Image.fromarray((data * 255).astype(np.uint8))
        
            target_size = calculate_dimensions(np.shape(img), target_len=min(target_shape[0], target_shape[1]))
            print(f'  Resize {np.shape(img)} -> {target_size}')
            img = img.resize(target_size, Image.Resampling.LANCZOS)
        
            # Convert back to numpy array
            data = np.array(img, dtype=np.float32) / 255.0

    else:
        print(f'    *** file not found: {file_path}')
        return None

    
    return data


def load_image(filepath, apply_norm=False, apply_color=False, apply_mask=False, target_shape=None, colormap=""):

    # if 'miri' in filepath:
    #     use_norm = True
    # else:
    #     use_norm = apply_norm
    use_norm = apply_norm
    img = load_image_file(filepath, norm=use_norm, stretch=use_norm, target_shape=target_shape)

    if img is not None:
        # # convert to perceptual greyscale
        # img = ImageUtils.perceptual_greyscale(img)

        if apply_color:
            if len(colormap) > 0:
                print(f'  color map: {colormap}')
                img = FilterUtils.apply_colormap(img, colormap)
            else:
                f_name = extract_filter_name_from_filename(filepath)
                img = FilterUtils.color_image(img, f_name)

        if apply_mask:
            # if 'nircam' in filepath:
            #     mask_opacity = 0.6
            # else:
            #     mask_opacity = 1.0
            mask_opacity = 1.0 #DEBUG
            img = apply_segment_mask(img, filepath, mask_opacity=mask_opacity)
            # img = apply_segment_mask(img, filepath)

    return img

#----------------------------------------------------------

# Segment files

def get_segment_filename(filepath):
    if "_img" in filepath:
        return filepath.replace("_img", "_segm")
    else:
        return ""


def get_segment_image(filepath, target_shape=None):

    segm_filepath = get_segment_filename(filepath)
    
    if (len(segm_filepath) > 0) and os.path.exists(segm_filepath):
        # generate masked overlay from segment file
        # segm_img = load_image_file(segm_filepath, target_shape=img.shape, norm=False)

        # print(f'  Loading segment file: {segm_filepath}')
        # segm_img = load_image_file(segm_filepath, target_shape=target_shape, norm=True)
        segm_img = load_image_file(segm_filepath, target_shape=target_shape, norm=False, stretch=False)
        
        # Find nearly black pixels (all RGB values close to 0)
        rgb = segm_img[..., :3]
        black_mask = np.all(rgb < 0.3, axis=-1)
        segm_img[black_mask] = 0.0

        ''''''
        # the background is white, so set all surrounding pixels to transparent
        # Extract RGBA channels
        r, g, b, a = segm_img[..., 0], segm_img[..., 1], segm_img[..., 2], segm_img[..., 3]

        # Create a mask for the actual mask area (non-white pixels)
        mask_area = (r != 1.0) | (g != 1.0) | (b != 1.0)

        # Fill any holes inside the mask to create a contiguous mask area
        filled_mask = binary_fill_holes(mask_area)

        # Create an inverse mask for outside the mask area
        outside_mask = ~filled_mask

        # Set all RGBA channels to 0 outside the mask
        segm_img[outside_mask] = 0.0  # This sets R, G, B, A to 0 for pixels outside the mask

        ''''''

        return segm_img
    else:
        print(f'  Segment file not found for: {filepath} (not necessarily an error)')
        return None

# checks for segment mask for this file and applies it if found
def apply_segment_mask(img, filepath, mask_opacity=1.0):

    if mask_opacity < 0.01:
        return img
    
    segm_img = get_segment_image(filepath, target_shape=img.shape)
    if segm_img is not None:

        print(f'  Applying segment mask. opacity:{mask_opacity}')
        masked_img = ImageUtils.mask_image(img, segm_img, opacity=mask_opacity)
    else:
        print(f'  Segment file not found for: {filepath} (this not necessarily an error)')
        return img
    
    return masked_img

def get_base_image_filename(dirpath):
    # get list of images for NIRCam and choose the lowest frequency
    img_list = get_image_list(f"{dirpath}/jw*_nircam*_img.png") 
    if len(img_list) > 0:
        return img_list[0]
    else:
        print(f'No NIRCam images found in {dirpath}')
        return ""

def get_background_image(dirpath, apply_norm=False, apply_color=False, target_shape=None):

    # check to see if compound image is already available
    nircam_composite = f'{dirpath}/nircam.png'
    if os.path.exists(nircam_composite):
        # b_img = load_image_file(nircam_composite, norm=False, stretch=True, target_shape=target_shape)
        b_img = load_image_file(nircam_composite, norm=apply_norm, stretch=apply_norm, target_shape=target_shape)
        # if apply_norm:
        #     # b_img = ImageUtils.zscale_normalize(b_img)
        #     b_img = ImageUtils.minmax_normalize(b_img)

        if apply_color:
            cmap = FilterUtils.get_background_colormap()
            intensity = ImageUtils.get_luminance(b_img)
            c_img = cmap(intensity)
            c_img[:, :, 3] = b_img[:, :, 3] # copy original alpha
            b_img = c_img
    else:
        # No, create one

        # get list of images for NIRCam and combine
        b_file = get_base_image_filename(dirpath) 
        if len(b_file) > 0:
            print(f'  background image: {b_file}')

            # back = load_image(b_file, apply_norm=True, apply_color=apply_color, apply_mask=False, target_shape=target_shape)
    
            back = load_image(b_file, apply_norm=True, apply_color=False, apply_mask=False, target_shape=target_shape)
            back = ImageUtils.trim_blacks(back, threshold=0.1)

            masked_img = apply_segment_mask(back, b_file)
            masked_img[:, :, 3] = 1.0

            if apply_color:
                f_name = extract_filter_name_from_filename(b_file)
                masked_img = FilterUtils.color_image(masked_img, f_name)

            # b_img = ImageUtils.blend_images(back, masked_img, mode="normal", opacity=0.5)
            b_img = ImageUtils.blend_images(back, masked_img, mode="multiply", opacity=0.7)
            # b_img = ImageUtils.blend_images(b_img, masked_img, mode="normal") # apply again

            # b_img = back
            b_img[:, :, 3] = 1.0 # background, so can't have transparent pixels)

        else:
            b_img = None

    return b_img


#----------------------------------------------------------

# creates a composite image of all available NIRCam image files
def create_nircam_composite(subdir, apply_color=False, mask_opacity=0.0, target_shape=None):

    search_pattern = f'{subdir}/*nircam*_img.png'
    nircam_files = get_image_list(search_pattern)

    num_files = len(nircam_files)
    image_count = 0
    if num_files > 0:
        print(f'  Combining {num_files} NIRCam images')
        composite = None

        for i, file in enumerate(nircam_files):

            f_name = extract_filter_name_from_filename(file)
            print(f'\n  ({i+1}/{num_files}): {file} Filter:{f_name}')

            # image = load_image_file(file, norm=False, stretch=True, target_shape=target_shape)
            image = load_image_file(file, norm=False, stretch=False, target_shape=target_shape)
            if image is not None:
                # image = ImageUtils.perceptual_greyscale(image)
                image_count += 1

                if apply_color:
                    image = FilterUtils.color_image(image, f_name)

                if mask_opacity > 0.0:
                    image = apply_segment_mask(image, file, mask_opacity=mask_opacity)
                    # image[:, :, 3] = 1.0

                # # make sure image is mormalised (helps restrict saturation of highlights)
                # image = ImageUtils.asinh_stretch(image, factor=1.0)
                # image = ImageUtils.asinh_stretch(image, factor=0.5)

                # if first image then set as base, otherwise blend
                if composite is None:
                    composite = image
                else:
                    # just add images and normalise later
                    composite = ImageUtils.add_weighted_images(composite, image)
                
                composite = ImageUtils.capped_normalize(composite, 0.98)

            else:
                print(f'    *** Error loading {file}')

        # ensure that image is scaled
        print(f'    Processed {image_count} files')
        composite = composite / image_count # average
        composite[:, :, 3] = 1.0 # background, so need alpha to be 1.0
        # composite = ImageUtils.asinh_stretch(composite, factor=1.0)
        composite = ImageUtils.capped_normalize(composite, 0.98)

    else:
        print(f'*** No NIRCam images found in directory: {subdir}')
        return None
    
    return composite