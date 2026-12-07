# Create composite image from all files, suitable for backgrounds

import sys
import os
import numpy as np
import glob
import LayerUtils
from astropy.io import fits
from astropy.visualization import simple_norm
import matplotlib.pyplot as plt
from skimage.transform import resize
from astropy.visualization import ZScaleInterval
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops
import ImageUtils
import FilterUtils
import FitsUtils


#---------------------------------------------

test_mode = False # set to True for testing, False for full image

if test_mode:
    target_shape = (1024, 1024)
else:
    target_shape = None # full size

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'

#---------------------------------------------
# loads the masked image and overlays it onto the supplied base image
def get_masked_layer(base, mask_path):
    image = FitsUtils.load_image_file(mask_path, norm=False, stretch=False, target_shape=None)
    if image is not None:
        f_name = FitsUtils.extract_filter_name_from_filename(mask_path)
        image = FilterUtils.color_image(image, f_name)
        mask = FitsUtils.apply_segment_mask(image, mask_path, mask_opacity=1.0)

        if base is None:
            image = mask
            image[..., 3] = 1.0
        else:
            image = ImageUtils.blend_images(base, mask, mode='custom_normal', opacity=1.0)

        # image = np.arcsinh(image)
        image = ImageUtils.asinh_stretch(image, factor=1.0)
        image = ImageUtils.capped_normalize(image, cap=0.98)

    return image
#---------------------------------------------


def main():

    global target_shape


    image_count = 0
    base_file = f'{subdir}/nircam.png'

    search_list = [
        f'{subdir}/*nircam*_img.png',
        f'{subdir}/*miri*_img.png'
    ]

    print('\nCreating full composite image...\n')
    
    # load the base file
    print(f'\nBase file: {base_file}')
    base = FitsUtils.load_image_file(base_file, norm=False, stretch=False, target_shape=None)
    # base = None # use to seelct only masked NIRCAM images

    composite = None

    if base is not None:
        # base = FilterUtils.apply_colormap(base, 'background')
        composite = base
        image_count = 1

    # build a list of files
    file_list = []
    for item in search_list:
        file_list.extend(FitsUtils.get_image_list(item))

    if len(file_list) > 0:
        for i, f in enumerate(file_list):
            print(f'\n({i+1}/{len(file_list)}) {f}')
            masked_img = get_masked_layer(base, f)
            if masked_img is not None:
                if composite is None:
                    composite = masked_img
                else:
                    composite = ImageUtils.add_weighted_images(composite, masked_img)

                composite = ImageUtils.capped_normalize(composite, 0.98)
                image_count += 1


        if image_count > 0:

            # avergae the composite image and normalise/stretch
            print(f'\nTotal of {image_count} images processed')
            # ensure that image is scaled
            composite = composite / image_count # average
            composite[:, :, 3] = 1.0 # full image, so need alpha to be 1.0
            composite = np.arcsinh(composite)
            composite = ImageUtils.capped_normalize(composite, cap=0.98)

            # if base is not None:
            #     composite = LayerUtils.blend_images(base, composite, mode="overlay", opacity=0.8, mask_blacks=True)


            save_file = f'{subdir}/composite.png'
            ImageUtils.save_image(composite, save_file)

            # plt.figure(figsize=(10, 10))
            # # vmin, vmax = zscale.get_limits(img)
            # # plt.imshow(img, vmin=vmin, vmax=vmax)
            # plt.imshow(composite)
            # plt.axis("off")
            # save_file = f'{subdir}/composite.png'
            # ImageUtils.save_image(composite, save_file)
            

            # # Adjust layout
            # plt.tight_layout()
            # plt.show()
        else:
            print('No images processed')
    else:
        print('No images found')


#-----------------------------

main()
