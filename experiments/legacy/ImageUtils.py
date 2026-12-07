# Utilities for processing images

import numpy as np
import glob
from astropy.io import fits
import matplotlib.pyplot as plt
from skimage.transform import resize
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops
from astropy.visualization import (AsinhStretch, ZScaleInterval,
                                 ImageNormalize, LinearStretch)

from skimage.filters import threshold_otsu

import numpy as np
import colorsys
from typing import Tuple, List, Union


# =========================
# Image Management

def center_and_resize_arrays(array1, array2, fill_value=0):
    """
    Checks if two arrays are the same size. If not, centers the smaller one in a new array of the same size as the larger one.
    
    Parameters:
        array1 (np.ndarray): The first array.
        array2 (np.ndarray): The second array.
        fill_value (int, float, etc.): The value to fill the new array with (default: 0).
        
    Returns:
        tuple: Resized versions of array1 and array2.
    """
    # Get shapes of the arrays
    shape1 = np.array(array1.shape)
    shape2 = np.array(array2.shape)

    if np.array_equal(shape1, shape2):
        return array1, array2  # Same size, return as is

    # Determine the larger and smaller shapes
    max_shape = np.maximum(shape1, shape2)
    
    # Create new arrays with the larger shape
    new_array1 = np.full(max_shape, fill_value, dtype=array1.dtype)
    new_array2 = np.full(max_shape, fill_value, dtype=array2.dtype)
    
    # Compute slices to center the smaller array in the larger shape
    slices1 = tuple(slice((m - s) // 2, (m - s) // 2 + s) for m, s in zip(max_shape, shape1))
    slices2 = tuple(slice((m - s) // 2, (m - s) // 2 + s) for m, s in zip(max_shape, shape2))
    
    # Copy the original data into the centered location
    new_array1[slices1] = array1
    new_array2[slices2] = array2

    return new_array1, new_array2

# ------------------------------------

def get_neutral_background(blend_mode, shape):
    """
    Return background image that has no effect for the specified blend mode.
    
    Args:
        blend_mode (str): The blend mode to get neutral background for
        shape (tuple): Shape of the desired background array
        
    Returns:
        numpy.ndarray: Background array that's neutral for the specified blend mode
    """
    neutral_values = {
        # White (1.0)
        "multiply": 1.0,
        "color_burn": 1.0,
        "darken": 1.0,
        "divide": 1.0,
        "linear_burn": 1.0,
        "darker_color": 1.0,
        
        # Black (0.0)
        "screen": 0.0,
        "color_dodge": 0.0,
        "linear_dodge": 0.0,
        "addition": 0.0,
        "lighten": 0.0,
        "difference": 0.0,
        "exclusion": 0.0,
        "normal": 0.0,
        "subtract": 0.0,
        "hard_mix": 0.0,
        "lighter_color": 0.0,
        
        # 50% Gray (0.5)
        "overlay": 0.5,
        "soft_light": 0.5,
        "hard_light": 0.5,
        "vivid_light": 0.5,
        "linear_light": 0.5,
        "pin_light": 0.5,
        
        # Color blend modes (0.5 for RGB)
        "color": 0.5,
        "hue": 0.5,
        "saturation": 0.5,
        "luminosity": 0.5
    }


    '''
    value = neutral_values.get(blend_mode, 0.0)
    bgnd = np.full(shape, value, dtype=np.float32)
    
    bgnd[:,:,:3] = 1.0

    '''
    
    bgnd = np.full(shape, 0.0, dtype=np.float32)
    bgnd[:,:,:3] = 1.0
    # bgnd[:,:,:0] = 1.0 # DEBUG

    return bgnd

# ------------------------------------
import numpy as np

def blend_images(base, blend, mode='normal', opacity=1.0):
    """
    Optimized version of blend_images using vectorized operations.
    
    Parameters:
        base: numpy array of shape (H,W,4) with values in range [0,1]
        blend: numpy array of shape (H,W,4) with values in range [0,1]
        mode: str, one of the supported blend modes
        opacity: float in range [0,1], controls the strength of the blend
        
    Returns:
        numpy array of shape (H,W,4) with values clipped to range [0,1]
    """
    if base.shape != blend.shape:
        print(f"  *** Images should have the same shape. {base.shape} vs {blend.shape}")
        print('       You should probably regenerate the imagese')
        base, blend = center_and_resize_arrays(base, blend)

    base = base.astype(np.float32)
    blend = blend.astype(np.float32)
    # Ensure inputs are float arrays in [0,1] range
    # base = np.clip(base.astype(float), 0, 1)
    # blend = np.clip(blend.astype(float), 0, 1)
    opacity = np.clip(float(opacity), 0, 1)

    # Split into RGB and alpha
    base_rgb = base[..., :3]
    base_alpha = base[..., 3:4]
    blend_rgb = blend[..., :3]
    blend_alpha = blend[..., 3:4] * opacity  # Scale alpha by opacity

    # # Apply opacity to blend image's RGB and alpha
    # blend_rgb = blend_rgb * opacity  # Scale RGB values by opacity
    # blend_alpha = blend[..., 3:4] * opacity  # Scale alpha by opacity

    def blend_hsl(b, s, component):
        """Vectorized HSL blending with luminosity mask."""
        base_hsl = rgb_to_hsl(b)
        blend_hsl = rgb_to_hsl(s)

        # Create mask where both base and blend luminosity > 0
        valid_mask = (base_hsl[..., 2] > 0.2) & (blend_hsl[..., 2] > 0.2)
        # valid_mask = (blend_hsl[..., 2] > 0.1) # ignore black areas of blend image

        # Initialize result with base values
        result_hsl = base_hsl.copy()

        # Apply blending only where mask is True
        if component == 'hue':
            result_hsl[valid_mask] = np.dstack([
                blend_hsl[..., 0][valid_mask],
                base_hsl[..., 1][valid_mask],
                base_hsl[..., 2][valid_mask]
            ])[0]
        elif component == 'hue_mix':
            print('hue_mix')
            ave = 0.5 * (base_hsl + blend_hsl)
            result_hsl[valid_mask] = np.dstack([
                ave[..., 0][valid_mask],
                base_hsl[..., 1][valid_mask],
                base_hsl[..., 2][valid_mask]
            ])[0]
        elif component == 'saturation':
            result_hsl[valid_mask] = np.dstack([
                base_hsl[..., 0][valid_mask],
                blend_hsl[..., 1][valid_mask],
                base_hsl[..., 2][valid_mask]
            ])[0]
        elif component == 'color':
            result_hsl[valid_mask] = np.dstack([
                blend_hsl[..., 0][valid_mask],
                blend_hsl[..., 1][valid_mask],
                base_hsl[..., 2][valid_mask]
                # (0.5*blend_hsl[..., 2] + 0.5*base_hsl[..., 2])[valid_mask]
            ])[0]
        elif component == 'color_ave':
            # take average of each component. blend cannot increase base luminosity though
            ave = 0.5 * (base_hsl + blend_hsl)
            l = np.where(ave[..., 2]>base_hsl[..., 2], base_hsl[..., 2], ave[..., 2])
            result_hsl[valid_mask] = np.dstack([
                ave[..., 0][valid_mask],
                ave[..., 1][valid_mask],
                l[valid_mask]
            ])[0]
        elif component == 'color_mix':
            # take average of hue and saturation. luminosity is unchanged
            ave = 0.5 * (base_hsl + blend_hsl)
            result_hsl[valid_mask] = np.dstack([
                ave[..., 0][valid_mask],
                ave[..., 1][valid_mask],
                base_hsl[..., 2][valid_mask]
            ])[0]
        else:  # luminosity
            result_hsl[valid_mask] = np.dstack([
                base_hsl[..., 0][valid_mask],
                base_hsl[..., 1][valid_mask],
                blend_hsl[..., 2][valid_mask]
            ])[0]

        return hsl_to_rgb(result_hsl)

    # Dictionary of vectorized blend functions (b=base, s=blend)
    layer_blend_functions = {
        "normal": lambda b, s: (b + s) / 2.0,
        "multiply": lambda b, s: b * s,
        "screen": lambda b, s: 1 - (1 - b) * (1 - s),
        "overlay": lambda b, s: np.where(b <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s)),
        "darken": lambda b, s: np.minimum(b, s),
        "lighten": lambda b, s: np.maximum(b, s),
        "color_dodge": lambda b, s: np.where(s >= 1, 1, np.minimum(1, b / np.maximum(1 - s, 1e-7))),
        "color_burn": lambda b, s: np.where(s <= 0, 0, 1 - np.minimum(1, (1 - b) / np.maximum(s, 1e-7))),
        "hard_light": lambda b, s: np.where(s <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s)),
        "soft_light": lambda b, s: np.where(
            s <= 0.5,
            b * (2 * s + 0.5),
            b + (2 * s - 1) * (np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(b)) - b),
        ),
        "soft_dark": lambda b, s: np.where(
            s > 0.5,
            # When blend color is > 0.5, darken
            b * (1.5 - s),  # This creates a darkening effect
            # When blend color is ≤ 0.5, use modified soft light formula
            b + (2 * s - 1) * (np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(b)) - b),
        ),
        "difference": lambda b, s: np.abs(b - s),
        "exclusion": lambda b, s: b + s - 2 * b * s,
        "linear_dodge": lambda b, s: np.minimum(1, b + s),
        "linear_burn": lambda b, s: np.maximum(0, b + s - 1),
        "linear_light": lambda b, s: np.clip(b + 2 * s - 1, 0, 1),
        "vivid_light": lambda b, s: np.where(
            s <= 0.5,
            1 - np.minimum(1, (1 - b) / np.maximum(2 * s, 1e-7)),
            np.minimum(1, b / np.maximum(2 * (1 - s), 1e-7)),
        ),
        "pin_light": lambda b, s: np.where(s <= 0.5, np.minimum(b, 2 * s), np.maximum(b, 2 * s - 1)),
        "hard_mix": lambda b, s: (b + s > 1).astype(float),
        "divide": lambda b, s: np.clip(b / np.maximum(s, 1e-7), 0, 1),
        "subtract": lambda b, s: np.maximum(0, b - s),
        "add": lambda b, s: (b + s), # be sure to normalise after this!
        "dark_normal": lambda b, s: np.where(s > 0.0, (b + s) / 2, b),
        "dark_multiply": lambda b, s: np.where(s > 0.0, b * s, b),
        "dark_overlay": lambda b, s: np.where(s > 0.0, np.where(b <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s)), b),
        "dark_soft": lambda b, s: np.where(
            s > 0.0,
            (
                np.where(
                    s > 0.5,
                    b * (1.5 - s),
                    b + (2 * s - 1) * (np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(b)) - b),
                )
            ),
            b,
        ),
        # if base and blend > 0 use normal mode, else return base
        "custom_normal": lambda b, s: np.where(b > 0.05, 
                                               np.where(s > 0.05, (b + s) / 2.0, b),
                                               b), 
        # if base and blend > 0 use overlay mode, else return base
        "custom_overlay": lambda b, s: np.where(b > 0.05, 
                                                np.where(s > 0.05,
                                                         np.where(b <= 0.5, 
                                                                  2 * b * s, 
                                                                  1 - 2 * (1 - b) * (1 - s)), 
                                                         b), 
                                                b),
        # if base==0 use blend; if blend==0 use base; else use soft light mode
        "custom_soft": lambda b, s: np.where(b > 0.05,
                                             np.where(s > 0.05,
                                                      np.where(s > 0.5,
                                                               b * (1.5 - s),
                                                               b + (2 * s - 1) *
                                                               (np.where(b <= 0.25,
                                                                         ((16 * b - 12) * b + 4) * b,
                                                                         np.sqrt(b)) - b)),
                                                    b), 
                                             b),
        "custom_lighten": lambda b, s: np.where(b > 0.05,
                                                np.where(s > 0.05, 
                                                         np.where(b>s, (b+s)/2.0, s),
                                                         b),
                                                b),
    }

    # Add HSL blend modes
    hsl_modes = {
        'hue': lambda b, s: blend_hsl(b, s, 'hue'),
        'hue_mix': lambda b, s: blend_hsl(b, s, 'hue_mix'),
        'saturation': lambda b, s: blend_hsl(b, s, 'saturation'),
        'color': lambda b, s: blend_hsl(b, s, 'color'),
        'color_ave': lambda b, s: blend_hsl(b, s, 'color_ave'),
        'color_mix': lambda b, s: blend_hsl(b, s, 'color_mix'),
        'luminosity': lambda b, s: blend_hsl(b, s, 'luminosity')
    }
    layer_blend_functions.update(hsl_modes)

    if mode not in layer_blend_functions:
        print(f'  *** supported modes:\n{layer_blend_functions.keys()}')
        raise ValueError(f"Unsupported blend mode: {mode}")

    def opacity_blend_function(base_func):
        """Wrap blend functions to incorporate opacity"""
        def wrapped_func(b, s):
            # Interpolate between base and blended result based on opacity
            blended = base_func(b, s)
            return b + opacity * (blended - b)
        return wrapped_func

    # Modify all blend functions to respect opacity
    blend_functions = {
        mode: opacity_blend_function(func) 
        for mode, func in layer_blend_functions.items()
    }

    # Apply the blend mode
    # blended_rgb = blend_functions[mode](base_rgb, blend_rgb)
    blended_rgb = layer_blend_functions[mode](base_rgb, blend_rgb)

    # Apply alpha compositing (vectorized)
    result_rgb = blended_rgb * blend_alpha + base_rgb * (1 - blend_alpha)
    result_alpha = blend_alpha + base_alpha * (1 - blend_alpha)
    # result_alpha = base_alpha

    # Combine RGB and alpha (vectorized)
    # return np.clip(np.dstack([result_rgb, result_alpha]), 0, 1)
    return np.dstack([result_rgb, result_alpha]) # deliberately NOT clipped


