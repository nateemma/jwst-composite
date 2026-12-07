# Utilities for processing Filtered images

import numpy as np
import glob
from astropy.io import fits
from astropy.visualization import simple_norm
import matplotlib.pyplot as plt
from skimage.transform import resize
from astropy.visualization import ZScaleInterval
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops


import numpy as np
import colorsys
from typing import Tuple, List, Union


import ImageUtils
#==========================================
# Filter-specific logic

nircam_filters = ["F070W", "F090W", "F115W", "F140M", "F150W", "F162M", "F164N", "F182M", "F187N", 
                  "F200W", "F210M", "F212N", "F277W", "F356W", "F444W"]
miri_filters = ["F560W", "F770W", "F1000W", "F1130W", "F1280W", "F1500W", "F1800W", "F2100W","F2550W"]

jwst_filters = {
    # NIRCam Short Wavelength Channel
    "F070W": {"wvlen": (610, 695, 780), "color": (0.42, 0.4, 0.81, 1.0), "opacity": 0.91},
    "F090W": {"wvlen": (793, 899, 1004), "color": (0.42, 0.4, 0.93, 1.0), "opacity": 0.95},
    "F115W": {"wvlen": (1010, 1146, 1281), "color": (0.43, 0.43, 1.0, 1.0), "opacity": 0.86},
    "F140M": {"wvlen": (1330, 1404, 1479), "color": (0.43, 0.56, 1.0, 1.0), "opacity": 0.94},
    "F150W": {"wvlen": (1331, 1500, 1669), "color": (0.43, 0.61, 1.0, 1.0), "opacity": 0.94},
    "F150W2": {"wvlen": (1000, 1500, 2000), "color": (0.56, 0.79, 98, 1.0), "opacity": 0.80},
    "F162M": {"wvlen": (1542, 1627, 1712), "color": (0.43, 0.69, 1.0, 1.0), "opacity": 0.97},
    "F164N": {"wvlen": (1635, 1644, 1653), "color": (0.43, 0.70, 1.0, 1.0), "opacity": 0.81},
    "F182M": {"wvlen": (1721, 1844, 1966), "color": (0.44, 0.81, 1.0, 1.0), "opacity": 0.97},
    "F187N": {"wvlen": (1864, 1875, 1885), "color": (0.44, 0.83, 1.0, 1.0), "opacity": 0.80},
    "F200W": {"wvlen": (1754, 1999, 2274), "color": (0.44, 0.88, 1.0, 1.0), "opacity": 0.97},
    "F210M": {"wvlen": (1991, 2094, 2197), "color": (0.45, 0.95, 0.97, 1.0), "opacity": 0.97},
    "F212N": {"wvlen": (2110, 2120, 2132), "color": (0.46, 0.97, 0.96, 1.0), "opacity": 0.80},
    
    # # slightly darker version
    # "F070W": {"wvlen": (610, 695, 780), "color": (0.42, 0.4, 0.81, 1.0), "opacity": 0.91},
    # "F090W": {"wvlen": (793, 899, 1004), "color": (0.42, 0.4, 0.93, 1.0), "opacity": 0.95},
    # "F115W": {"wvlen": (1010, 1146, 1281), "color": (0.43, 0.43, 0.95, 1.0), "opacity": 0.86},
    # "F140M": {"wvlen": (1330, 1404, 1479), "color": (0.43, 0.56, 0.95, 1.0), "opacity": 0.94},
    # "F150W": {"wvlen": (1331, 1500, 1669), "color": (0.43, 0.6, 0.95, 1.0), "opacity": 0.94},
    # "F162M": {"wvlen": (1542, 1627, 1712), "color": (0.43, 0.6, 0.95, 1.0), "opacity": 0.97},
    # "F164N": {"wvlen": (1635, 1644, 1653), "color": (0.43, 0.70, 0.95, 1.0), "opacity": 0.81},
    # "F182M": {"wvlen": (1721, 1844, 1966), "color": (0.44, 0.7, 0.95, 1.0), "opacity": 0.97},
    # "F187N": {"wvlen": (1864, 1875, 1885), "color": (0.44, 0.7, 0.95, 1.0), "opacity": 0.80},
    # "F200W": {"wvlen": (1754, 1999, 2274), "color": (0.44, 0.7, 0.95, 1.0), "opacity": 0.97},
    # "F210M": {"wvlen": (1991, 2094, 2197), "color": (0.45, 0.95, 0.97, 1.0), "opacity": 0.97},
    # "F212N": {"wvlen": (2110, 2120, 2132), "color": (0.46, 0.97, 0.96, 1.0), "opacity": 0.80},

    # NIRCam Long Wavelength Channel
    # original (from JWST web page)
    "F250M": {"wvlen": (2412, 2504, 2595), "color": (0.59, 1.0, 0.779, 1.0), "opacity": 0.87},
    "F277W": {"wvlen": (2431, 2783, 3136), "color": (0.71, 1.0, 0.67, 1.0), "opacity": 0.90},
    "F300M": {"wvlen": (2831, 2993, 3154), "color": (0.79, 1.0, 0.59, 1.0), "opacity": 0.91},
    "F322W2": {"wvlen": (2434, 3227, 4018), "color": (1.0, 0.95, 0.43, 1.0), "opacity": 0.91},
    "F323N": {"wvlen": (3217, 3236, 3256), "color": (0.89, 1.0, 0.49, 1.0), "opacity": 0.71},
    "F335M": {"wvlen": (3183, 3359, 3534), "color": (0.95, 1.0, 0.45, 1.0), "opacity": 0.90},
    "F356W": {"wvlen": (3138, 3554, 3971), "color": (1.0, 0.88, 0.42, 1.0), "opacity": 0.95},
    "F360M": {"wvlen": (3424, 3617, 3810), "color": (1.0, 0.88, 0.42, 1.0), "opacity": 0.89},
    "F405N": {"wvlen": (4028, 4050, 4073), "color": (0.99, 0.65, 0.42, 1.0), "opacity": 0.74},
    "F410M": {"wvlen": (3878, 4092, 4305), "color": (0.99, 0.65, 0.42, 1.0), "opacity": 0.88},
    "F430M": {"wvlen": (4165, 4282, 4399), "color": (0.99, 0.54, 0.42, 1.0), "opacity": 0.86},
    "F444W": {"wvlen": (3883, 4434, 4994), "color": (0.99, 0.49, 0.42, 1.0), "opacity": 0.90},
    # "F444W": {"wvlen": (3883, 4434, 4994), "color": (0.99, 0.49, 0.42, 1.0), "opacity": 0.50},
    "F460M": {"wvlen": (4511, 4627, 4743), "color": (0.91, 0.41, 0.42, 1.0), "opacity": 0.76},
    "F466N": {"wvlen": (4629, 4655, 4681), "color": (0.89, 0.41, 0.42, 1.0), "opacity": 0.69},
    "F470N": {"wvlen": (4684, 4708, 4732), "color": (0.85, 0.41, 0.42, 1.0), "opacity": 0.65},
    "F480M": {"wvlen": (4656, 4802, 4948), "color": (0.80, 0.41, 0.42, 1.0), "opacity": 0.78},

    # # blue tinted version
    # "F250M": {"wvlen": (2412, 2504, 2595), "color": (0.59, 1.0, 1.0, 1.0), "opacity": 0.87},
    # "F277W": {"wvlen": (2431, 2783, 3136), "color": (0.71, 0.8, 0.8, 1.0), "opacity": 0.90},
    # "F300M": {"wvlen": (2831, 2993, 3154), "color": (0.79, 0.8, 0.8, 1.0), "opacity": 0.91},
    # "F322W2": {"wvlen": (2434, 3227, 4018), "color": (1.0, 0.95, 0.95, 1.0), "opacity": 0.91},
    # "F323N": {"wvlen": (3217, 3236, 3256), "color": (0.89, 0.95, 0.95, 1.0), "opacity": 0.71},
    # "F335M": {"wvlen": (3183, 3359, 3534), "color": (0.8, 0.95, 0.95, 1.0), "opacity": 0.90},
    # "F356W": {"wvlen": (3138, 3554, 3971), "color": (0.8, 0.88, 0.95, 1.0), "opacity": 0.95},
    # "F360M": {"wvlen": (3424, 3617, 3810), "color": (0.8, 0.88, 0.95, 1.0), "opacity": 0.89},
    # "F405N": {"wvlen": (4028, 4050, 4073), "color": (0.8, 0.65, 0.95, 1.0), "opacity": 0.74},
    # "F410M": {"wvlen": (3878, 4092, 4305), "color": (0.8, 0.65, 0.95, 1.0), "opacity": 0.88},
    # "F430M": {"wvlen": (4165, 4282, 4399), "color": (0.8, 0.54, 0.95, 1.0), "opacity": 0.86},
    # # "F444W": {"wvlen": (3883, 4434, 4994), "color": (0.99, 0.49, 1.0, 1.0), "opacity": 0.90},
    # "F444W": {"wvlen": (3883, 4434, 4994), "color": (0.8, 0.6, 0.95, 1.0), "opacity": 0.50},
    # "F460M": {"wvlen": (4511, 4627, 4743), "color": (0.8, 0.41, 0.95, 1.0), "opacity": 0.76},
    # "F466N": {"wvlen": (4629, 4655, 4681), "color": (0.8, 0.41, 0.95, 1.0), "opacity": 0.69},
    # "F470N": {"wvlen": (4684, 4708, 4732), "color": (0.8, 0.41, 0.95, 1.0), "opacity": 0.65},
    # "F480M": {"wvlen": (4656, 4802, 4948), "color": (0.8, 0.41, 0.95, 1.0), "opacity": 0.78},

    # MIRI Imaging Filters 

    # Original colours:
    "F560W":  {"wvlen": (5054, 5635, 6171),    "color": (0.74, 0.40, 0.84, 1.0), "opacity": 0.25},
    "F770W":  {"wvlen": (6581, 7639, 8687),    "color": (0.62, 0.49, 0.87, 1.0), "opacity": 0.36},
    "F1000W": {"wvlen": (9023, 9953, 10891),   "color": (0.37, 0.47, 0.88, 1.0), "opacity": 0.47},
    "F1130W": {"wvlen": (10953, 11309, 11667), "color": (0.47, 0.62, 0.93, 1.0), "opacity": 0.41},
    "F1280W": {"wvlen": (11588, 12810, 14115), "color": (0.22, 0.83, 0.83, 1.0), "opacity": 0.38},
    "F1500W": {"wvlen": (13527, 15064, 16640), "color": (0.35, 0.84, 0.33, 1.0), "opacity": 0.44},
    "F1800W": {"wvlen": (16519, 17984, 19502), "color": (0.65, 0.83, 0.32, 1.0), "opacity": 0.45},
    "F2100W": {"wvlen": (18477, 20795, 23159), "color": (1.00, 0.68, 0.20, 1.0), "opacity": 0.35},
    "F2550W": {"wvlen": (23301, 25365, 26733), "color": (0.81, 0.44, 0.45, 1.0), "opacity": 0.27},

    # Reddish-Orange variants
    # "F560W":  {"wvlen": (5054, 5635, 6171),    "color": (0.74, 0.40, 0.84, 1.0), "opacity": 0.25},
    # "F770W":  {"wvlen": (6581, 7639, 8687),    "color": (0.62, 0.49, 0.87, 1.0), "opacity": 0.36},
    # "F1000W": {"wvlen": (9023, 9953, 10891),   "color": (0.37, 0.47, 0.88, 1.0), "opacity": 0.47},
    # "F1130W": {"wvlen": (10953, 11309, 11667), "color": (0.47, 0.62, 0.93, 1.0), "opacity": 0.41},
    # "F1280W": {"wvlen": (11588, 12810, 14115), "color": (1.00, 0.83, 0.83, 1.0), "opacity": 0.38},
    # "F1500W": {"wvlen": (13527, 15064, 16640), "color": (1.00, 0.84, 0.33, 1.0), "opacity": 0.44},
    # "F1800W": {"wvlen": (16519, 17984, 19502), "color": (1.00, 0.83, 0.32, 1.0), "opacity": 0.45},
    # "F2100W": {"wvlen": (18477, 20795, 23159), "color": (1.00, 0.68, 0.20, 1.0), "opacity": 0.35},
    # "F2550W": {"wvlen": (23301, 25365, 26733), "color": (0.81, 0.44, 0.45, 1.0), "opacity": 0.27},


    # # manually tweaked to be more red
    # "F560W":  {"wvlen": (5054, 5635, 6171),    "color": (0.4, 0.4, 0.4, 1.0), "opacity": 0.25},
    # "F770W":  {"wvlen": (6581, 7639, 8687),    "color": (0.6, 0.4, 0.4, 1.0), "opacity": 0.36},
    # "F1000W": {"wvlen": (9023, 9953, 10891),   "color": (0.8, 0.4, 0.4, 1.0), "opacity": 0.47},
    # "F1130W": {"wvlen": (10953, 11309, 11667), "color": (1.00, 0.6, 0.4, 1.0), "opacity": 0.41},
    # "F1280W": {"wvlen": (11588, 12810, 14115), "color": (1.00, 0.7, 0.4, 1.0), "opacity": 0.38},
    # "F1500W": {"wvlen": (13527, 15064, 16640), "color": (1.00, 0.8, 0.4, 1.0), "opacity": 0.44},
    # "F1800W": {"wvlen": (16519, 17984, 19502), "color": (1.00, 1.00, 0.6, 1.0), "opacity": 0.45},
    # "F2100W": {"wvlen": (18477, 20795, 23159), "color": (1.00, 1.00, 0.7, 1.0), "opacity": 0.35},
    # "F2550W": {"wvlen": (23301, 25365, 26733), "color": (1.00, 1.00, 0.8, 1.0), "opacity": 0.27},

    # MIRI Coronagraphic Filters
    "F1065C": {"wvlen": (10150, 10650, 11150), "color": (0.49, 0.42, 0.82, 1.0), "opacity": 0.90},
    "F1140C": {"wvlen": (10900, 11400, 11900), "color": (0.40, 0.84, 0.81, 1.0), "opacity": 0.90},
    "F1550C": {"wvlen": (15100, 15500, 15900), "color": (0.57, 1.00, 0.84, 1.0), "opacity": 0.90},
    "F2300C": {"wvlen": (22200, 23000, 23800), "color": (1.00, 0.87, 0.20, 1.0), "opacity": 0.90}
}

