import numpy as np
import glob
from astropy.io import fits
from astropy.visualization import simple_norm
import matplotlib.pyplot as plt
from skimage.transform import resize
from astropy.visualization import ZScaleInterval
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops

def read_fits(filename):
    with fits.open(filename) as hdul:
        data = hdul['SCI'].data
        # header = hdul['SCI'].header
        header = hdul[0].header
        print_header_info(header)
        filtered_data = filter_image(data, header['FILTER'])
    return filtered_data, header

def print_header_info(hdr):
    print(f'file: {hdr["FILENAME"]}')
    print(f'  TARGNAME: {hdr["TARGNAME"]}')
    print(f'  VISIT_ID: {hdr["VISIT_ID"]} PROGRAM: {hdr["PROGRAM"]} ')
    print(f'  OBSERVTN: {hdr["OBSERVTN"]} VISIT: {hdr["VISIT"]} VISITGRP: {hdr["VISITGRP"]} ')
    print(f'  SEQ_ID: {hdr["SEQ_ID"]} ACT_ID: {hdr["ACT_ID"]} EXPOSURE: {hdr["EXPOSURE"]} ')
    print(f'  INSTRUME: {hdr["INSTRUME"]} DETECTOR: {hdr["DETECTOR"]} MODULE: {hdr["MODULE"]}')
    print(f'  CHANNEL: {hdr["CHANNEL"]} FILTER: {hdr["FILTER"]} PUPIL: {hdr["PUPIL"]}')
    print('')

def blend_images(base, overlay, mode="overlay"):
    """
    Blends multiple RGBA images using a specified blend mode.

    Parameters:
    - image_arrays: List of NumPy arrays (H, W, 4) representing images.
    - mode: Blend mode to use ("multiply", "screen", "overlay", etc.).

    Returns:
    - Composite image as a NumPy array (H, W, 4).
    """

    image_arrays = [base, overlay]

    # Start with the first image as the base
    # composite = image_arrays[0].astype(np.float32) / 255.0
    composite = image_arrays[0].astype(np.float32)

    # Blend each subsequent image
    for overlay in image_arrays[1:]:
        # overlay = overlay.astype(np.float32) / 255.0
        overlay = overlay.astype(np.float32)

        if mode == "multiply":
            composite[..., :3] *= overlay[..., :3]

        elif mode == "screen":
            composite[..., :3] = 1 - (1 - composite[..., :3]) * (1 - overlay[..., :3])

        elif mode == "overlay":
            mask = composite[..., :3] < 0.5
            composite[..., :3] = np.where(
                mask,
                2 * composite[..., :3] * overlay[..., :3],
                1 - 2 * (1 - composite[..., :3]) * (1 - overlay[..., :3])
            )
            
        elif mode == "soft_light":
            composite[..., :3] = np.where(
                overlay[..., :3] < 0.5,
                composite[..., :3] * (composite[..., :3] + 2 * overlay[..., :3] * (1 - composite[..., :3])),
                composite[..., :3] + (2 * overlay[..., :3] - 1) * (np.sqrt(composite[..., :3]) - composite[..., :3])
            )

        elif mode == "normal_opacity":
            # Blend using opacity
            opacity=0.5
            composite[..., :3] = (1 - opacity) * composite[..., :3] + opacity * overlay[..., :3]

        # Add other modes if needed

        # Blend alpha channels (premultiplied alpha)
        composite[..., 3] = 1 - (1 - composite[..., 3]) * (1 - overlay[..., 3])

    # Scale back to 0-255 range
    # return (composite * 255).astype(np.uint8)
    return composite

def infrared_to_rgb(wavelength):
    """Convert NIRCam wavelengths to visible RGB colors."""
    # Normalize wavelength to 0-1 range across all NIRCam filters
    min_wave, max_wave = 700, 5200  # nm
    normalized = (wavelength - min_wave) / (max_wave - min_wave)
    
    # Create a color gradient from blue to red
    if normalized < 0.5:
        r = 2 - normalized * 2
        g = 1
        b = (normalized - 0.5) * 2
    else:
        r = 1
        g = normalized * 2
        b = 0
    
    return (r, g, b)


