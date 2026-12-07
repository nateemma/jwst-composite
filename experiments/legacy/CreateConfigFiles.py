# helper program to create intial config files for background and full composite image

import os
import yaml
import argparse
import numpy as np

import FitsUtils
import FilterUtils
import ImageUtils
import LayerUtils

import os
import yaml

#-------------------------------

def generate_background_config(directory, output_file='config_background.yaml'):
    # Define the YAML structure
    config = {
        'name': "background",
        'default_blend': 'hue_mix',
        'layers': []
    }
    
    # Add nircam.png first
    config['layers'].append({
        'file': 'nircam.png',
        'color': False,
        'mask': False,
        'opacity': 1.0,
        'mask_blacks': False,
        'blend': 'normal'
    })

    # Add *nircam*_img.png files
    nircam_files = sorted([f for f in os.listdir(directory) if '_nircam_' in f and f.endswith('_img.png')])
    nircam_files = sorted(nircam_files, key=FitsUtils.extract_filter_from_filename)

    for file in nircam_files:
        config['layers'].append({
            'file': file,
            'color': True,
            'mask': True,
            'opacity': 0.4,
            'mask_blacks': True,
            'blend': 'custom_normal'
        })

    # Write to YAML file
    output_path = os.path.basename(directory) + "/" + output_file
    with open(output_path, 'w') as file:
        yaml.dump(config, file, default_flow_style=None, sort_keys=False)
    print(f"  '{output_path}' generated successfully.")


#-------------------------------

def generate_full_config(directory, output_file='config.yaml'):
    # Define the YAML structure
    config = {
        'name': os.path.basename(directory) + "_full_01",
        'default_blend': 'hue_mix',
        'layers': []
    }
    
    # Add background.png first
    config['layers'].append({
        'file': 'background.png',
        'color': False,
        'mask': False,
        'opacity': 1.0,
        'mask_blacks': False,
        'blend': 'normal'
    })

    # Add *nircam*_img.png files
    # nircam_files = sorted([f for f in os.listdir(directory) if '_nircam_' in f and f.endswith('_img.png')])
    # nircam_files = sorted(nircam_files, key=FitsUtils.extract_filter_from_filename)

    # for file in nircam_files:
    #     config['layers'].append({
    #         'file': file,
    #         'color': True,
    #         'mask': True,
    #         'opacity': 0.5,
    #         'blend': 'color_mix'
    #     })

    # Add *miri*_img.png files
    miri_files = sorted([f for f in os.listdir(directory) if '_miri_' in f and f.endswith('_img.png')])
    miri_files = sorted(miri_files, key=FitsUtils.extract_filter_from_filename)

    for file in miri_files:
        config['layers'].append({
            'file': file,
            'color': True,
            'mask': True,
            'opacity': 0.3,
            'blend': 'color'
        })

    # Write to YAML file
    output_path = os.path.basename(directory) + "/" + output_file
    with open(output_path, 'w') as file:
        yaml.dump(config, file, default_flow_style=None, sort_keys=False)
    print(f"  '{output_path}' generated successfully.")


#-------------------------------

def main(directory):
    print(f'\nGenerating background config file...')
    generate_background_config(directory)

    print(f'\nGenerating full config file...')
    generate_full_config(directory)
    
#-------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Creates initial config files")
    parser.add_argument("directory", help="Directory containing the configuration file and images")
    args = parser.parse_args()
    
    main(args.directory)