def is_nircam(filter_name):
    global nircam_filters
    if filter_name in nircam_filters:
        return True
    else:
        return False
    
def is_miri(filter_name):
    global miri_filters
    if filter_name in miri_filters:
        return True
    else:
        return False

def get_filter_wavelengths(filter_name):

    # if filter_name in filter_wavelengths:
    #     return filter_wavelengths[filter_name]
    if filter_name in jwst_filters:
        return jwst_filters[filter_name]["wvlen"]
    else:
        print(f'  *** Unknown filter: {filter_name}')
        return (-1, -1, -1)


def get_filter_bandwidth(filter_name):
    min_wv, _, max_wv = get_filter_wavelengths(filter_name)
    return abs(max_wv-min_wv)


def get_filter_color(filter_name):
    if filter_name in jwst_filters:
        use_standard_map = False
        if use_standard_map:
            cmap = plt.cm.viridis
            offset = get_filter_offset(filter_name)
            color = cmap(offset)
        else:
            color = jwst_filters[filter_name]["color"]
        return color
    else:
        print(f'  *** Unknown filter: {filter_name}')
        return (0.5, 0.5, 0.5, 1.0)


def get_filter_alpha(filter_name):
    if filter_name in jwst_filters:
        return jwst_filters[filter_name]["opacity"]
    else:
        print(f'  *** Unknown filter: {filter_name}')
        return 0.9