def nircam_to_rgb(wavelength):
    """Convert NIRCam wavelengths to visible RGB colors."""

    # Note that the frequencies and colors are taken from the JWST NIRCam filter page

    # Define color stops
    color_stops = [

        (0,  (0.0, 0.0, 0.0)),

        # Short Wave filters
        (700,  (0.42, 0.4, 0.81)),  # 'F070W'
        (900,  (0.42, 0.4, 0.93)),  # 'F090W'
        (1150, (0.43, 0.43, 1.0)),  # 'F115W'
        (1400, (0.43, 0.56, 1.0)),  # 'F140W'
        (1500, (0.43, 0.61, 1.0)), # 'F150W'
        (1620, (0.43, 0.69, 1.0)),  # 'F162M'
        (1640, (0.43, 0.70, 1.0)),  # 'F164N'
        (1820, (0.44, 0.81, 1.0)),  # 'F182M'
        (1870, (0.44, 0.83, 1.0)),  # 'F187N'
        (2000, (0.44, 0.88, 1.0)),  # 'F200W'
        (2100, (0.45, 0.95, 0.97)),  # 'F210M'
        (2120, (0.46, 0.97, 0.96)),  # 'F212N'

        # Long Wave filters
        (2500, (0.59, 1.0, 0.779)),  # 'F250M'
        (2770, (0.71, 1.0, 0.67)),  # 'F277W'
        (3000, (0.79, 1.0, 0.59)),  # 'F300M'
        (3220, (1.0, 0.95, 0.43)),  # 'F322W2'
        (3230, (0.89, 1.0, 0.49)),  # 'F323N'
        (3350, (0.95, 1.0, 0.45)),  # 'F335M'
        (3560, (1.0, 0.88, 0.42)),  # 'F356W'
        (3600, (1.0, 0.88, 0.42)),  # 'F360M'
        (4050, (0.99, 0.65, 0.42)),  # 'F405N'
        (4100, (0.99, 0.65, 0.42)),  # 'F410M'
        (4300, (0.99, 0.54, 0.42)),  # 'F430M'
        (4440, (0.99, 49, 0.42)),  # 'F444W'
        (4600, (0.91, 0.41, 0.42)),  # 'F460M'
        (4660, (0.89, 0.41, 0.42)),  # 'F466N'
        (4700, (0.85, 0.41, 0.42)),  # 'F470N'
        (4800, (0.80, 0.41, 0.42)),    # 'F480M'

        (5000,  (1.0, 1.0, 1.0)),
    ]
    
    # Find the two color stops that the wavelength falls between
    for i, (wave, color) in enumerate(color_stops):
        if wavelength <= wave:
            if i == 0:
                return color
            prev_wave, prev_color = color_stops[i-1]
            break
    else:
        return color_stops[-1][1]
    
    # Interpolate between the two colors
    t = (wavelength - prev_wave) / (wave - prev_wave)
    r = prev_color[0] + t * (color[0] - prev_color[0])
    g = prev_color[1] + t * (color[1] - prev_color[1])
    b = prev_color[2] + t * (color[2] - prev_color[2])
    
    return (r, g, b)