def rgb_to_hsl(rgb):

    return cv2.cvtColor(rgb[:,:,:3], cv2.COLOR_RGB2HSV)

    """Convert RGB to HSL color space."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    
    max_rgb = np.maximum.reduce([r, g, b])
    min_rgb = np.minimum.reduce([r, g, b])
    diff = max_rgb - min_rgb
    
    l = (max_rgb + min_rgb) / 2
    
    # Avoid divide by zero for saturation
    s = np.where(diff == 0, 0, diff / (1 - np.abs(2 * l - 1) + 1e-7))
    
    # Calculate hue
    h = np.zeros_like(r)
    
    # Red is max
    mask = (max_rgb == r)
    h[mask] = (g[mask] - b[mask]) / (diff[mask] + 1e-7) % 6
    
    # Green is max
    mask = (max_rgb == g)
    h[mask] = ((b[mask] - r[mask]) / (diff[mask] + 1e-7)) + 2
    
    # Blue is max
    mask = (max_rgb == b)
    h[mask] = ((r[mask] - g[mask]) / (diff[mask] + 1e-7)) + 4
    
    h = h / 6
    
    return np.stack([h, s, l], axis=-1)

def hsl_to_rgb(hsl):

    return cv2.cvtColor(hsl[:,:,:3], cv2.COLOR_HSV2RGB)

    """Convert HSL to RGB color space."""
    h, s, l = hsl[..., 0], hsl[..., 1], hsl[..., 2]
    
    c = (1 - np.abs(2 * l - 1)) * s
    x = c * (1 - np.abs((h * 6) % 2 - 1))
    m = l - c/2
    
    rgb = np.zeros(hsl.shape)
    
    # Red channel
    mask = (h < 1/6) | (h >= 5/6)
    rgb[..., 0][mask] = c[mask]
    mask = (h >= 1/6) & (h < 2/6)
    rgb[..., 0][mask] = x[mask]
    mask = (h >= 4/6) & (h < 5/6)
    rgb[..., 0][mask] = x[mask]
    
    # Green channel
    mask = (h >= 1/6) & (h < 3/6)
    rgb[..., 1][mask] = c[mask]
    mask = (h < 1/6)
    rgb[..., 1][mask] = x[mask]
    mask = (h >= 3/6) & (h < 4/6)
    rgb[..., 1][mask] = x[mask]
    
    # Blue channel
    mask = (h >= 3/6) & (h < 5/6)
    rgb[..., 2][mask] = c[mask]
    mask = (h >= 2/6) & (h < 3/6)
    rgb[..., 2][mask] = x[mask]
    mask = (h >= 5/6)
    rgb[..., 2][mask] = x[mask]
    
    return rgb + m[..., np.newaxis]

def get_luminance(rgba):
    """Convert RGB to HSL color space."""
    r, g, b = rgba[..., 0], rgba[..., 1], rgba[..., 2]
    
    max_rgb = np.maximum.reduce([r, g, b])
    min_rgb = np.minimum.reduce([r, g, b])
    diff = max_rgb - min_rgb
    
    l = (max_rgb + min_rgb) / 2

    return l

# ------------------------------------

from typing import List, Union
from PIL import Image
import numpy as np
from psd_tools import PSDImage
from psd_tools.constants import BlendMode
import os

# Increase PIL's image size limit
# Set to None to remove limit entirely, or set to a higher number if needed
Image.MAX_IMAGE_PIXELS = None  # or e.g., 933120000 for a specific limit

def normalize_array(arr: np.ndarray) -> np.ndarray:
    """
    Normalize array to 0-255 range, handling different data types and ranges.
    
    Args:
        arr: Input numpy array (can be float or int)
        
    Returns:
        Normalized array as uint8 (0-255)
    """
    # Handle NaN values
    if np.issubdtype(arr.dtype, np.floating):
        arr = np.nan_to_num(arr, nan=1.0, posinf=1.0, neginf=1.0)
    
    # If already in 0-255 range and integer type, return as is
    if np.issubdtype(arr.dtype, np.integer) and arr.max() <= 255 and arr.min() >= 0:
        return arr.astype(np.uint8)
    
    # Normalize float arrays
    if np.issubdtype(arr.dtype, np.floating):
        # Handle case where data is already in 0-1 range
        if arr.max() <= 1.0 and arr.min() >= 0:
            return (arr * 255).astype(np.uint8)
        # Otherwise normalize to 0-1 range first
        else:
            arr_min = arr.min()
            arr_max = arr.max()
            if arr_max != arr_min:
                arr_normalized = (arr - arr_min) / (arr_max - arr_min)
                return (arr_normalized * 255).astype(np.uint8)
            else:
                return np.zeros_like(arr, dtype=np.uint8)
    
    # For other integer arrays, normalize to 0-255 range
    arr_min = arr.min()
    arr_max = arr.max()
    if arr_max != arr_min:
        arr_normalized = (arr - arr_min) * (255.0 / (arr_max - arr_min))
        return arr_normalized.astype(np.uint8)
    else:
        return np.zeros_like(arr, dtype=np.uint8)

# ------------------------

def create_overlay_psd(
    images: List[Union[str, Image.Image, np.ndarray]],
    output_path: str,
    layer_names: List[str] = None,
    max_image_pixels: Union[int, None] = None
) -> None:
    """
    Creates a PSD file from a list of images, with each image as a separate layer
    using the overlay blend mode. Supports float arrays and automatic normalization.
    
    Args:
        images: List of image paths, PIL Images, or numpy arrays (float or int)
        output_path: Path where the PSD file should be saved
        layer_names: Optional list of names for each layer. If None, uses numbered layers
        max_image_pixels: Maximum allowed image size in pixels. None for no limit
    
    Returns:
        None - saves PSD file to specified path
    """
    # Set image size limit for this function call
    original_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_image_pixels
    
    try:
        # Check if images is a list or array-like
        if isinstance(images, np.ndarray):
            if images.size == 0:
                raise ValueError("No images provided (empty array)")
            images = list(images)
        elif len(images) == 0:
            raise ValueError("No images provided (empty list)")
            
        # Initialize list to store processed images
        pil_images = []
        
        # Process each input image
        for img in images:
            if isinstance(img, str):
                # Load image from path
                pil_img = Image.open(img)
            elif isinstance(img, np.ndarray):
                # Handle different array types
                if len(img.shape) == 2:
                    # Single channel - convert to 3 channel
                    img = np.stack([img] * 3, axis=-1)
                elif len(img.shape) == 3 and img.shape[2] not in [3, 4]:
                    raise ValueError(f"Array must have 1, 3, or 4 channels, got {img.shape[2]}")
                
                # Normalize the array
                normalized_img = normalize_array(img)
                
                # Convert numpy array to PIL Image
                if normalized_img.shape[2] == 3:
                    pil_img = Image.fromarray(normalized_img, 'RGB')
                else:
                    pil_img = Image.fromarray(normalized_img, 'RGBA')
            elif isinstance(img, Image.Image):
                pil_img = img
            else:
                raise ValueError(f"Unsupported image type: {type(img)}")
            
            # Convert to RGBA if not already
            if pil_img.mode != 'RGBA':
                pil_img = pil_img.convert('RGBA')
                
            pil_images.append(pil_img)
        
        # Get dimensions from first image
        width, height = pil_images[0].size
        
        # Verify all images have the same dimensions
        if not all(img.size == (width, height) for img in pil_images):
            raise ValueError("All images must have the same dimensions")
        
        # Create new PSD
        psd = PSDImage.new(mode='RGBA', size=(width, height))
        
        # Generate layer names if not provided
        if layer_names is None:
            layer_names = [f"Layer {i+1}" for i in range(len(pil_images))]
        elif len(layer_names) != len(pil_images):
            raise ValueError("Number of layer names must match number of images")
        
        # Add layers in reverse order (bottom to top)
        for img, name in zip(reversed(pil_images), reversed(layer_names)):
            layer = psd.create_layer(name=name)
            layer.composite(img)
            layer.blend_mode = BlendMode.OVERLAY
        
        # Save the PSD
        psd.save(output_path)
        
    finally:
        # Restore original limit
        Image.MAX_IMAGE_PIXELS = original_limit


'''
# Example usage
def demo_psd_creation():
    # Demonstrates how to use the PSD creator with different image types including float arrays
    # Example with float arrays
    float_arrays = [
        np.random.random((100, 100)) * 1000,  # Random floats in range 0-1000
        np.random.random((100, 100)),         # Random floats in range 0-1
        np.array([[0.5, 0.7], [0.2, 0.9]])    # Small float array
    ]
    layer_names = ["Large Range", "Unit Range", "Small Array"]
    create_overlay_psd(float_arrays, "float_arrays.psd", layer_names)

'''


# ------------------------

# NOTE: this does not work (yet)
def set_alpha_channel(image, alpha_value):
    """
    Set the alpha channel of an image to a specified value.
    If the image doesn't have an alpha channel, one will be added.
    
    Parameters:
    image (numpy.ndarray): Input image as a numpy array (H,W,C)
    alpha_value (float or int): Alpha value (0-255 for uint8, 0-1 for float)
    
    Returns:
    numpy.ndarray: Image with modified/added alpha channel
    """
    # Determine if working with float or int images
    is_float = np.issubdtype(image.dtype, np.floating)
    
    # Normalize alpha value based on data type
    if is_float:
        alpha_value = np.clip(float(alpha_value), 0.0, 1.0)
        if alpha_value > 1.0:  # If input was in 0-255 range
            alpha_value /= 255.0
    else:
        alpha_value = np.clip(int(alpha_value), 0, 255)
        if alpha_value <= 1.0:  # If input was in 0-1 range
            alpha_value = int(alpha_value * 255)
    
    # Get image dimensions
    height, width = image.shape[:2]
    
    # Check if image has channels dimension
    if len(image.shape) == 2:
        # Convert grayscale to RGB
        image = np.stack([image] * 3, axis=-1)
    
    # Get number of channels
    channels = image.shape[2] if len(image.shape) > 2 else 1
    
    # Create output array with same data type as input
    if channels == 4:
        # Image already has alpha channel, just modify it
        result = image.copy()
        result[:, :, 3] = alpha_value
    else:
        # Create new array with alpha channel
        result = np.zeros((height, width, 4), dtype=image.dtype)
        # Copy RGB channels
        result[:, :, :3] = image if channels == 3 else np.stack([image] * 3, axis=-1)
        # Set alpha channel
        result[:, :, 3] = alpha_value
    
    return result


def make_black_transparent(rgba_array, threshold=0.05):
    # Create a mask where RGB values are below threshold
    black_mask = np.all(rgba_array[:, :, :3] <= threshold, axis=2)
    # rgba_array[black_mask, 3] = 0
    rgba_array[black_mask] = 0
    return rgba_array

# ------------------------

def colorize_array(image_array, target_color):
    """
    Colorize a grayscale image array with a specified RGB color while preserving luminance.
    Supports both float (0-1) and integer (0-255) formats for input array and target color.
    
    Parameters:
    image_array (numpy.ndarray): RGBA numpy array in float (0-1) or int (0-255) format
    target_color (tuple): RGB color tuple in float (0-1) or int (0-255) format
    
    Returns:
    numpy.ndarray: Colorized image array in RGBA format, matching input type
    """
    # Determine if input is float or int
    is_input_float = np.issubdtype(image_array.dtype, np.floating)
    
    # Convert input array to float 0-1 range if needed
    if not is_input_float:
        image_array = image_array.astype(np.float32) / 255.0
    
    # Ensure target color is in 0-1 range
    if any(c > 1.0 for c in target_color):
        r, g, b, a = [x / 255.0 for x in target_color]
    else:
        r, g, b, a = target_color
        
    # # Convert RGBA to grayscale using luminance coefficients
    # grayscale = np.dot(image_array[..., :3], [0.299, 0.587, 0.114])
    # grayscale = image_array[:, :, 0]  # Use the R channel
    intensity = get_luminance(image_array)
    
    # Create colored image by multiplying each channel
    colored = np.zeros((*grayscale.shape, 4), dtype=np.float32)
    colored[..., 0] = grayscale * r  # Red channel
    colored[..., 1] = grayscale * g  # Green channel
    colored[..., 2] = grayscale * b  # Blue channel
    
    # Preserve original alpha channel
    colored[..., 3] = image_array[..., 3]
    
    # Convert back to original format if input was integer
    if not is_input_float:
        colored = (colored * 255).clip(0, 255).astype(np.uint8)
    
    return colored

# ---------------------------------

from scipy.ndimage import gaussian_filter

def feather_edges(image, feather_amount=30, preserve_alpha=True):
    """
    Feather (soft fade) the edges of an RGBA image while preserving internal detail.
    
    Parameters:
    -----------
    image : numpy.ndarray
        RGBA image as a numpy array with shape (height, width, 4)
    feather_amount : int
        Size of the feathering effect in pixels
    preserve_alpha : bool
        If True, only feathers existing transparent areas
        If False, feathers all edges including opaque ones
        
    Returns:
    --------
    numpy.ndarray
        Feathered image with same shape as input
    """
    if image.shape[2] != 4:
        raise ValueError("Image must be RGBA (4 channels)")
    
    # Work with float values for more precise calculations
    # img_float = image.astype(np.float32) / 255.0
    img_float = image.astype(np.float32)
    
    # Extract alpha channel
    alpha = img_float[:, :, 3]
    
    if preserve_alpha:
        # Only feather existing transparent areas
        mask = alpha < 1.0
    else:
        # Feather all edges
        mask = np.ones_like(alpha)
    
    # Create feathered alpha mask
    feathered_alpha = alpha.copy()
    if np.any(mask):  # Only process if there are pixels to feather
        # Apply gaussian blur to create soft edges
        blurred = gaussian_filter(alpha, sigma=feather_amount/3)
        
        # Enhance contrast of the feathered edges
        enhanced = np.clip((blurred - 0.5) * 1.5 + 0.5, 0, 1)
        
        # Apply feathering only where masked
        feathered_alpha[mask] = enhanced[mask]
    
    # Create output image
    result = img_float.copy()
    
    # Apply feathered alpha while preserving RGB values
    result[:, :, 3] = feathered_alpha
    
    # # Convert back to 8-bit
    # return (result * 255).astype(np.uint8)
    return result

# ---------------------
RGBAFloat = Tuple[float, float, float, float]  # Type alias for RGBA tuple

def adjust_brightness(rgba: RGBAFloat, factor: float) -> RGBAFloat:
    """
    Adjust the brightness of a color while maintaining alpha.
    
    Args:
        rgba: Tuple of (r, g, b, a) values, each in range 0-1
        factor: Multiplication factor for brightness adjustment
    
    Returns:
        New RGBA tuple with adjusted brightness
    """
    return (
        min(0.9, max(0.01, rgba[0] * factor)),
        min(0.9, max(0.01, rgba[1] * factor)),
        min(0.9, max(0.01, rgba[2] * factor)),
        rgba[3]
    )

# -------------------------


def mask_outliers(image, threshold=0.05):
    """
    Sets alpha channel to 0 for pixels that are nearly black or white in an RGBA image.
    
    Parameters:
    image: numpy.ndarray
        Float RGBA image array with values in range [0, 1]
    threshold: float
        How close to black/white a pixel needs to be (default 0.01)
        
    Returns:
    numpy.ndarray
        Modified copy of the input image
    """
    # Create a copy to avoid modifying the original
    result = image.copy()
    
    # Get RGB channels (exclude alpha)
    rgb = result[..., :3]
    
    # Find nearly black pixels (all RGB values close to 0)
    black_mask = np.all(rgb <= threshold, axis=-1)
    
    # Find nearly white pixels (all RGB values close to 1)
    white_mask = np.all(rgb >= (1 - threshold), axis=-1)
    
    # Combine masks and set alpha to 0 for matching pixels
    # result[..., 3][black_mask | white_mask] = 0
    result[...][black_mask] = 0
    result[..., :3][white_mask] = 1 - threshold
    
    return result


# ----------------------------

def get_hsv_colormap(rgba, name='custom_cmap', n_colors=256):
    """
    Create a colormap that maps intensity values to shades of a target color.
    
    Parameters:
    -----------
    rgba : tuple
        RGBA color values in range [0, 1]
    name : str
        Name for the colormap
    n_colors : int
        Number of colors in the colormap
        
    Returns:
    --------
    matplotlib.colors.LinearSegmentedColormap
        Colormap object that maps intensities to color shades
    """
    # Extract RGB (ignore alpha for color mapping)
    r, g, b = rgba[:3]
    
    # Normalize the color components relative to the maximum component
    max_component = max(r, g, b)
    if max_component > 0:
        r_norm = r / max_component
        g_norm = g / max_component
        b_norm = b / max_component
    else:
        r_norm, g_norm, b_norm = r, g, b
    
    # Create the color segments with better handling of full range
    colors = []
    
    # Add control points
    for t in [0, 0.2, 0.4, 0.6, 0.8, 1.0]:
        colors.append((
            t,
            (r_norm * t, g_norm * t, b_norm * t)
        ))
    
    # Create color tuples for RGB channels
    r_tuples = [(x, c[0], c[0]) for x, c in colors]
    g_tuples = [(x, c[1], c[1]) for x, c in colors]
    b_tuples = [(x, c[2], c[2]) for x, c in colors]
    
    # Create colormap dictionary
    cmap_dict = {'red': r_tuples, 'green': g_tuples, 'blue': b_tuples}
    
    return LinearSegmentedColormap(name, cmap_dict, N=n_colors)

# ----------------------------

def mask_image(img, mask, opacity=1.0):
    import numpy as np

    # Ensure mask is broadcastable to img shape
    if not np.array_equal(img.shape, mask.shape):
        print(f"  *** Image dimensions must match. {img.shape} vs {mask.shape}")
        return img

    gray_mask = get_luminance(mask)
    gray_mask *= opacity

    # Apply the mask
    masked_image = img.copy()  # Create a copy to preserve the original
    masked_image[:, :, :3] *= gray_mask[..., np.newaxis]  # Scale RGB channels by the mask
    masked_image[:, :, 3] = gray_mask  # Set the alpha channel to the mask

    # Find nearly black pixels (all RGB values close to 0)
    black_mask = np.all(masked_image < 0.1, axis=-1)
    
    # set alpha to 0 for matching pixels
    # masked_image[:, :, :3][black_mask] = 0.0
    masked_image[...][black_mask] = 0.0
    # masked_image[..., 3][black_mask] = 0.0

    # Result: masked_image is the RGBA image after applying the grayscale mask
    return masked_image

# ----------------------------

def zscore_normalize(image):
    """
    Perform z-score normalization on an RGBA image while preserving alpha channel.
    
    Parameters:
    -----------
    image : numpy.ndarray
        RGBA image as float array with shape (height, width, 4)
        
    Returns:
    --------
    numpy.ndarray
        Normalized RGBA image with same shape as input
    """
    # Make a copy to avoid modifying original
    normalized = image.copy()
    
    # Only normalize RGB channels, preserve alpha
    rgb = image[..., :3]
    
    # Calculate mean and std dev for RGB channels
    mean = np.mean(rgb)
    std = np.std(rgb)
    
    # Normalize RGB channels
    if std != 0:
        normalized[..., :3] = (rgb - mean) / std
    else:
        normalized[..., :3] = rgb - mean
        
    # Clip RGB values to valid range [0, 1]
    normalized[..., :3] = np.clip(normalized[..., :3], 0, 1)
    
    # Alpha channel remains unchanged
    normalized[..., 3] = image[..., 3]
    
    return normalized


def log_stretch(image, scale=1.0):
    # Determine if input is float or int
    is_input_float = np.issubdtype(image.dtype, np.floating)
    
    # Convert input array to float 0-1 range if needed
    if not is_input_float:
        image2 = image.astype(np.float32) / 255.0
    else:
        image2 = image
    image2 = np.nan_to_num(image2, nan=1.0, posinf=1.0, neginf=1.0)
    image2 = np.clip(image2, 0, None)  # Clamp negative values to 0
    # print(f'    min:{np.min(image2)} max:{np.max(image2)}')
    return np.log1p(image2 * scale) / np.log1p(scale)

import cv2
def histogram_equalization(image):
    image_uint8 = (image * 255).astype(np.uint8)  # Convert to 8-bit
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
    enhanced = clahe.apply(image_uint8)
    return enhanced

def enhance_midtones(image, shadow_strength=0.5, highlight_strength=0.1,
                     shadow_threshold=0.3, highlight_threshold=0.7):
    """
    Enhance midtones with separate control over shadows and highlights.
    
    Parameters:
    image: numpy array of values between 0 and 1
    shadow_strength: enhancement strength for darker areas (default 0.5)
    highlight_strength: enhancement strength for brighter areas (default 0.1)
    shadow_threshold: where shadow enhancement begins to fade (default 0.3)
    highlight_threshold: where highlight enhancement begins to fade (default 0.7)
    
    Returns:
    numpy array with enhanced midtones
    """
    # Ensure input is float between 0 and 1
    x = np.clip(image, 0, 1)
    
    # Create masks for different tonal ranges
    shadow_mask = x < shadow_threshold
    highlight_mask = x > highlight_threshold
    midtone_mask = ~(shadow_mask | highlight_mask)
    
    # Initialize output array
    enhanced = x.copy()
    
    # Enhance shadows
    shadow_region = x[shadow_mask]
    if len(shadow_region) > 0:
        shadow_curve = shadow_threshold * (shadow_region / shadow_threshold) ** (1 / (1 + shadow_strength))
        enhanced[shadow_mask] = shadow_curve
    
    # Enhance highlights
    highlight_region = x[highlight_mask]
    if len(highlight_region) > 0:
        highlight_range = 1 - highlight_threshold
        relative_highlights = (highlight_region - highlight_threshold) / highlight_range
        highlight_curve = highlight_threshold + highlight_range * relative_highlights ** (1 + highlight_strength)
        enhanced[highlight_mask] = highlight_curve
    
    # Enhance midtones (smooth transition between shadows and highlights)
    midtone_region = x[midtone_mask]
    if len(midtone_region) > 0:
        # Create smooth transition between shadow and highlight adjustments
        relative_pos = (midtone_region - shadow_threshold) / (highlight_threshold - shadow_threshold)
        shadow_contribution = shadow_strength * (1 - relative_pos)
        highlight_contribution = highlight_strength * relative_pos
        strength = shadow_contribution + highlight_contribution
        
        enhanced[midtone_mask] = midtone_region + (np.sin((midtone_region - 0.5) * np.pi) * strength)
    
    return np.clip(enhanced, 0, 1)


def gamma_correct(image, gamma=2.2):
    return np.power(image, gamma)

def zscale_normalize(image):
    """
    Perform z-scale normalization on an RGBA image while preserving alpha channel.
    Uses the same algorithm as IRAF's zscale for robust scaling of astronomical images.
    
    Parameters:
    -----------
    image : numpy.ndarray
        RGBA image as float array with shape (height, width, 4)
        
    Returns:
    --------
    numpy.ndarray
        Z-scale normalized RGBA image with same shape as input
    """
    # Make a copy to avoid modifying original
    result = image.copy()
    
    zscale = ZScaleInterval()
    
    # find vmin, vmax
    vmin = 1.0
    vmax = 0.0
    for i in range(3):  # Apply to R,G,B separately
        vmin_c, vmax_c = zscale.get_limits(result[..., i])
        vmin = min(vmin, vmin_c)
        vmax = max(vmax, vmax_c)

    print(f'  vmin:{vmin} vmax:{vmax}')

    if abs(vmax-vmin) == 1.0:
        print('    Image already normal. Ignoring')
        return result

    if abs(vmax-vmin) < 0.01:
        print('    Unable to zscale')
        return result
    
    # Apply stretch to RGB channels
    for i in range(3):  # Apply to R,G,B separately
        channel = image[..., i]
        # channel = log_stretch(image[..., i])

        # u_chan = (channel * 255).astype(np.uint8) 
        # vmin, vmax = zscale.get_limits(channel)
        # print(f'  vmin:{vmin} vmax:{vmax}')
        # vmin, vmax = zscale.get_limits(u_chan)
        if abs(vmax-vmin) == 1.0:
            print('    Image already normal. Ignoring')
            result[..., i] = channel

            # # try excluding outliers:
            # p_low, p_high = np.percentile(channel, (1, 99))  # Ignore extreme outliers
            # print(f'    p_low:{p_low} p_high:{p_high}')
            # # print("    Unique values:", np.unique(channel))
            # result[..., i] = np.clip((channel - p_low) / (p_high - p_low), 0, 1)

        elif abs(vmax-vmin) > 0.01:
            print(f'    zscale channel[{i}]')
            # print("    Unique values:", np.unique(channel))
            norm = ImageNormalize(vmin=vmin, vmax=vmax, stretch=LinearStretch())
            # norm = ImageNormalize(vmin=vmin, vmax=vmax, stretch=AsinhStretch(a=0.5))

            # result[..., i] = histogram_equalization(channel)
            result[..., i] = norm(channel)

        else:
            print(f'    unable to zscale channel[{i}]')
            print("    Min:", np.min(channel), " Max:", np.max(channel))

            # try excluding outliers:
            p_low, p_high = np.percentile(channel, (1, 99))  # Ignore extreme outliers
            # p_low = np.min(channel)
            # p_high = np.max(channel)
            # print("Unique values:", np.unique(channel))
            if p_high > p_low:
                print('    Reverting to outlier filtering')
                print(f'    p_low:{p_low} p_high:{p_high}')
                result[..., i] = np.clip((channel - p_low) / (p_high - p_low), 0, 1)
            else:
                print('    Unable to normalise')
                result[..., i] = channel
   

    # Clip RGB values to valid range [0, 1]
    result[..., :3] = np.clip(result[..., :3], 0, 1)
    
    # Alpha channel remains unchanged
    result[..., 3] = image[..., 3]
    
    return result


def minmax_normalize(image):
    # Make a copy to avoid modifying original
    result = image.copy()

    # Separate channels
    r, g, b, a = image[:,:,0], image[:,:,1], image[:,:,2], image[:,:,3]
    
    # Create mask for non-black pixels (considering alpha and RGB)
    mask = (a > 0) & ((r > 0) | (g > 0) | (b > 0))

    # find vmin, vmax
    vmin = 1.0
    vmax = 0.0
    for channel in range(3):
        channel_data = result[:,:,channel]
        masked_channel = channel_data[mask]
        vmin_c, vmax_c = np.percentile(masked_channel, (1, 99))  # Ignore extreme outliers
        vmin = min(vmin, vmin_c)
        vmax = max(vmax, vmax_c)


    if (vmax > vmin):
        print(f'    vmin:{vmin} vmax:{vmax}')
        norm = np.clip((result - vmin) / (vmax - vmin), 0.0, 1.0)
        result[mask] = norm[mask]

    # # Normalize each RGB channel separately
    # for channel in range(3):
    #     channel_data = result[:,:,channel]
    #     masked_channel = channel_data[mask]
    #     # if (vmax > vmin) and vmax > 1.0:
    #     if (vmax > vmin):
    #         print(f'    channel[{channel}] - vmin:{vmin} vmax:{vmax}')
    #         result[:,:,channel][mask] = np.clip((masked_channel - vmin) / (vmax - vmin), 0.0, 1.0)

    result = np.nan_to_num(result, nan=1.0, posinf=1.0, neginf=1.0)

    return result


# Normalise, but cap max value to specified value. This results in an image where the max pixel value is the 'cap'
def capped_normalize(image, cap=0.98):

    """ Normalize image so that the max pixel is `cap` instead of 1. """
    # Handle alpha channel separately if present
    if image.shape[2] == 4:  # RGBA
        rgb = image[:,:,:3]
        alpha = image[:,:,3:4]
    else:
        rgb = image
        alpha = None
    
    # Find global min and max across all RGB channels
    global_min = np.min(rgb)
    global_max = np.max(rgb)
    
    # Apply the same scaling to all channels
    if global_max > global_min:  # Avoid division by zero
        normalized_rgb = (rgb - global_min) / (global_max - global_min)
    else:
        normalized_rgb = np.zeros_like(rgb)
    
    # Recombine with alpha if needed
    if alpha is not None:
        normalized_image = np.concatenate([normalized_rgb, alpha], axis=2)
    else:
        normalized_image = normalized_rgb

    normalized_image = normalized_image * cap

    return normalized_image


# --------------------------

def add_weighted_images(image1, image2):
    """
    Add two RGBA images together, using alpha as a weight.
    This accumulates the RGB values weighted by their alpha values.
    
    Parameters:
    image1, image2: NumPy arrays of shape (height, width, 4) 
                    with RGBA channels in any range
    
    Returns:
    combined: NumPy array with the weighted sum
    """
    # Extract RGB and alpha channels
    rgb1 = image1[:, :, :3]
    alpha1 = image1[:, :, 3:4]
    
    rgb2 = image2[:, :, :3]
    alpha2 = image2[:, :, 3:4]
    
    # Weight RGB values by their alpha
    weighted_rgb1 = rgb1 * alpha1
    weighted_rgb2 = rgb2 * alpha2
    
    # Add the weighted RGB values
    combined_rgb = weighted_rgb1 + weighted_rgb2
    
    # Add the alpha channels
    combined_alpha = alpha1 + alpha2
    
    # Combine RGB and alpha
    return np.concatenate([combined_rgb, combined_alpha], axis=2)

# --------------------------

def save_image(image, filepath):
    # Ensure values are in the range [0, 255] and convert to uint8
    if (image.dtype == np.float64) or (image.dtype == np.float32):
        image = (image * 255).astype(np.uint8)

    save_image = Image.fromarray(image)
    print(f'  Saving image to {filepath}...')
    save_image.save(filepath)
    return

# --------------------------


def threshold_image(image, method='std', std_factor=1.5):
    """
    Threshold an RGBA image, setting pixels below threshold to black.
    
    Parameters:
    - image: NumPy array of shape (height, width, 4) with float values
    - method: Threshold determination method
      - 'std': Use mean - (std_factor * standard deviation)
      - 'percentile': Use a percentile of pixel intensities
      - 'otsu': Use Otsu's method for automatic thresholding
    - std_factor: Number of standard deviations below mean (for 'std' method)
    
    Returns:
    - Thresholded image with black pixels where intensity is below threshold
    """
    # Create a copy of the image to avoid modifying the original
    thresholded = image.copy()
    
    # Calculate intensity (using luminance for RGB channels)
    intensity = 0.299 * image[:,:,0] + 0.587 * image[:,:,1] + 0.114 * image[:,:,2]
    
    # Determine threshold based on selected method
    if method == 'std':
        # Threshold based on mean and standard deviation
        threshold = np.mean(intensity) - (std_factor * np.std(intensity))
    
    elif method == 'percentile':
        # Threshold based on a low percentile (e.g., 10th percentile)
        threshold = np.percentile(intensity, 10)
    
    elif method == 'otsu':
        # Otsu's method requires scikit-image
        threshold = threshold_otsu(intensity)
    
    else:
        raise ValueError("Invalid thresholding method")
    
    # Create a mask for pixels below threshold
    mask = intensity < threshold
    
    # Set pixels below threshold to black (preserving alpha)
    thresholded[mask, 0] = 0  # Red channel
    thresholded[mask, 1] = 0  # Green channel
    thresholded[mask, 2] = 0  # Blue channel
    
    return thresholded

# Example usage
# Assuming 'image' is your RGBA NumPy array with float values
# thresholded_image = threshold_image(image, method='std', std_factor=1.5)
# thresholded_image = threshold_image(image, method='percentile')
# thresholded_image = threshold_image(image, method='otsu')

# --------------------------

# set all 'dark' pixels to black
def trim_blacks(image, threshold=0.3):

    # return threshold_image(image, method='otsu')

    clipped_img = image.copy()

    # Create a mask for pixels that are "dark" in all RGB channels
    dark_mask = np.all(clipped_img[:, :, :3] < threshold, axis=2)

    # Set all dark pixels to black (R=0, G=0, B=0) and preserve alpha
    clipped_img[dark_mask, :3] = 0  # Set RGB channels to 0 (black)

    return clipped_img


# --------------------------

# scale each color channel by the supplied factor, leave alpha as-is
# will only scale up to the point where one of the colours saturates
def scale_colour(rgba, factor):

    r, g, b, a = rgba
    
    # Calculate max possible scaled value (to prevent saturation)
    max_scale = min(1.0 / max(r, g, b) * factor if max(r, g, b) > 0 else factor, 1.0)
    
    # Scale colors
    scaled_r = min(r * max_scale, 1.0)
    scaled_g = min(g * max_scale, 1.0)
    scaled_b = min(b * max_scale, 1.0)
    scaled = (scaled_r, scaled_g, scaled_b, a)
    print(f'rgba:{rgba} factor:{factor} scaled:{scaled}')
    return scaled

# scale colour by factor. Dominant colour can saturate to 1.0, but secondary and tertiary colours are capped
def scale_rgba(rgba, factor):
    r, g, b, a = rgba
    
    # Sort color channels
    colors = sorted([(r, 'r'), (g, 'g'), (b, 'b')])
    
    # Calculate initial scales. Note that we don't want to go all the way to 1.0 because of saturation effects
    scales = [factor, factor, factor]
    factor_1 = 0.98 # primary colour limit
    factor_2 = 0.94 # secondary colour limit
    factor_3 = 0.90 # tertiary colour limit

    # Check for saturation in brightest channel
    if colors[-1][0] * factor > factor_1:
        # Scale down overall factor
        scales[2] = factor_1 / colors[-1][0]
        
        # Allow second brightest to go up to factor_2
        if colors[-2][0] * scales[1] > factor_2:
            scales[1] = factor_2 / colors[-2][0]
        
        # Allow third brightest to go up to factor_3
        if colors[0][0] * scales[0] > 0.9:
            scales[0] = factor_3 / colors[0][0]
    
    # Reconstruct color dict
    color_dict = {name: val for (val, name) in colors}
    
    # Scale colors
    scaled_r = min(r * scales[2] if color_dict['r'] == colors[-1][0] else 
                   r * scales[1] if color_dict['r'] == colors[-2][0] else 
                   r * scales[0], 1.0)
    
    scaled_g = min(g * scales[2] if color_dict['g'] == colors[-1][0] else 
                   g * scales[1] if color_dict['g'] == colors[-2][0] else 
                   g * scales[0], 1.0)
    
    scaled_b = min(b * scales[2] if color_dict['b'] == colors[-1][0] else 
                   b * scales[1] if color_dict['b'] == colors[-2][0] else 
                   b * scales[0], 1.0)
    
    scaled = (scaled_r, scaled_g, scaled_b, a)
    # print(f'rgba:{rgba} factor:{factor} scaled:{scaled}')
    return scaled

def rescale_image(image):
    # Assuming layered_image has shape (height, width, 4) with RGBA
    # Only normalize the RGB channels
    rgb_channels = image[:,:,0:3]
    alpha_channel = image[:,:,3]

    # Normalize just the RGB components
    normalized_rgb = rgb_channels / np.nanmax(rgb_channels)

    # Recombine with original alpha
    normalized_image = np.zeros_like(image)
    normalized_image[:,:,0:3] = normalized_rgb
    normalized_image[:,:,3] = alpha_channel

    return normalized_image

# performs asinh stretch and normalises based on max rgb colour
def asinh_stretch(image, factor=1.0):
    # Separate alpha if it exists
    if image.shape[2] == 4:  # RGBA
        rgb = image[:,:,:3]
        alpha = image[:,:,3]
    else:
        rgb = image
        alpha = None
    
    # Find global scaling
    global_max = np.max(rgb)
    
    # Apply asinh stretch with the same factor to all channels
    stretched_rgb = np.arcsinh(rgb * factor) / np.arcsinh(global_max * factor)
    
    # Recombine with alpha if needed
    if alpha is not None:
        stretched_image = np.dstack((stretched_rgb, alpha[:,:,np.newaxis]))
    else:
        stretched_image = stretched_rgb
        
    return stretched_image
#---------------------------------------------
# Greyscale utilities

def rgba_to_greyscale(rgba, method='luminance'):
    """
    Convert RGBA to greyscale, considering alpha.
    
    Args:
        rgba: Float numpy array (0-1)
        method: 'luminance' (default) or 'average'
    
    Returns:
        Greyscale float array (0-1)
    """
    if method == 'luminance':
        # Standard luminance calculation
        grey = (0.299 * rgba[..., 0] + 
                0.587 * rgba[..., 1] + 
                0.114 * rgba[..., 2])
    else:
        # Simple average of RGB
        grey = np.mean(rgba[..., :3], axis=-1)
    
    # Apply alpha blending with white background
    alpha = rgba[..., 3]
    return grey * alpha + (1 - alpha)

def greyscale_to_rgba(grey, alpha=1.0):
    """
    Convert greyscale to RGBA.
    
    Args:
        grey: Greyscale float array (0-1)
        alpha: Alpha value (default 1.0)
    
    Returns:
        RGBA float array
    """
    rgba = np.zeros((*grey.shape, 4), dtype=grey.dtype)
    rgba[..., 0] = grey  # Red
    rgba[..., 1] = grey  # Green
    rgba[..., 2] = grey  # Blue
    rgba[..., 3] = alpha
    return rgba

def perceptual_greyscale(rgba):
    """
    Convert standard greyscale to perceptually weighted greyscale.
    
    Args:
        rgba: Float RGBA array (0.0-1.0)
    
    Returns:
        Perceptually weighted greyscale RGBA array
    """

    luminance = rgba[:,:,0].astype(np.float32)
    alpha = rgba[:,:,3]
    
    # Apply gamma correction (sRGB)
    mask = luminance <= 0.03928
    luminance[mask] = luminance[mask] / 12.92
    luminance[~mask] = ((luminance[~mask] + 0.055) / 1.055) ** 2.4
    
    grey = np.clip(luminance, 0, 1.0)
    
    # Recreate RGBA with perceptual weights
    result = np.zeros_like(rgba)
    result[..., 0] = grey
    result[..., 1] = grey
    result[..., 2] = grey
    result[..., 3] = rgba[..., 3]
    
    return result