def get_nircam_filter_list():
    return nircam_filters


def get_miri_filter_list():
    return miri_filters


def filter_image(data, filter_name):
    
    color_map = get_filter_color_map(filter_name)
    # intensity = data[...,0] # use red channel
    intensity = ImageUtils.get_luminance(data)
    colored_image = color_map(intensity)
    # colored_image[...,3] = 1.0 # DEBUG
    # print(f'  colored image: {colored_image.shape}')

    return colored_image

# returns 0-1.0, which is the relative offset within the overall wavelength range
def get_filter_offset(filter_name):
    global lowest_filter
    global highest_filter

    min_wavelength, _ , _ = get_filter_wavelengths(lowest_filter)
    _, _, max_wavelength = get_filter_wavelengths(highest_filter)
    _, f_wavelength, _ = get_filter_wavelengths(filter_name)
    offset = (f_wavelength - min_wavelength) / (max_wavelength - min_wavelength)
    return offset

def scale_intensity(intensity, filter_name):
    scaled_intensity = intensity * get_filter_offset(filter_name)
    return scaled_intensity


def get_filter_color_map(filter_name):


    # create color map of whole range, use filter position to find color
    cmap = create_base_cmap()
    offset = get_filter_offset(filter_name)
    color = cmap(offset)
    print(f'  Filter:{filter_name} color:{color}')
    color_map = get_filter_single_colormap(color)
    return color_map


    '''
    min_wvlen, _, _ = get_filter_wavelengths(filter_name)
    if min_wvlen > 0:
        color_map = create_filter_cmap(filter_name)
        # filter_color = get_filter_color(filter_name)
        # color_map = create_color_map_from_rgb(filter_color)
        # color_map = plt.cm.viridis
    else:
        # print(f'WARNING: unknown filter: {filter_name}. Using default map')
        # convert to greyscale
        color_map = plt.cm.gray

    '''
    return color_map

