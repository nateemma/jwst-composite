# combine individual filter files into a layered PSD file


import sys
import os
import glob

import FilterUtils

if len(sys.argv) > 1:
    prefix = sys.argv[1]

    files = glob.glob(f'{prefix}_*.png')
    filters = [os.path.splitext(os.path.basename(file))[0].replace(f"{prefix}_", "") for file in files]
    psd_file = f"{prefix}.psd"
    print(f'Files: {files}')
    print(f'Filters: {filters}')
    print(f'Saving all filtered images to photoshop file: {psd_file}')
    FilterUtils.create_overlay_psd(files, psd_file, filters)
else:
    print(' Please supply the root/prefix of files, e.g. NGC7320.')
    print(' All files matching NGC7320_*.png will be combined into NGC7320.psd')