import numpy as np
import astropy
import reproject
from astropy.io import fits
from astropy.wcs import WCS
from astropy.wcs.utils import proj_plane_pixel_scales
from reproject import reproject_interp, reproject_exact
from reproject.mosaicking import find_optimal_celestial_wcs, reproject_and_coadd
import astropy.units as u
import glob
import os

def group_by_filter(fits_files):
    """Group FITS files by their filter."""
    filter_groups = {}
    
    for file_path in fits_files:
        with fits.open(file_path) as hdul:
            filter_name = hdul[0].header.get('FILTER', 'UNKNOWN')
            if filter_name not in filter_groups:
                filter_groups[filter_name] = []
            filter_groups[filter_name].append(file_path)
    
    return filter_groups

def create_jwst_mosaic(fits_files, output_file='mosaic.fits'):
    """
    Create a mosaic from multiple JWST FITS files by determining the optimal WCS frame
    that encompasses all input images.
    
    Parameters:
    -----------
    fits_files : list
        List of paths to JWST FITS files to combine
    output_file : str
        Path to save the output mosaic
    """
    # List to store WCS and shape information for each file
    wcs_list = []
    shape_list = []
    data_list = []
    
    # First pass: collect WCS and shape information
    print("Reading FITS files...")
    for file_path in fits_files:
        try:
            with fits.open(file_path) as hdul:
                # JWST science data is in extension 1
                data = hdul[1].data
                header = hdul[1].header
                wcs = WCS(header)
                
                # Store the data and WCS info
                wcs_list.append(wcs)
                shape_list.append(data.shape)
                data_list.append(data)
                
                detector = header.get('DETECTOR', 'UNKNOWN')
                print(f"Processed: {os.path.basename(file_path)} - {detector}")
                
        except Exception as e:
            print(f"Error reading {file_path}: {str(e)}")
            continue
    
    if not wcs_list:
        raise ValueError("No valid FITS files were found")
    
    # Find optimal WCS for the mosaic
    print("Determining optimal WCS...")
    
    # For NIRCam short-wavelength channels, use their native pixel scale
    # Get the smallest pixel scale from all images (excluding long-wavelength channels)
    pixel_scales = [proj_plane_pixel_scales(wcs) for wcs in wcs_list]
    pixel_scales_array = np.array(pixel_scales)
    optimal_pixel_scale = np.min(pixel_scales_array) * u.deg  # Convert to Astropy quantity with degrees unit
    
    # print(f"Using pixel scale: {optimal_pixel_scale.to_string(decimal=True)}")
    print(f"Using pixel scale: {optimal_pixel_scale}")
    
    optimal_wcs, optimal_shape = find_optimal_celestial_wcs(
        input_data=[(data, wcs) for data, wcs in zip(data_list, wcs_list)],
        resolution=optimal_pixel_scale
    )

    print(f"Mosaic dimensions will be {optimal_shape} pixels")

    # Reproject and combine all images
    print("Creating mosaic...")
    '''
    # not working, need to come back and fix this
    array, footprint = reproject_and_coadd(
        input_data=[(data, wcs) for data, wcs in zip(data_list, wcs_list)],
        output_projection=new_optimal_wcs,
        output_shape=optimal_shape,
        reproject_function=reproject_interp,
        match_background=True,
    )

    '''
    # Reproject each image

    # Create the output array
    output_array = np.zeros(optimal_shape)
    output_footprint = np.zeros(optimal_shape)

    for data, wcs in zip(data_list, wcs_list):
        reprojected_data, reprojected_footprint = reproject_interp((data, wcs), optimal_wcs, shape_out=optimal_shape)
        # output_array += reprojected_data
        # output_footprint += reprojected_footprint
        output_array = (output_array + reprojected_data) / 2.0
        output_footprint = (output_footprint + reprojected_footprint) / 2.0

    # # Normalize the output array
    # output_array /= output_footprint

    array = output_array
    footprint = output_footprint
    # footprint = (output_footprint > 0).astype(float)
    
    # Create output FITS file
    print("Saving mosaic...")
    header = optimal_wcs.to_header()
    
    # Add metadata
    header['CREATOR'] = 'JWST Mosaic Script'
    header['NFILES'] = len(fits_files)
    
    # Create HDU and save
    hdu = fits.PrimaryHDU(data=array, header=header)
    hdu.writeto(output_file, overwrite=True)
    
    # Save the footprint (coverage map)
    footprint_file = output_file.replace('.fits', '_footprint.fits')
    fits.PrimaryHDU(data=footprint, header=header).writeto(footprint_file, overwrite=True)
    
    print(f"Mosaic saved to: {output_file}")
    print(f"Coverage map saved to: {footprint_file}")
    
    return array, footprint, optimal_wcs

def process_jwst_directory(data_dir, filter_pattern='*_cal.fits'):
    """
    Process all JWST FITS files in a directory to create mosaics by filter.
    
    Parameters:
    -----------
    data_dir : str
        Directory containing FITS files
    filter_pattern : str
        Pattern to match FITS files
    """
    # Get list of files
    files = glob.glob(os.path.join(data_dir, filter_pattern))
    
    if not files:
        raise ValueError(f"No files found matching pattern: {filter_pattern}")
    
    print(f"Found {len(files)} files matching pattern")
    
    # Group files by filter
    filter_groups = group_by_filter(files)
    
    # Process each filter separately
    for filter_name, filter_files in filter_groups.items():
        print(f"\nProcessing filter: {filter_name}")
        print(f"Number of files: {len(filter_files)}")
        
        # Create mosaic for this filter
        output_file = os.path.join(data_dir, f'mosaic_{filter_name}.fits')
        create_jwst_mosaic(filter_files, output_file)

if __name__ == "__main__":
    process_jwst_directory("NIRCam", "jw02732001001*_cal.fits")