def create_base_cmap():

    # TODO: different map for NIRCam and MIRI filters
        
    # TEMP DEBUG - extract most of 'hot' colourmap (lower end is too dark)
    # cmap = plt.cm.hot 
    # cmap = plt.cm.CMRmap
    # cmap = plt.cm.inferno
    cmap = plt.cm.plasma
    colors = cmap(np.linspace(0, 1, 128))[8:]
    # print(f'  colors:\n{colors}')

    '''
    # Define the color segments

    # based on MIRI docs:
    # colors = [(0.0, 0.0, 0.0, 1.0)]  # Start with black
    colors = []
    filters = ["F770W", "F1000W", "F1130W", "F1280W", "F1500W", "F1800W", "F2100W", "F2550W"]
    for f in filters:
        colors.append(get_filter_color(f))
    # colors.append((0.9, 0.9, 0.9, 1.0)) # end with white(-ish)

    '''

    # Define the positions of these colors on a scale from 0 to 1
    # n_colors = len(colors) + 2 # allow for black & white
    n_colors = len(colors) # if no b&w
    intvl = 1.0 / (len(colors)-1)
    positions = np.zeros(n_colors) 
    for i in range(n_colors):
        positions[i] = i * intvl
    # positions[-1] = 1.0
    
    clist = list(zip(positions, colors))
    # print(f'  colors: {colors}')
    # print(f'  positions: {positions}')
    # print(f'  clist: {clist}')

    # Create the color map
    cmap = LinearSegmentedColormap.from_list("miri_base", clist)
    
    return cmap


