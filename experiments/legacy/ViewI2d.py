from astropy.io import fits
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from astropy.visualization import ZScaleInterval
from PIL import Image

# Normalize the enhanced data for visualization
def minmax_normalize(image):
    vmin = np.percentile(image, 1)
    vmax = np.percentile(image, 99.9)
    clipped = np.clip(image, vmin, vmax)
    return (clipped - vmin) / (vmax - vmin)

def zscore_normalize(image):
    """
    Standardize the image to have zero mean and unit variance.
    
    Parameters:
        image (ndarray): Input image.
    
    Returns:
        ndarray: Standardized image.
    """
    mean = np.nanmean(image)
    std = np.nanstd(image)
    return (image - mean) / (std + 1e-10)  # Avoid division by zero

def power_scale(image, power=2):
    """
    Apply power scaling to an image.

    Parameters:
        image (ndarray): The normalized input image (range [0, 1]).
        power (float): The power to which pixel values are raised.

    Returns:
        ndarray: Power-scaled image.
    """
    return np.power(image, power)

# Normalize the floating-point data to 0-255 for 8-bit
def normalize_to_8bit(image):
    scaled_image = (image - np.nanmin(image)) / (np.nanmax(image) - np.nanmin(image))  # Normalize to 0-1
    return (scaled_image * 255).astype(np.uint8)  # Scale to 0-255 and convert to 8-bit


def get_data(file_path):
    hdul = fits.open(file_path)

    # Inspect the FITS structure
    hdul.info()

    # Access the science data (usually in HDU 1)

    clip_min:float = 0.05
    sci_data = np.clip(hdul['SCI'].data, a_min=clip_min, a_max=1.0)
    # err_data = np.clip(hdul['ERR'].data, a_min=clip_min, a_max=1.0)
    # # data = hdul['AREA'].data
    # var_poisson = np.clip(hdul['VAR_POISSON'].data, a_min=clip_min, a_max=1.0)
    # var_rnoise = np.clip(hdul['VAR_RNOISE'].data, a_min=clip_min, a_max=1.0)
    # var_flat = np.clip(hdul['VAR_FLAT'].data, a_min=clip_min, a_max=1.0)

    hdul.close()

    # Clip the data to remove outliers
    # Replace NaN and Inf with the minimum valid value
    data_cleaned = np.nan_to_num(sci_data, 
                                 nan=0.0, 
                                 posinf=1.0, 
                                 neginf=0.0)

    # log_data = np.log10(data_cleaned + 1e-3)  # Offset to avoid log(0)
    # return log_data
    return data_cleaned

# Open the i2d file

# file_path = "MAST_2024-12-31T18_45_16.510Z/jw02732001001_02101_00001_nrcb2_i2d.fits"
# file_path = "StephansQuintet/jw02732002001_02101_00001_mirimage_i2d.fits"
# file_path = "NGC628/jw02107-o039_t018_miri_f770w_i2d.fits"
file_path = "NGC7320/jw02732-o001_t001_nircam_clear-f090w_segm.fits"
data = get_data(file_path)

# normalized_data = minmax_normalize(data_cleaned)

zscale = ZScaleInterval()
scaled_data = zscale(data)
# scaled_data = np.arcsinh(data)


# Define custom colormap
# colors = [(0, 0, 0), (0.75, 0.75, 0.75), (0.647, 0.165, 0.165), (1.0, 0.549, 0.0), (0.99, 0.99, 0.7), (0.99, 0.8, 0.8), (0.95, 0.95, 0.99)]

# Define colors for the colormap (deep space feel)
colors = [
    (0, 0, 0),        # Black (background)
    # (0.1, 0.1, 0.4),  # Deep blue
    (0.1, 0.1, 0.7),  # Deep blue
    (0.6, 0, 0.8),    # Purple
    (1, 0.8, 0),      # Golden yellow (stars)
    (1, 1, 1)         # White (brightest stars)
]

n_bins = 1024
custom_cmap = LinearSegmentedColormap.from_list("custom", colors, N=n_bins)

# Plot the image
plt.figure(figsize=(10, 8))


z1, z2 = zscale.get_limits(scaled_data)

plt.imshow(scaled_data, origin='lower', cmap=custom_cmap, vmin=z1, vmax=z2)
# plt.imshow(scaled_data, origin='lower', cmap='viridis', vmin=z1, vmax=z2)


plt.colorbar(label='Normalized Flux')

# plt.colorbar(label='Flux')
plt.title(file_path)
plt.xlabel('Pixels')
plt.ylabel('Pixels')
plt.show()

plt.axis('off')
plt.imsave('color_image.png', scaled_data)
