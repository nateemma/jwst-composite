import os
import yaml
import argparse
import numpy as np

import FitsUtils
import FilterUtils
import ImageUtils
import LayerUtils

#-------------------------------

def main(directory, config_filename):
    # Path to the config file
    config_path = os.path.join(directory, config_filename)
    
    # Load the YAML configuration
    try:
        with open(config_path, "r") as file:
            config_data = yaml.safe_load(file)  # Use a different variable name
    except FileNotFoundError:
        print(f"Config file ({config_filename}) not found in {directory}")
        return
    except yaml.YAMLError as e:
        print(f"Error parsing YAML: {e}")
        return

    print(f'\nUsing config file: {config_path}\n')
    # Extract name, blend, and layers
    name = config_data.get("name")
    default_blend = config_data.get("default_blend")
    layers = config_data.get("layers", [])
    save_file = f'{directory}/{name}.png'

    num_layers = len(layers)

    if num_layers > 0:
        print(f"Output file: {save_file}")
        print(f"{num_layers} layers:")

        layered_image = None
        
        # Iterate over and process each layer
        for i, layer in enumerate(layers):
            file = layer.get("file")
            apply_color = layer.get("color", False)
            apply_mask = layer.get("mask", False)
            opacity = layer.get("opacity", 1.0)
            blend = layer.get("blend", default_blend)
            cmap = layer.get("map", "")
            mask_blacks = layer.get("mask_blacks", True)
            
            if file:
                file_path = os.path.join(directory, file)
                print(f'({i+1}/{num_layers}) {file_path} color: {apply_color} mask: {apply_mask}')
                image = FitsUtils.load_image(file_path, apply_color=apply_color, apply_mask=apply_mask, colormap=cmap)
                if image is not None:
                    if layered_image is None:
                        # create a black background and overlay the first image
                        layered_image = np.zeros_like(image, dtype=np.float32)
                        layered_image[..., 3] = 1.0
                        layered_image = LayerUtils.blend_images(layered_image, image, mode='lighten', mask_blacks=False)
                    else:
                        print(f'  Blending, mode:{blend} opacity:{opacity} mask_blacks:{mask_blacks}')
                        # layered_image=ImageUtils.blend_images(layered_image, image, mode=blend, opacity=opacity)
                        layered_image=LayerUtils.blend_images(layered_image, image, 
                                                                mode=blend, opacity=opacity, mask_blacks=mask_blacks)
                    
                    layered_image = ImageUtils.capped_normalize(layered_image, 0.98)
                else:
                    print(f'  Error processing: {file_path}')

            else:
                print("  Skipping a layer with no file specified.")

        # save the file
        # layered_image = ImageUtils.log_stretch(layered_image, scale=1.5)

        # layered_image = np.arcsinh(layered_image) # reduce highlights
        # layered_image = ImageUtils.asinh_stretch(layered_image, factor=1.0)
        # layered_image = ImageUtils.minmax_normalize(layered_image)
        # layered_image = ImageUtils.zscale_normalize(layered_image)
        # layered_image = ImageUtils.capped_normalize(layered_image, cap=0.95)
        ImageUtils.save_image(layered_image, save_file)

    else:
        print('Error: no layers specified')

#-------------------------------

if __name__ == "__main__":
    default_config = 'config.yaml'
    parser = argparse.ArgumentParser(description="Process layers from a config file.")
    parser.add_argument("directory", help="Directory containing the configuration file and images")
    parser.add_argument("--config", default=default_config,
                        help=f"Name of config file (default: {default_config})")
    args = parser.parse_args()
    
    main(args.directory, args.config)