lowest_filter = "F070W"
highest_filter = "F2550W"

def set_filter_range(low_f, high_f):
    global lowest_filter
    global highest_filter
    lowest_filter = low_f 
    highest_filter = high_f
    print(f'  lowest_filter:{lowest_filter}  highest_filter:{highest_filter}')


def create_filter_cmap(filter_name, name='filter_cmap'):
    global lowest_filter
    global highest_filter

    # base_cmap = create_base_cmap()

    base_cmap = plt.cm.viridis
    
    # Create custom color map
    # custom_cmap_list = [(0, (0.0, 0.0, 0.0, 1.0)), (0, (0.0, 0.0, 0.0, 1.0))]  # Start with black
    custom_cmap_list = [(0, (0, 0, 0, 1.0))]  # Start with black
    
    # Add the color range for the filter
    min_wavelength, _ , _ = get_filter_wavelengths(lowest_filter)
    _, _, max_wavelength = get_filter_wavelengths(highest_filter)
    min_filter_wavelength, _, max_filter_wavelength = get_filter_wavelengths(filter_name)

    bandwidth = float(max_wavelength - min_wavelength)
    min_pos = float(min_filter_wavelength - min_wavelength) / bandwidth
    max_pos = float(max_filter_wavelength - min_wavelength) / bandwidth
    # min_pos = max(0, min(min_pos, 1))  # Clamp to [0, 1]
    # max_pos = max(0, min(max_pos, 1))  # Clamp to [0, 1]
    
    n_bins = 126
    interval = (max_pos - min_pos) / (n_bins-1)
    # print(f'  {filter_name} wavelengths: {min_filter_wavelength}-{max_filter_wavelength}')
    # print(f'    min_wavelength:{min_wavelength} max_wavelength:{max_wavelength}')
    # print(f'    min_pos:{min_pos} max_pos:{max_pos} interval:{interval}')
    for i in range(n_bins):
        # pos = min_pos + i * interval
        pos = (i+1) * interval
        # custom_cmap_list.append((pos, base_cmap(min_pos+pos)))
        custom_cmap_list.append((pos, base_cmap(min_pos+pos)))
        # print(f'  pos:{pos} c:{base_cmap(min_pos+pos)}')
    
    # End with white(ish)
    # custom_cmap_list.extend([(1, (0.9, 0.9, 0.9, 0.9)), (1, (0.9, 0.9, 0.9, 0.9))])
    custom_cmap_list.extend([(1, (0.9, 0.9, 0.9, 0.9))])
    # custom_cmap_list.extend([(1, 'white'), (1, 'white')])
    
    # Create the custom color map
    custom_cmap = LinearSegmentedColormap.from_list(name, custom_cmap_list)
    
    return custom_cmap

