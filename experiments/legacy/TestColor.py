# test program for debugging colouring of filtered images

import matplotlib
matplotlib.use('Qt5Agg')  # Must be before importing pyplot
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from PyQt5.QtWidgets import QScrollArea, QWidget, QVBoxLayout, QApplication
from PyQt5.QtCore import Qt

import sys
import os
import numpy as np
import glob
import warnings

from astropy.io import fits
from astropy.visualization import simple_norm
from skimage.transform import resize
from astropy.visualization import ZScaleInterval
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image, ImageChops
from scipy import stats
import ImageUtils
import FilterUtils
import FitsUtils


#---------------------------------------------

test_mode = True # set to True for testing, False for full image

if test_mode:
    target_shape = (512, 512)
else:
    target_shape = None

if len(sys.argv) > 1:
    subdir = sys.argv[1]
else:
    subdir = 'NGC7320'


# it is important to blend the higher filters over the lower filters
# search_pattern = f"{subdir}/jw*.png" # all files
# search_pattern = f"{subdir}/jw*[_-]f*.png"
# search_pattern = f"{subdir}/jw*_f1000*_img*.png" # problem files
# search_pattern = f"{subdir}/jw*_f770*_img*.png" # problem files
# search_pattern = f"{subdir}/jw*[_-]f15*_img.png" # a mix of nircam & miri (low & high)
# search_pattern = f"{subdir}/jw*t001*.png" # single observation
# search_pattern = f"{subdir}/jw*f7*_img.png" # a few files
# search_pattern = f"{subdir}/jw*f[27]*_img.png" # a few files
# search_pattern = f"{subdir}/jw*f[45]*_img.png" # a few files
search_pattern = f"{subdir}/jw*_nircam*_img.png" # only nircam files
# search_pattern = f"{subdir}/jw*_miri*_img.png" # only miri files
# search_pattern = f"{subdir}/jw*_miri*_segm.png" 
# search_pattern = f"{subdir}/jw*_f770w_img.png"
# search_pattern = f"NGC7320/jw02732-o001_t001_nircam_clear-f090w_img.png"

#---------------------------------------------

def set_filter_range():
    global subdir
    img_list = FitsUtils.get_image_list(f"{subdir}/jw*_img.png") # all image files
    lowest_filter = FitsUtils.extract_filter_name_from_filename(img_list[0])
    highest_filter = FitsUtils.extract_filter_name_from_filename(img_list[-1])
    FilterUtils.set_filter_range(lowest_filter, highest_filter)


def main ():

    global target_shape

    set_filter_range()

    image_files = FitsUtils.get_image_list(search_pattern) # restricted list for DEBUG

    num_obs = len(image_files)

    img_list = []
    if num_obs > 0:
        # load images (they are also colored)
        for i in range(num_obs):

            print(f'\n{image_files[i]} ({i+1}/{num_obs})')
            if 'miri' in image_files[i]:
                apply_norm = True
            else: 
                apply_norm = False
            img = FitsUtils.load_image(image_files[i], apply_norm=False, apply_color=True, 
                                       apply_mask=True, target_shape=target_shape)
            print()

            img_list.append(img)

        # display each image

        # Calculate grid dimensions
        max_rows = 2  # Maximum number of rows to show at once
        n_cols = min(3, num_obs)
        n_rows = (num_obs + n_cols - 1) // n_cols  # Ceiling division to get total rows needed

        # Create figure with larger relative size
        # Remove constrained_layout to avoid conflicts
        fig = plt.figure(figsize=(16, 8*n_rows))

        # Create grid of subplots with specified spacing
        gs = fig.add_gridspec(n_rows, n_cols, hspace=0.2, wspace=0.1)
        axes = gs.subplots()

        # Make axes 2D if there's only one row
        if n_rows == 1:
            axes = axes.reshape(1, -1)

        # Plot images
        i = 0
        for row in range(n_rows):
            for col in range(n_cols):
                ax = axes[row, col]
                if i < num_obs:
                    ax.imshow(img_list[i])
                    filter_name = FitsUtils.extract_filter_name_from_filename(image_files[i])
                    ax.set_title(f"{filter_name}", fontsize=10, pad=5)
                    # print(f'i:{i} row:{row} col:{col} filter:{filter_name}')
                ax.axis("off")
                i += 1

        # Create the QApplication instance
        app = QApplication.instance()
        if app is None:
            app = QApplication(sys.argv)

        # Create the main widget and layout
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)

        # Create the canvas with a larger base size
        canvas = FigureCanvasQTAgg(fig)
        canvas.setMinimumWidth(1200)

        # Create scroll area and set up the scrolling
        scroll = QScrollArea()
        scroll.setWidget(canvas)
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        # Calculate height to show exactly two rows
        row_height = 400
        scroll.setMinimumHeight(row_height * max_rows + 50)

        # Add the scroll area to the layout
        layout.addWidget(scroll)

        # Show the widget maximized
        widget.show()
        widget.resize(1200, row_height * max_rows + 50)

        # Start the Qt event loop
        app.exec_()

    else:
        print('No matching files found')

#---------------------

main()