def filter_image(data, filter):

    # NIRCam images are arranged (y, x), so transpose
    img_data = np.array(data).T

    '''
    # Approach 1
    # Get filter wavelength range (in nanometers)
    filter_ranges = {
        'F090W': (795, 900, 1005),
        'F150W': (1305, 1500, 1695),
        'F200W': (1750, 2000, 2250),
        'F277W': (2415, 2770, 3125),
        'F356W': (3110, 3560, 4010),
        'F444W': (3880, 4440, 5020)
    }

    min_wvlen, mid_wvlen, max_wvlen = filter_ranges[filter]

    # print(f'filter: {filter} min_wavelength:{min_wavelength} max_wavelength:{max_wavelength}')

    # Create color map
    # colors = [nircam_to_rgb(w) for w in np.linspace(min_wavelength, max_wavelength, 256)]
    colors = (
        [(0.0, 0.0, 0.0)]
        # + [nircam_to_rgb(w) for w in np.linspace(min_wavelength, max_wavelength, 2)]
        # + [nircam_to_rgb(min_wvlen)]
        + [nircam_to_rgb(mid_wvlen)]
        # + [nircam_to_rgb(max_wvlen)]
        + [(1.0, 1.0, 1.0)]
    )
    # print(colors)
    color_map = LinearSegmentedColormap.from_list("custom", colors, N=256)

    # Apply colormap to data
    zscale = ZScaleInterval()
    normalized_data = zscale(data)
    colored_image = color_map(normalized_data)
    # print(f'img:{colored_image.shape}')

    '''



    '''
    # Approach 2

    # Define color mapping for NIRCam filters
    filter_colors = {
        'F090W': [0, 0, 1],    # Blue
        'F150W': [0, 1, 1],    # Cyan
        'F200W': [0, 1, 0],    # Green
        'F277W': [1, 1, 0],    # Yellow
        'F356W': [1, 0.5, 0],  # Orange
        'F444W': [1, 0, 0]     # Red
    }

    zscale = ZScaleInterval()
    # normalized_data = zscale(data)
    vmin, vmax = zscale.get_limits(data)
    normalized_data = np.clip((data - vmin) / (vmax - vmin), 0, 1)

    # Create colored image
    # colored_image = np.dstack([normalized_data * c for c in filter_colors[filter]])
    colored_image = np.dstack([data * c for c in filter_colors[filter]])

    '''

    '''
    # Approach 3:

    # map center frequency to color map of full range
    filter_freqs = {
        'F070W': 700,
        'F090W': 900,
        'F115W': 1150,
        'F140W': 1400,
        'F150W': 1500,
        'F162M': 1620,
        'F164N': 1640,
        'F182M': 1820,
        'F187N': 1870,
        'F200W': 2000,
        'F210M': 2100,
        'F212N': 2120,
        'F250M': 2500,
        'F277W': 2770,
        'F300M': 3000,
        'F322W2': 3220,
        'F323N': 3230,
        'F335M': 3350,
        'F356W': 3560,
        'F360M': 3600,
        'F405N': 4050,
        'F410M': 4100,
        'F430M': 4300,
        'F444W': 4440,
        'F460M': 4600,
        'F466N': 4660,
        'F470N': 4700,
        'F480M': 4800
    }

    zscale = ZScaleInterval()
    # normalized_data = zscale(data)
    vmin, vmax = zscale.get_limits(data)
    normalized_data = np.clip((data - vmin) / (vmax - vmin), 0, 1)

    # Create colored image
    # colored_image = np.dstack([normalized_data * c for c in filter_colors[filter]])
    colored_image = np.dstack([normalized_data * c for c in infrared_to_rgb(filter_freqs[filter])])

    '''

    # Aproach 4: 
    
    # Get filter wavelength range (in nanometers)
    filter_ranges = {
        'F090W': (795, 900, 1005),
        'F150W': (1305, 1500, 1695),
        'F200W': (1750, 2000, 2250),
        'F277W': (2415, 2770, 3125),
        'F356W': (3110, 3560, 4010),
        'F444W': (3880, 4440, 5020)
    }

    min_wvlen, mid_wvlen, max_wvlen = filter_ranges[filter]

    color_map = create_filter_cmap(min_wvlen, max_wvlen)

    # Apply colormap to data
    zscale = ZScaleInterval()
    normalized_data = zscale(img_data)
    colored_image = color_map(normalized_data)


    # return colored_image[:,:,:3] # skip alpha channel
    return colored_image