import colorsys
from typing import Tuple, List, Union, Callable


def create_color_map_from_rgb(
    rgb_color: Tuple[Union[int, float], Union[int, float], Union[int, float]],
    steps: int = 256,
    output_format: str = 'float',
    nan_color: Union[Tuple, None] = None
) -> Callable[[Union[float, np.ndarray]], Union[Tuple, np.ndarray]]:
    """
    Creates a color mapping function from an RGB color by maintaining its hue and saturation
    while varying the luminosity based on input values.
    
    Args:
        rgb_color: Tuple of (r, g, b, a) values, either in range 0-255 (int) or 0-1 (float)
        steps: Number of colors in the internal color map (default 256)
        output_format: 'int' for 0-255 range or 'float' for 0-1 range
        nan_color: RGB color to use for NaN values. If None, uses black
        
    Returns:
        A function that maps values in range 0-1 to RGB colors
    """
    # Detect input format and normalize to 0-1 range
    is_float_input = any(isinstance(x, float) for x in rgb_color)
    if not is_float_input:
        r, g, b, a = [x/255.0 for x in rgb_color]
    else:
        r, g, b, a = rgb_color
        if any(not 0 <= x <= 1 for x in (r, g, b, a)):
            raise ValueError("Float RGB values must be in range 0-1")
    
    # Convert to HSL
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    
    # Create internal color map lookup table
    color_map = []
    for i in range(steps):
        l_value = i / (steps - 1)
        rgb = colorsys.hls_to_rgb(h, l_value, s)
        
        if output_format == 'int':
            rgb_out = tuple(round(x * 255) for x in rgb)
        else:  # float
            rgb_out = rgb
            
        rgba = (*rgb_out, a)
        color_map.append(rgba)
    
    # Convert to numpy array for faster lookup
    color_map = np.array(color_map)
    
    # Set default NaN color
    if nan_color is None:
        nan_color = (0, 0, 0, 1) if output_format == 'int' else (0.0, 0.0, 0.0, 1.0)
    
    def mapper(values: Union[float, np.ndarray]) -> Union[Tuple, np.ndarray]:
        """
        Maps values in range 0-1 to colors.
        
        Args:
            values: Single float or numpy array of floats in range 0-1
            
        Returns:
            RGBA color tuple or numpy array of RGBA colors
        """
        # Convert input to numpy array if it isn't already
        values_array = np.asarray(values)
        original_shape = values_array.shape
        
        # If we have an RGBA array, use only the first channel for mapping
        if len(original_shape) == 3 and original_shape[2] in [3, 4]:
            values_array = values_array[:, :, 0]
        
        # Create mask for valid values
        valid_mask = np.isfinite(values_array)
        
        # Initialize output array with NaN color
        if len(original_shape) == 3:
            output_shape = (*original_shape[:2], 4)  # Always use 4 channels for output
        else:
            output_shape = (*values_array.shape, 4)
        result = np.full(output_shape, nan_color)
        
        # Process only valid values
        if np.any(valid_mask):
            # Clip valid values to 0-1 range
            clipped_values = np.clip(values_array[valid_mask], 0, 0.9)
            
            # Convert to indices
            indices = np.round(clipped_values * (steps - 1)).astype(int)
            
            # Create a view of the valid positions in the result array
            valid_positions = np.where(valid_mask)
            
            # Assign colors for valid values
            for i in range(len(valid_positions[0])):
                y, x = valid_positions[0][i], valid_positions[1][i]
                result[y, x] = color_map[indices[i]]
        
        # Return tuple for single values, array for multiple values
        if isinstance(values, (int, float)) or values_array.shape == ():
            return tuple(result)
        return result
    
    return mapper

