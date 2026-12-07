# Utilities for processing layers


import numpy as np
import cv2
import blend_modes
from skimage import color

import ImageUtils

def blend_images(base, blend, mode='normal', opacity=1.0, mask_blacks=True):
    """
    Enhanced version of blend_images with proper alpha channel handling.
    
    Parameters:
        base: numpy array of shape (H,W,4) with values in range [0,1]
        blend: numpy array of shape (H,W,4) with values in range [0,1]
        mode: str, one of the supported blend modes
        opacity: float in range [0,1], controls the strength of the blend
        mask_blacks: boolean controlling whether black pixels (base or blend) are masked out of the operation
                     You typically want to do this for any kind of highlighting operation
        
    Returns:
        numpy array of shape (H,W,4)
    """
    # Convert inputs to float32 for precision
    base = base.astype(np.float32)
    blend = blend.astype(np.float32)

    if base.shape != blend.shape:
        print(f"  *** Images should have the same shape. {base.shape} vs {blend.shape}")
        print('       You should probably regenerate the images')
        base, blend = ImageUtils.center_and_resize_arrays(base, blend)

    # Ensure opacity is in valid range
    opacity = np.clip(float(opacity), 0, 1)

    # Split into RGB and alpha
    base_rgb = base[..., :3]
    base_alpha = base[..., 3:4]
    blend_rgb = blend[..., :3]
    blend_alpha = blend[..., 3:4] * opacity  # Scale alpha by opacity

    # Pre-multiply blend RGB by its alpha for correct alpha compositing
    blend_rgb_premultiplied = blend_rgb * blend_alpha

    def blend_hsl(b, s, s_alpha, component, mask_blacks):
        # """Vectorized HSL blending with alpha consideration."""
        base_hsl = rgb_to_hsv(b[:,:,:3])
        blend_hsl = rgb_to_hsv(s[:,:,:3] * s_alpha)

        # Create mask where both base and blend have sufficient values
        if mask_blacks:
            valid_mask = (base_hsl[..., 2] > 0.15) & (blend_hsl[..., 2] > 0.15) & (s_alpha[..., 0] > 0.05)
        else:
            # valid_mask = (base_hsl[..., 2] > 0.0)
            valid_mask = np.ones(base_hsl.shape[:2], dtype=bool)

        # Initialize result with base values
        result_hsl = base_hsl.copy()

        # Apply blending only where mask is True
        if component == 'hue':
            result_hsl[valid_mask, 0] = blend_hsl[valid_mask, 0]

        elif component == 'hue_mix':
            ave = 0.5 * (base_hsl + blend_hsl)
            result_hsl[valid_mask, 0] = ave[valid_mask, 0]

        elif component == 'saturation':
            result_hsl[valid_mask, 1] = blend_hsl[valid_mask, 1]

        elif component == 'color':
            result_hsl[valid_mask, 0] = blend_hsl[valid_mask, 0]
            result_hsl[valid_mask, 1] = blend_hsl[valid_mask, 1]
            result_hsl[valid_mask, 2] = np.maximum(base_hsl[valid_mask, 2], blend_hsl[valid_mask, 2])
            
        elif component == 'color_ave':
            # Take average of each component. Blend cannot increase base luminosity though
            ave = 0.5 * (base_hsl + blend_hsl)
            l = ave
            mask = (ave[..., 2] > base_hsl[..., 2])
            l[mask, 2] = base_hsl[mask, 2]

            result_hsl[valid_mask, 0] = ave[valid_mask, 0]
            result_hsl[valid_mask, 1] = ave[valid_mask, 1]
            result_hsl[valid_mask, 2] = l[valid_mask, 2]

        elif component == 'color_mix':
            # Take average of hue and saturation. Luminosity is max of base/blend
            ave = 0.5 * (base_hsl + blend_hsl)
            result_hsl[valid_mask, 0] = ave[valid_mask, 0]
            result_hsl[valid_mask, 1] = ave[valid_mask, 1]
            result_hsl[valid_mask, 2] = np.maximum(base_hsl[valid_mask, 2], blend_hsl[valid_mask, 2])
            
        else:  # luminosity
            result_hsl[valid_mask, 2] = blend_hsl[valid_mask, 2]
        
        # Convert back to RGB
        result_rgb = hsv_to_rgb(result_hsl)
        
        # Apply alpha mask to the result
        alpha_mask = np.dstack([s_alpha[..., 0], s_alpha[..., 0], s_alpha[..., 0]])
        return b * (1 - alpha_mask) + result_rgb * alpha_mask

    # Dictionary of vectorized blend functions with alpha support
    layer_blend_functions = {
        "normal": lambda b, s, s_alpha: b * (1 - s_alpha) + s * s_alpha,
        "multiply": lambda b, s, s_alpha: b * (1 - s_alpha) + (b * s) * s_alpha,
        "screen": lambda b, s, s_alpha: b * (1 - s_alpha) + (1 - (1 - b) * (1 - s)) * s_alpha,
        "overlay": lambda b, s, s_alpha: b * (1 - s_alpha) + (
            np.where(b <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))
        ) * s_alpha,
        "darken": lambda b, s, s_alpha: b * (1 - s_alpha) + np.minimum(b, s) * s_alpha,
        "lighten": lambda b, s, s_alpha: b * (1 - s_alpha) + np.maximum(b, s) * s_alpha,
        "soft_light": lambda b, s, s_alpha: b * (1 - s_alpha) + (
            np.where(
                s > 0.5,
                b * (1.5 - s),
                b + (2 * s - 1) * (np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(b)) - b)
            )
        ) * s_alpha,
        "divide": lambda b, s, s_alpha: b * (1 - s_alpha) + (b / (s + 0.001)) * s_alpha,
        "subtract": lambda b, s, s_alpha: b * (1 - s_alpha) + np.maximum(b - s, 0) * s_alpha,
        "add": lambda b, s, s_alpha: b * (1 - s_alpha) + np.minimum(b + s, 1) * s_alpha,
        
        "dark_normal": lambda b, s, s_alpha: np.where(s > 0.0, 
                                            b * (1 - s_alpha) + ((b + s) / 2) * s_alpha, 
                                            b),
        "dark_multiply": lambda b, s, s_alpha: np.where(s > 0.0, 
                                            b * (1 - s_alpha) + (b * s) * s_alpha, 
                                            b),
        "dark_overlay": lambda b, s, s_alpha: np.where(s > 0.0, 
                                            b * (1 - s_alpha) + (
                                                np.where(b <= 0.5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))
                                            ) * s_alpha, 
                                            b),
        "dark_soft": lambda b, s, s_alpha: np.where(
            s > 0.0,
            b * (1 - s_alpha) + (
                np.where(
                    s > 0.5,
                    b * (1.5 - s),
                    b + (2 * s - 1) * (np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(b)) - b)
                )
            ) * s_alpha,
            b
        ),
        
        "custom_normal": lambda b, s, s_alpha: np.where(
            (b > 0.2) & (s > 0.2),
            b * (1 - s_alpha) + s * s_alpha,
            b
        ),
        
        "custom_overlay": lambda b, s, s_alpha: np.where(
            b > 0.2,
            np.where(
                s > 0.2,
                b * (1 - s_alpha) + (
                    np.where(
                        b <= 0.5,
                        2 * b * s,
                        1 - 2 * (1 - b) * (1 - s)
                    )
                ) * s_alpha,
                b
            ),
            b
        ),
        
        "custom_soft": lambda b, s, s_alpha: np.where(
            b > 0.2,
            np.where(
                s > 0.2,
                b * (1 - s_alpha) + (
                    np.where(
                        s > 0.5,
                        b * (1.5 - s),
                        b + (2 * s - 1) * (np.where(b <= 0.25, ((16 * b - 12) * b + 4) * b, np.sqrt(b)) - b)
                    )
                ) * s_alpha,
                b
            ),
            b
        ),
              
        "custom_lighten": lambda b, s, s_alpha: np.where(
            s > 0.1,
            b * (1 - s_alpha) + np.maximum(b, s) * s_alpha,
            b),       

        "custom_screen": lambda b, s, s_alpha: np.where(
            s > 0.1,
            b * (1 - s_alpha) + (1 - (1 - b) * (1 - s)) * s_alpha,
            b),
    }

    # Add HSL blend modes
    hsl_modes = {
        'hue': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'hue', mask_blacks),
        'hue_mix': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'hue_mix', mask_blacks),
        'saturation': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'saturation', mask_blacks),
        'color': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'color', mask_blacks),
        'color_ave': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'color_ave', mask_blacks),
        'color_mix': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'color_mix', mask_blacks),
        'luminosity': lambda b, s, s_alpha: blend_hsl(b, s, s_alpha, 'luminosity', mask_blacks)
    }
    layer_blend_functions.update(hsl_modes)

    if mode not in layer_blend_functions:
        print(f'  *** supported modes:\n{layer_blend_functions.keys()}')
        raise ValueError(f"Unsupported blend mode: {mode}")

    # Reshape alpha for broadcasting
    blend_alpha_3d = np.dstack([blend_alpha[..., 0], blend_alpha[..., 0], blend_alpha[..., 0]])
    
    # Apply the blend mode with alpha consideration
    blended_rgb = layer_blend_functions[mode](base_rgb, blend_rgb, blend_alpha_3d)
    
    # Alpha compositing for the final alpha channel
    result_alpha = blend_alpha + base_alpha * (1 - blend_alpha)
    
    valid_mask = get_valid_mask(base, blend, mask_blacks)
    result_rgb = base[:, :, :3]
    result_rgb[valid_mask] = blended_rgb[valid_mask]

    # Combine RGB and alpha
    final_rgba = np.dstack((result_rgb, result_alpha))
    
    # # Ensure values are in valid range
    # return np.clip(final_rgba, 0, 1)

    return final_rgba

def rgb_to_hsv(rgb):
    return color.rgb2hsv(rgb)

def hsv_to_rgb(hsv):
    return color.hsv2rgb(hsv)

def get_valid_mask (base, blend, mask_blacks):

    if mask_blacks:
        # Extract RGB channels (ignoring alpha)
        base_rgb = base[..., :3]
        blend_rgb = blend[..., :3]
        blend_a = blend[..., 3]

        # Compute luminance using the standard formula
        base_lum = np.dot(base_rgb, [0.2126, 0.7152, 0.0722])
        blend_lum = np.dot(blend_rgb, [0.2126, 0.7152, 0.0722])

        # Compute the mask where both luminances are greater than the threshold
        mask = (base_lum > 0.15) & (blend_lum > 0.15) & (blend_a > 0.05)
    else:
        # mask = (base[..., 0] > 0.0)
        mask = np.ones(base.shape[:2], dtype=bool)

    return mask  # Returns a boolean mask