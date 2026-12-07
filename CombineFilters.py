# CombineFilters.py

import numpy as np
from astropy.io import fits
from astropy.visualization import make_lupton_rgb
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from astropy.visualization import ZScaleInterval

def get_data(file_path):
    hdul = fits.open(file_path)

    # Inspect the FITS structure
    hdul.info()

    # Access the science data (usually in HDU 1)
    # sci_data = hdul['SCI'].data[512:, 512:]
    # err_data = hdul['ERR'].data[512:, 512:]
    # # data = hdul['AREA'].data
    # var_poisson = hdul['VAR_POISSON'].data[512:, 512:]
    # var_rnoise = hdul['VAR_RNOISE'].data[512:, 512:]
    # var_flat = hdul['VAR_FLAT'].data[512:, 512:]
    sci_data = hdul['SCI'].data
    err_data = hdul['ERR'].data
    # data = hdul['AREA'].data
    var_poisson = hdul['VAR_POISSON'].data
    var_rnoise = hdul['VAR_RNOISE'].data
    var_flat = hdul['VAR_FLAT'].data

    hdul.close()

    # Calculate total variance
    total_variance = var_poisson + var_rnoise + var_flat

    # Avoid division by zero
    total_variance[total_variance == 0] = np.nan  # Handle zero variance

    # 1. Weighted combination of all data
    # data = sci_data / (err_data + total_variance + 1e-10)  # Weighted by error and variance
    # data = sci_data / (total_variance + 1e-10)  # Weighted by error and variance

    data = (sci_data + total_variance)

    # TEMP:
    data = sci_data


    # Clip the data to remove outliers
    # Replace NaN and Inf with the minimum valid value
    data_cleaned = np.nan_to_num(data, nan=np.nanmin(data), posinf=np.nanmin(data), neginf=np.nanmin(data))

    log_data = np.log10(data_cleaned + 1e-3)  # Offset to avoid log(0)
    # return data_cleaned
    return log_data

f_770 = "StephansQuintet/jw02732002001_02101_00001_mirimage_i2d.fits"
f_1000 = "StephansQuintet/jw02732002001_02103_00001_mirimage_i2d.fits"
f_1500 = "StephansQuintet/jw02732002001_02105_00001_mirimage_i2d.fits"

# Step 1: Load the i2d files for each filter
f770w = get_data(f_770)
f1000w = get_data(f_1000)
f1500w = get_data(f_1500)

zscale = ZScaleInterval()

# Step 2: Normalize the data (optional, but often helpful)
# f770w_norm = np.arcsinh(f770w)
# f1000w_norm = np.arcsinh(f1000w)
# f1500w_norm = np.arcsinh(f1500w)
clip_min = 0.2
f770w_norm = np.clip(zscale(f770w), a_min=clip_min, a_max=1.0)
f1000w_norm = np.clip(zscale(f1000w), a_min=clip_min, a_max=1.0)
f1500w_norm = np.clip(zscale(f1500w), a_min=clip_min, a_max=1.0)

# Step 3: Create the RGB composite using make_lupton_rgb
# rgb_image = make_lupton_rgb(f1500w_norm, f1000w_norm, f770w_norm, Q=10, stretch=0.5)
rgb_image = np.stack([f1500w_norm, f1000w_norm, f770w_norm], axis=-1)

# Step 4: Flip the image vertically and invert colors
# rgb_image = np.flipud(rgb_image)
# rgb_image = 255 - rgb_image

# DBG:
# rgb_image = f770w_norm
# rgb_image = f1000w_norm
# rgb_image = f1500w_norm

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

z1, z2 = zscale.get_limits(rgb_image)

# Step 4: Display the composite image
plt.figure(figsize=(10, 8))
# plt.imshow(rgb_image, cmap='viridis', vmin=z1, vmax=z2)
plt.imshow(rgb_image, cmap=custom_cmap, vmin=z1, vmax=z2)
plt.colorbar(label='Flux')
plt.title("Stephan's Quintet")
plt.show()

# Step 5: Save the composite image (optional)
plt.axis('off')
plt.imsave('composite.png', rgb_image)