#------------------------------------

def get_filter_single_colormap(f_color):
    # set alpha to 1.0 for color map (otherwise applied multiple times)
    tmp = list(f_color)
    tmp[3] = 1.0
    f_color = tuple(tmp)

    shadow = ImageUtils.adjust_brightness(f_color, 0.1)
    mid = ImageUtils.adjust_brightness(f_color, 0.5)
    # mid = f_color
    highlight = ImageUtils.adjust_brightness(f_color, 1.4)
    highlight = np.clip(highlight, a_min=0.0, a_max=1.0)
    # highlight = f_color

    # we need anything <0.5 to be fairly dark, so weight color map that way
    # c_values = [(0, (0.0, 0.0, 0.0, 1.0)), 
    #             (0.5, shadow), 
    #             (0.75, mid), 
    #             (0.9, highlight), 
    #             (1, (1.0, 1.0, 1.0, 1.0))]
    
    # c_values = [(0, (0.0, 0.0, 0.0, 1.0)), 
    #             (0.25, shadow), 
    #             (0.5, mid), 
    #             (0.9, highlight), 
    #             (1, (1.0, 1.0, 1.0, 1.0))]     
    
    c_values = [(0, (0.0, 0.0, 0.0, 1.0)), 
                (0.25, shadow), 
                (0.5, mid), 
                (1, highlight)] 
       
    # print(f'  color values: {c_values}')

    # print(f'  color values:\n{c_values}')
    color_map = LinearSegmentedColormap.from_list(f"single_color", c_values)
    return color_map

def apply_filter_color(img, filter_name):

    f_color = get_filter_color(filter_name)
    color_map = get_filter_single_colormap(f_color)
    # intensity = img[...,0] # use red channel
    intensity = ImageUtils.get_luminance(img)
    c_img = color_map(intensity)
    c_img[:, :, 3] = img[:, :, 3] # copy original alpha
    return c_img



#------------------------


def colorize_hsv(image, target_color):
    
    color_map = ImageUtils.get_hsv_colormap(target_color)
    # intensity = image[...,0] # use red channel
    intensity = ImageUtils.get_luminance(image)
    c_img = color_map(intensity)
    c_img[:, :, 3] = image[:, :, 3] # copy original alpha
    return c_img

#------------------------

def get_nircam_colormap(filter_name):

    # return get_custom_hot_cmap()
    # return get_custom_cool_cmap()
    # return plt.cm.afmhot

    # define a custom blue-grey colour map, with filter color at the centre
    # NIRCam colours should be darker than miri colours
    f_color = get_filter_color(filter_name)

    f_low = ImageUtils.scale_rgba(f_color, 0.3)
    f_mid = ImageUtils.scale_rgba(f_color, 0.7)
    f_high = ImageUtils.scale_rgba(f_color, 1.0)
    f_max = ImageUtils.scale_rgba(f_color, 1.2) # try not to saturate

    c_values = [(0, (0.0, 0.0, 0.0, 1.0)), 
            (0.1, f_low), 
            (0.5, f_mid), 
            (0.7, f_high), 
            (1, f_max)] 
       
    color_map = LinearSegmentedColormap.from_list("nircam_custom", c_values)
    return color_map