def create_base_cmap():
    # Define the color segments
    # colors = ['black', 'darkblue', 'blue', 'cyan', 'green', 'yellow', 'orange', 'red', 'white']
    # colors = ['black', 'blue', 'green', 'red', 'white']
    # colors = ['black', 'blue', 'cyan', 'green', 'yellow', 'red', 'white']
    colors = [
        (0.0, 0.0, 0.0),
        (0.42, 0.4, 0.81), # F070W
        (0.43, 0.61, 1.0), # F150W
        (0.71, 1.0, 0.67), # F277W
        (1.0, 0.88, 0.42), # F360M
        (0.80, 0.41, 0.42), # F480M
        (1.0, 1.0, 1.0),
    ]
    
    # Define the positions of these colors on a scale from 0 to 1
    # 795nm maps to ~0.1, 5000nm maps to ~0.9
    # positions = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.9, 1]
    n_colors = len(colors)
    intvl = 1.0 / (len(colors)-1)
    positions = np.zeros(n_colors)
    for i in range(n_colors):
        positions[i] = i * intvl
    positions[-1] = 1.0
    
    # Create the color map
    cmap = LinearSegmentedColormap.from_list("nircam_base", list(zip(positions, colors)))
    
    return cmap

def create_filter_cmap(min_wavelength, max_wavelength, name='filter_cmap'):
    base_cmap = create_base_cmap()
    
    # Create custom color map
    custom_cmap_list = [(0, 'black'), (0, 'black')]  # Start with black
    
    # Add the color range for the filter
    min_pos = (min_wavelength - 795) / (5000 - 795)
    max_pos = (max_wavelength - 795) / (5000 - 795)
    min_pos = max(0, min(min_pos, 1))  # Clamp to [0, 1]
    max_pos = max(0, min(max_pos, 1))  # Clamp to [0, 1]
    
    for i in range(256):
        pos = min_pos + (max_pos - min_pos) * i / 255
        custom_cmap_list.append((pos, base_cmap(pos)))
    
    # End with white-ish
    custom_cmap_list.extend([(1, 'white'), (1, 'white')])
    # custom_cmap_list.extend([(1, [0.9, 0.9, 0.9]), (1, [0.9, 0.9, 0.9])])
    
    # Create the custom color map
    custom_cmap = LinearSegmentedColormap.from_list(name, custom_cmap_list)
    
    return custom_cmap

def get_module_a_image(files):

    images = []
    target_shape=(2048, 2048)
    for file in files:
        data, hdr = read_fits(file)
        images.append(resize(data, target_shape, anti_aliasing=True, preserve_range=True))

    # Assuming all images are the same size
    image_shape = images[0].shape
    rows = image_shape[0]
    cols = image_shape[1]

    # Module A
    if len(image_shape)>2:
        combined_image = np.zeros((rows*2, cols*2, image_shape[2]))
    else:
        combined_image = np.zeros((rows*2, cols*2))

    # # Row 0: nrca2, nrca4
    # combined_image[0:rows, 0:cols] = images[1]  # nrcx2
    # combined_image[0:rows, cols:cols*2] = images[3]  # nrcx4

    # # Row 1: nrca1, nrca3
    # combined_image[rows:, 0:cols] = images[0]  # nrcx1
    # combined_image[rows:, cols:cols*2] = images[2]  # nrcx3

    # Row 0: nrca2, nrca4
    combined_image[0:rows, 0:cols] = images[0]  # nrcx2
    combined_image[0:rows, cols:cols*2] = images[1]  # nrcx4

    # Row 1: nrca1, nrca3
    combined_image[rows:, 0:cols] = images[2]  # nrcx1
    combined_image[rows:, cols:cols*2] = images[3]  # nrcx3

    return combined_image
    
def get_module_b_image(files):

    images = []
    target_shape=(2048, 2048)
    for file in files:
        data, hdr = read_fits(file)
        images.append(resize(data, target_shape, anti_aliasing=True, preserve_range=True))

    # Assuming all images are the same size
    image_shape = images[0].shape
    rows = image_shape[0]
    cols = image_shape[1]

    # Module B    
    if len(image_shape)>2:
        combined_image = np.zeros((rows*2, cols*2, image_shape[2]))
    else:
        combined_image = np.zeros((rows*2, cols*2))

    # Row 0: nrcb2, nrcb4
    combined_image[0:rows, 0:cols] = images[3]  # nrcx2
    combined_image[0:rows, cols:cols*2] = images[2]  # nrcx4

    # Row 1: nrcb1, nrcb3
    combined_image[rows:, 0:cols] = images[1]  # nrcx1
    combined_image[rows:, cols:cols*2] = images[0]  # nrcx3

    # # Row 0: nrcb2, nrcb4
    # combined_image[0:rows, 0:cols] = images[3]  # nrcx2
    # combined_image[0:rows, cols:cols*2] = images[1]  # nrcx4

    # # Row 1: nrcb1, nrcb3
    # combined_image[rows:, 0:cols] = images[2]  # nrcx1
    # combined_image[rows:, cols:cols*2] = images[0]  # nrcx3


    return combined_image
    
def get_longwave_image(filepath):
    data, _ = read_fits(filepath)
    return data

def combine_images(file_list, target_shape=(2048, 2048)):
    images = []
    for file in file_list:
        data, _ = read_fits(file)
        if data.shape != target_shape:
            # print(f'resize {data.shape} -> {target_shape}')
            data = resize(data, target_shape, anti_aliasing=True, preserve_range=True)
        images.append(data)
    return np.mean(images, axis=0)