def get_miri_colormap(filter_name):

    # return plt.cm.afmhot

    hot = plt.cm.afmhot
    ratio = get_filter_offset(filter_name)
    f_color = hot(ratio)

    # f_color = get_filter_color(filter_name)

    # define a custom  colour map, with filter color at the centre
    # f_color = get_filter_color(filter_name)
    f_low = ImageUtils.scale_rgba(f_color, 0.3)
    f_mid = ImageUtils.scale_rgba(f_color, 1.0)
    f_high = ImageUtils.scale_rgba(f_color, 1.2)
    f_max = ImageUtils.scale_rgba(f_color, 1.4) # try not to saturate
    c_values = [(0, (0.0, 0.0, 0.0, 1.0)), 
            # (0.5, (1.0, 0.5, 0.18, 1.0)), 
            (0.1, f_low), 
            (0.5, f_mid), 
            (0.7, f_high), 
            (0.8, f_max),
            (1, (0.95, 0.9, 0.8, 1.0))] 
       
    color_map = LinearSegmentedColormap.from_list("miri_custom", c_values)
    return color_map

# custom colormap for composite backgrounds
def get_background_colormap():

    # this is a blue-gray map. Looks gray, but has slight blue tint so that it can mix with colors better
    # Also, not too bright, so that we can overlay highlights
    colors = [(0, (0.0, 0.0, 0.0, 1.0)), 
            (0.5, (0.45, 0.42, 0.5, 1.0)), 
            (1, (0.9, 0.85, 0.95, 1.0))] 

    cmap = LinearSegmentedColormap.from_list('background', colors)

    return cmap

#------------------------

def get_custom_hot_cmap():
    # Get afmhot colors
    hot = plt.colormaps['gist_heat']
    # hot = plt.colormaps['afmhot']
    # hot = plt.colormaps['hot']
    colors = hot(np.linspace(0, 1, 128))

    # # Replace color at dark positions
    # b1 = 0.05
    # b2 = 0.25
    # idx = 24
    # intvl = (b2-b1)/idx
    # for i in range(1, idx):
    #     colors[i] = [0, 0, i*intvl, 1]

    cmap = LinearSegmentedColormap.from_list('custom_hot', colors)
    return cmap

def get_custom_cool_cmap():
    # Get afmhot colors
    # hot = plt.colormaps['afmhot']
    hot = get_custom_hot_cmap()
    hot_colors = hot(np.linspace(0, 1, 64))

    colors = hot_colors.copy()
    colors[:, 0] = hot_colors[:, 2]  # Red gets blue values
    colors[:, 2] = hot_colors[:, 0]  # Blue gets red values
    colors = 0.8 * colors

    # # Replace color at dark positions
    # colors[1] = [0, 0, 0.05, 1]  # darkest blue 
    # colors[2] = [0, 0, 0.15, 1]  # dark blue
    # colors[3] = [0, 0, 0.25, 1]  # darkish blue
    cmap = LinearSegmentedColormap.from_list('custom_cool', colors)
    return cmap
#------------------------

# returns color map based on name. Handles all matplotlib maps, plus the custom maps defined here
def get_cmap_by_name(name):

    cmap = None

    if len(name) > 0:
        if name[0] == 'F': # name of filter
            if is_nircam(name):
                cmap = get_nircam_colormap(name)
            else:
                cmap = get_miri_colormap(name)

        elif name in plt.colormaps: # matplotlib map
            cmap = plt.colormaps[name]

        elif name == 'background':
            cmap = get_background_colormap()

        elif name == 'custom_cool':
            cmap = get_custom_cool_cmap()

        elif name == 'custom_hot':
            cmap = get_custom_hot_cmap()

        elif name == 'all_filters':
            cmap = create_filter_cmap(name)
            
        else:
            print(f'  ** Unknown colormap: {name}')
            cmap = plt.colormaps['gray']

    if cmap is None:
        cmap = plt.colormaps['gray']

    return cmap

#------------------------


def apply_colormap(image, colormap):
    
    color_map = get_cmap_by_name(colormap)

    # intensity = image[...,0] # use red channel
    intensity = ImageUtils.get_luminance(image)
    c_img = color_map(intensity)
    c_img[:, :, 3] = image[:, :, 3] # copy original alpha
    return c_img


#------------------------


def color_image(img, filter_name):
        
        # c_img = filter_image(img, filter_name)
        # c_img = apply_filter_color(img, filter_name)
        c_img = apply_colormap(img, filter_name)
        return c_img