def overlay_images(background, overlay):
    # Get dimensions of both images
    bg_h, bg_w, _ = background.shape
    ov_h, ov_w, _ = overlay.shape

    # Find the start and end indices for the overlay
    start_h = max(0, (bg_h - ov_h) // 2)
    start_w = max(0, (bg_w - ov_w) // 2)

    end_h = start_h + ov_h
    end_w = start_w + ov_w

    # Clip the overlay dimensions if it exceeds the background
    ov_start_h = max(0, -start_h)
    ov_start_w = max(0, -start_w)

    ov_end_h = ov_h - max(0, end_h - bg_h)
    ov_end_w = ov_w - max(0, end_w - bg_w)

    # Perform the overlay
    background[start_h:end_h, start_w:end_w] = np.clip(
        background[start_h:end_h, start_w:end_w] +
        overlay[ov_start_h:ov_end_h, ov_start_w:ov_end_w],
        0, 1.0
    )

    return background


def create_composite(module_data, long_wave_data):


    # m_shape = module_data.shape
    # if len(m_shape)>2:
    #     rgb = np.zeros((m_shape[0], m_shape[1], m_shape[2]))
    # else:
    #     rgb = np.zeros((m_shape[0], m_shape[1], 3))


    # rgb = (long_wave_data + module_data) / 2.0
    m_shape = module_data.shape
    resized_long = gb = np.zeros((m_shape[0], m_shape[1], m_shape[2]))
    resized_long = overlay_images(resized_long, long_wave_data)


    # rgb = blend_images(resized_long, module_data, mode='overlay')
    rgb = blend_images(resized_long, module_data, mode='multiply')

    # rgb = blend_images(long_wave_norm, short_wave_norm, mode='multiply')
    # short_wave_norm = simple_norm(module_data, 'sqrt', percent=99)
    # long_wave_norm = simple_norm(resized_long, 'sqrt', percent=99)

    return rgb

def combine_ab_images(a_image, b_image):

    print(f'a_image:{a_image.shape} b_image:{b_image.shape}')
    a_rows = a_image.shape[0]
    a_cols = a_image.shape[1]
    b_rows = b_image.shape[0]
    b_cols = b_image.shape[1]

    if a_image.ndim>2:
        combined_image = np.zeros((max(a_rows,b_rows), a_cols+b_cols, a_image.shape[2]))
    else:
        combined_image = np.zeros((max(a_rows,b_rows), a_cols+b_cols))

    combined_image[0:a_rows, 0:a_cols] = a_image
    combined_image[0:b_rows, a_cols:a_cols+b_cols] = b_image

    return combined_image


# Example usage
dir = 'NIRCam'

# short_wave_a_files = sorted(glob.glob(dir+'/*nrca[1-4]*_i2d.fits'))
# short_wave_b_files = sorted(glob.glob(dir+'/*nrcb[1-4]*_i2d.fits'))
# long_wave_a_files = sorted(glob.glob(dir+'/*nrcalong*_i2d.fits'))
# long_wave_b_files = sorted(glob.glob(dir+'/*nrcblong*_i2d.fits'))
short_wave_a_files = sorted(glob.glob(dir+'/*nrca[1-4]*_cal.fits'))
short_wave_b_files = sorted(glob.glob(dir+'/*nrcb[1-4]*_cal.fits'))
long_wave_a_files = sorted(glob.glob(dir+'/*nrcalong*_cal.fits'))
long_wave_b_files = sorted(glob.glob(dir+'/*nrcblong*_cal.fits'))

num_obs = len(long_wave_a_files)

for i in range(num_obs):
    observation = i
    offset = observation * 4

    mod_a = get_module_a_image(short_wave_a_files[offset:offset+4])
    long_a = get_longwave_image(long_wave_a_files[observation])

    mod_b = get_module_b_image(short_wave_b_files[offset:offset+4])
    long_b = get_longwave_image(long_wave_b_files[observation])

    if i == 0:
        mod_a_combined = mod_a
        mod_b_combined = mod_b
        long_a_combined = long_a
        long_b_combined = long_b
    else:
        # mod_a_combined = (mod_a_combined + mod_a) / 2.0
        # mod_b_combined = (mod_b_combined + mod_b) / 2.0
        # long_a_combined = (long_a_combined + long_a) / 2.0
        # long_b_combined = (long_b_combined + long_b) / 2.0
        mod_a_combined = blend_images(mod_a_combined, mod_a, mode='multiply')
        mod_b_combined = blend_images(mod_b_combined, mod_b, mode='multiply')
        long_a_combined = blend_images(long_a_combined, long_a, mode='multiply')
        long_b_combined = blend_images(long_b_combined, long_b, mode='multiply')


print()
print('Combining shortwave and longwave for Module A')
print()
long_a_combined = resize(long_a_combined, mod_a_combined.shape, anti_aliasing=True, preserve_range=True)
composite_a_image = create_composite(mod_a_combined, long_a_combined)

print()
print('Combining shortwave and longwave for Module B')
print()
long_b_combined = resize(long_b_combined, mod_b_combined.shape, anti_aliasing=True, preserve_range=True)
composite_b_image = create_composite(mod_b_combined, long_b_combined)

zscale = ZScaleInterval()


print()
print('Combining Module A and Module B')
print()
# composite_image = combine_ab_images(mod_a_combined, mod_b_combined)
# composite_image = combine_ab_images(long_a_combined, long_b_combined)
composite_image = combine_ab_images(composite_a_image, composite_b_image)


# scaled_image = zscale(composite_image)

# z1, z2 = zscale.get_limits(composite_image)
# plt.figure(figsize=(10, 10))
# plt.imshow(composite_image, cmap='viridis', vmin=z1, vmax=z2)


print()
print('Displaying image')
print()
# Define grid layout
rows, cols = 1, 2  # side by side

# Create the figure and axes
fig, axes = plt.subplots(rows, cols, figsize=(10, 10))

# Loop through images and axes to display images
for i, ax in enumerate(axes.flat):
    if i == 0:  
        scaled_image = zscale(composite_a_image)
        z1, z2 = zscale.get_limits(scaled_image)
        ax.imshow(scaled_image, cmap='viridis', vmin=z1, vmax=z2)
        ax.axis('off')  # Hide the axes
        ax.set_title("Module A")
    elif i == 1:  
        scaled_image = zscale(composite_b_image)
        z1, z2 = zscale.get_limits(scaled_image)
        ax.imshow(scaled_image, cmap='viridis', vmin=z1, vmax=z2)
        ax.axis('off')  # Hide the axes
        ax.set_title("Module B")
    else:
        ax.axis('off')  # Hide empty subplots

plt.axis('off')
plt.show()

save_name = 'composite_image.png'
print(f'saving image to: {save_name}')
plt.imsave(save_name, composite_image)
